//! Undercut's gate and repo chores, the same on Linux, Windows and macOS:
//!
//! - `cargo xtask check`: the gate. Rust format, lints and tests, the determinism probe in a
//!   release build against `data/determinism/probe.sha256`, then the Python half (`fit/`): ruff,
//!   mypy and pytest. The pre-push hook runs it, so a red gate refuses the push.
//! - `cargo xtask quick`: the format and lint steps alone, for between edits.
//! - `cargo xtask hook [--force]`: write the pre-push hook. `check` writes it too when it is
//!   missing or an older one of ours; a hook someone else wrote, or a hook folder shared through
//!   `core.hooksPath`, is left alone unless `--force`.
//! - `cargo xtask determinism`: the probe step alone (CI's three-platform job compares hashes).

use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode};
use std::time::Instant;

/// The pre-push hook `cargo xtask hook` writes.
const HOOK: &str = r#"#!/bin/sh
# Undercut's gate, written by `cargo xtask hook` (xtask/src/main.rs). A push runs
# `cargo xtask check`; a red gate refuses the push.
export PATH="$HOME/.cargo/bin:$HOME/.local/bin:$PATH"
cd "$(git rev-parse --show-toplevel)" || exit 1
exec cargo xtask check
"#;

/// One step of the gate: a name for the log and the command it runs.
struct Step {
    name: &'static str,
    program: &'static str,
    args: &'static [&'static str],
}

const fn step(name: &'static str, program: &'static str, args: &'static [&'static str]) -> Step {
    Step {
        name,
        program,
        args,
    }
}

/// The steps `quick` runs: format and lints, seconds when warm.
const QUICK: &[Step] = &[
    step("rust format", "cargo", &["fmt", "--all", "--check"]),
    step(
        "rust lints",
        "cargo",
        &[
            "clippy",
            "--workspace",
            "--all-targets",
            "--locked",
            "--",
            "-D",
            "warnings",
        ],
    ),
    step(
        "python env",
        "uv",
        &["--directory", "fit", "sync", "--locked"],
    ),
    step(
        "python format",
        "uv",
        &[
            "--directory",
            "fit",
            "run",
            "--locked",
            "ruff",
            "format",
            "--check",
            ".",
        ],
    ),
    step(
        "python lints",
        "uv",
        &[
            "--directory",
            "fit",
            "run",
            "--locked",
            "ruff",
            "check",
            ".",
        ],
    ),
    step(
        "python types",
        "uv",
        &["--directory", "fit", "run", "--locked", "mypy"],
    ),
];

/// The steps only the full gate runs, after `QUICK`.
const FULL: &[Step] = &[
    step(
        "rust tests",
        "cargo",
        &["test", "--workspace", "--locked", "-q"],
    ),
    step(
        "python tests",
        "uv",
        &["--directory", "fit", "run", "--locked", "pytest"],
    ),
];

fn main() -> ExitCode {
    let root = repo_root();
    let task = std::env::args().nth(1).unwrap_or_default();
    let result = match task.as_str() {
        "check" => install_hook(&root, false, false)
            .and_then(|()| run_steps(&root, QUICK))
            .and_then(|()| run_steps(&root, FULL))
            .and_then(|()| determinism(&root)),
        "quick" => run_steps(&root, QUICK),
        "hook" => install_hook(&root, std::env::args().any(|a| a == "--force"), true),
        "determinism" => determinism(&root),
        other => Err(format!(
            "unknown task `{other}`: cargo xtask check | quick | hook | determinism"
        )),
    };
    match result {
        Ok(()) => {
            if task == "check" {
                println!("xtask: the gate is green");
            }
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("xtask: {e}");
            ExitCode::FAILURE
        }
    }
}

/// The workspace root: the folder above this crate's own.
fn repo_root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("xtask sits in the workspace root")
        .to_path_buf()
}

fn run_steps(root: &Path, steps: &[Step]) -> Result<(), String> {
    for s in steps {
        let started = Instant::now();
        let status = Command::new(s.program)
            .args(s.args)
            .current_dir(root)
            .status()
            .map_err(|e| format!("{}: could not run `{}`: {e}", s.name, s.program))?;
        let secs = started.elapsed().as_secs_f64();
        if !status.success() {
            return Err(format!(
                "{} failed after {secs:.1} s: `{} {}`",
                s.name,
                s.program,
                s.args.join(" ")
            ));
        }
        println!("xtask: {} ok ({secs:.1} s)", s.name);
    }
    Ok(())
}

/// Runs the probe in a release build and compares its hash with the committed one: the unit test
/// checks a debug build, this proves optimisation changes no byte.
fn determinism(root: &Path) -> Result<(), String> {
    let out = Command::new("cargo")
        .args([
            "run",
            "-q",
            "--release",
            "--locked",
            "-p",
            "undercut-cli",
            "--",
            "determinism",
        ])
        .current_dir(root)
        .output()
        .map_err(|e| format!("determinism: could not run cargo: {e}"))?;
    if !out.status.success() {
        return Err(format!(
            "determinism: the probe failed: {}",
            String::from_utf8_lossy(&out.stderr)
        ));
    }
    let golden_path = root.join("data/determinism/probe.sha256");
    let golden = std::fs::read_to_string(&golden_path)
        .map_err(|e| format!("determinism: {}: {e}", golden_path.display()))?;
    compare(&String::from_utf8_lossy(&out.stdout), &golden)?;
    println!("xtask: determinism ok (release build matches the committed hash)");
    Ok(())
}

/// The probe's printed hash against the committed one, each trimmed of its line ending.
fn compare(printed: &str, golden: &str) -> Result<(), String> {
    let (printed, golden) = (printed.trim(), golden.trim());
    if printed == golden {
        Ok(())
    } else {
        Err(format!(
            "determinism: the probe printed {printed}, data/determinism/probe.sha256 says {golden}. \
             A change to the engine's arithmetic, its random stream or the compiler changed a \
             result: find which before updating the committed hash"
        ))
    }
}

/// The line that marks a hook as one this task wrote, so an older version of it is replaced.
const HOOK_MARK: &str = "written by `cargo xtask hook`";

/// What to do with the pre-push hook found.
#[derive(Debug, PartialEq, Eq)]
enum Action {
    Write,
    Keep,
    Refuse(String),
}

/// The pre-push hook as found on disk.
#[derive(Debug)]
enum Found {
    Missing,
    Text(String),
    /// A link, a folder, a file that is not UTF-8 or cannot be read: never ours, never overwritten
    /// unasked (writing through a link would rewrite its target).
    Other(String),
}

/// `in_repo` is whether git's hook folder is this repo's own (not a shared `core.hooksPath`
/// folder); `force` is `cargo xtask hook --force`.
fn decide(found: &Found, in_repo: bool, force: bool) -> Action {
    if force {
        return Action::Write;
    }
    if !in_repo {
        return Action::Refuse(
            "git's hook folder is outside this repo (core.hooksPath): writing there would run \
             undercut's gate in every repo using it. Run `cargo xtask hook --force` to write it \
             anyway, or add `cargo xtask check` to that folder's pre-push hook for this repo"
                .into(),
        );
    }
    let theirs = |what: &str| {
        Action::Refuse(format!(
            "{what} is in place as the pre-push hook; left as it is. Make it run \
             `cargo xtask check`, or replace it with `cargo xtask hook --force`"
        ))
    };
    match found {
        Found::Missing => Action::Write,
        Found::Text(text) if text == HOOK => Action::Keep,
        Found::Text(text) if text.contains(HOOK_MARK) => Action::Write,
        Found::Text(_) => theirs("a hook this task did not write"),
        Found::Other(what) => theirs(what),
    }
}

fn find_hook(path: &Path) -> Found {
    match std::fs::symlink_metadata(path) {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Found::Missing,
        Err(e) => Found::Other(format!("a hook that cannot be read ({e})")),
        Ok(meta) if meta.file_type().is_symlink() => Found::Other("a link".into()),
        Ok(meta) if !meta.is_file() => Found::Other("a folder".into()),
        Ok(_) => match std::fs::read_to_string(path) {
            Ok(text) => Found::Text(text),
            Err(e) => Found::Other(format!("a hook that cannot be read as text ({e})")),
        },
    }
}

/// How the hook task runs git: for real it reads the user's own config (a global `core.hooksPath`
/// counts); a test's throwaway repo reads only its own (`isolated`).
#[derive(Clone, Copy)]
struct Git {
    isolated: bool,
}

impl Git {
    const REAL: Self = Self { isolated: false };

    fn command(self, root: &Path) -> Command {
        let mut cmd = Command::new("git");
        cmd.current_dir(root);
        // A hook runs with git's own GIT_DIR set (absolute, in a linked worktree): find the repo
        // from `root` instead, so the right one is read whoever starts the task.
        for var in [
            "GIT_DIR",
            "GIT_WORK_TREE",
            "GIT_COMMON_DIR",
            "GIT_INDEX_FILE",
        ] {
            cmd.env_remove(var);
        }
        if self.isolated {
            cmd.env("GIT_CONFIG_NOSYSTEM", "1")
                .env("GIT_CONFIG_GLOBAL", root.join(".no-global-gitconfig"));
        }
        cmd
    }

    fn path(self, root: &Path, args: &[&str]) -> Result<PathBuf, String> {
        let out = self
            .command(root)
            .args(args)
            .output()
            .map_err(|e| format!("hook: could not run git: {e}"))?;
        if !out.status.success() {
            return Err("hook: not a git checkout".into());
        }
        Ok(root.join(String::from_utf8_lossy(&out.stdout).trim()))
    }
}

/// Writes the pre-push hook if `decide` says so; `check` only warns where it refuses.
fn install_hook(root: &Path, force: bool, strict: bool) -> Result<(), String> {
    install_hook_with(Git::REAL, root, force, strict)
}

fn install_hook_with(git: Git, root: &Path, force: bool, strict: bool) -> Result<(), String> {
    let path = git.path(root, &["rev-parse", "--git-path", "hooks/pre-push"])?;
    let git_dir = git.path(root, &["rev-parse", "--git-common-dir"])?;
    // Judged by the hook's own folder (a link's target says nothing about where git looks).
    let folder = path.parent().unwrap_or(&path);
    let in_repo = match (folder.canonicalize(), git_dir.canonicalize()) {
        (Ok(f), Ok(g)) => f.starts_with(g),
        // The hooks folder may not exist yet.
        _ => folder.starts_with(&git_dir),
    };
    let found = find_hook(&path);
    match decide(&found, in_repo, force) {
        Action::Keep => Ok(()),
        Action::Refuse(why) if strict => Err(format!("hook: {why}")),
        Action::Refuse(why) => {
            eprintln!("xtask: warning: pre-push hook not written: {why}");
            Ok(())
        }
        Action::Write => {
            if let Found::Other(_) = found {
                // Forced over a link or a folder: replace it, never write through it.
                let _ = std::fs::remove_file(&path).or_else(|_| std::fs::remove_dir_all(&path));
            }
            std::fs::create_dir_all(folder)
                .map_err(|e| format!("hook: {}: {e}", folder.display()))?;
            std::fs::write(&path, HOOK).map_err(|e| format!("hook: {}: {e}", path.display()))?;
            make_executable(&path)?;
            println!("xtask: pre-push hook written to {}", path.display());
            Ok(())
        }
    }
}

#[cfg(unix)]
fn make_executable(path: &Path) -> Result<(), String> {
    use std::os::unix::fs::PermissionsExt;
    std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o755))
        .map_err(|e| format!("hook: {}: {e}", path.display()))
}

#[cfg(not(unix))]
fn make_executable(_: &Path) -> Result<(), String> {
    // Git for Windows runs a hook through its own sh whatever the file's mode.
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_hook_runs_the_gate() {
        assert!(HOOK.starts_with("#!/bin/sh\n"));
        assert!(HOOK.trim_end().ends_with("exec cargo xtask check"));
    }

    #[test]
    fn a_missing_hook_is_written() {
        assert_eq!(decide(&Found::Missing, true, false), Action::Write);
    }

    #[test]
    fn our_own_hook_is_kept_as_it_is() {
        assert_eq!(decide(&Found::Text(HOOK.into()), true, false), Action::Keep);
    }

    #[test]
    fn an_older_hook_of_ours_is_rewritten() {
        let older =
            "#!/bin/sh\n# Undercut's gate, written by `cargo xtask hook`\nexec cargo test\n";
        assert_eq!(
            decide(&Found::Text(older.into()), true, false),
            Action::Write
        );
    }

    #[test]
    fn someone_elses_hook_is_left_alone_unless_forced() {
        let theirs = "#!/bin/sh\nnpm test\n";
        assert!(matches!(
            decide(&Found::Text(theirs.into()), true, false),
            Action::Refuse(_)
        ));
        assert_eq!(
            decide(&Found::Text(theirs.into()), true, true),
            Action::Write
        );
    }

    #[test]
    fn a_hooks_folder_outside_this_repo_is_left_alone_unless_forced() {
        // core.hooksPath pointing at a shared folder: writing there would gate every repo with ours.
        assert!(matches!(
            decide(&Found::Missing, false, false),
            Action::Refuse(_)
        ));
        assert_eq!(decide(&Found::Missing, false, true), Action::Write);
    }

    /// A fresh folder under the system temp folder, `git init`ed when `git` is true.
    fn sandbox(name: &str, git: bool) -> PathBuf {
        let dir =
            std::env::temp_dir().join(format!("undercut-xtask-{}-{name}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).expect("temp folder");
        if git {
            let ok = SANDBOX
                .command(&dir)
                .args(["init", "-q"])
                .status()
                .expect("git runs")
                .success();
            assert!(ok, "git init in {}", dir.display());
        }
        dir
    }

    const SANDBOX: Git = Git { isolated: true };

    fn hook_file(repo: &Path) -> PathBuf {
        repo.join(".git/hooks/pre-push")
    }

    #[test]
    fn a_fresh_clone_gets_the_hook_and_it_can_run() {
        let repo = sandbox("fresh", true);
        install_hook_with(SANDBOX, &repo, false, true).expect("written");
        assert_eq!(
            std::fs::read_to_string(hook_file(&repo)).expect("hook"),
            HOOK
        );
        // A second run finds its own hook in place and keeps it.
        assert_eq!(install_hook_with(SANDBOX, &repo, false, true), Ok(()));
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = std::fs::metadata(hook_file(&repo))
                .expect("hook")
                .permissions()
                .mode();
            assert_eq!(mode & 0o111, 0o111, "{mode:o}");
        }
    }

    #[test]
    fn someone_elses_hook_fails_the_hook_task_and_only_warns_in_the_gate() {
        let repo = sandbox("foreign", true);
        std::fs::create_dir_all(repo.join(".git/hooks")).expect("hooks folder");
        std::fs::write(hook_file(&repo), "#!/bin/sh\nnpm test\n").expect("their hook");
        assert!(install_hook_with(SANDBOX, &repo, false, true).is_err());
        assert_eq!(install_hook_with(SANDBOX, &repo, false, false), Ok(()));
        assert_eq!(
            std::fs::read_to_string(hook_file(&repo)).expect("hook"),
            "#!/bin/sh\nnpm test\n"
        );
    }

    #[test]
    fn a_shared_hooks_folder_is_not_written() {
        let repo = sandbox("shared", true);
        let shared = sandbox("shared-hooks", false);
        let mut config = std::fs::read_to_string(repo.join(".git/config")).expect("config");
        // Forward slashes: git's config reads a backslash as an escape (Windows paths).
        let shared_path = shared.display().to_string().replace('\\', "/");
        config.push_str("[core]\n\thooksPath = ");
        config.push_str(&shared_path);
        config.push('\n');
        std::fs::write(repo.join(".git/config"), config).expect("config");
        assert!(install_hook_with(SANDBOX, &repo, false, true).is_err());
        assert!(!shared.join("pre-push").exists());
    }

    #[test]
    fn outside_a_git_checkout_the_hook_task_fails() {
        let dir = sandbox("not-git", false);
        assert!(
            SANDBOX
                .path(&dir, &["rev-parse", "--git-path", "hooks/pre-push"])
                .is_err()
        );
    }

    #[test]
    fn a_hook_that_is_not_text_is_left_alone_unless_forced() {
        let repo = sandbox("latin1", true);
        std::fs::create_dir_all(repo.join(".git/hooks")).expect("hooks folder");
        let theirs = b"#!/bin/sh\n# v\xe9rifi\xe9\nmake check\n";
        std::fs::write(hook_file(&repo), theirs).expect("their hook");
        assert!(install_hook_with(SANDBOX, &repo, false, true).is_err());
        assert_eq!(std::fs::read(hook_file(&repo)).expect("hook"), theirs);
        install_hook_with(SANDBOX, &repo, true, true).expect("forced");
        assert_eq!(
            std::fs::read_to_string(hook_file(&repo)).expect("hook"),
            HOOK
        );
    }

    #[cfg(unix)]
    #[test]
    fn a_linked_hook_is_never_written_through() {
        let repo = sandbox("linked", true);
        std::fs::create_dir_all(repo.join(".git/hooks")).expect("hooks folder");
        let target = repo.join("their-pre-push");
        std::fs::write(&target, "#!/bin/sh\nmake check\n").expect("their script");
        std::os::unix::fs::symlink(&target, hook_file(&repo)).expect("link");
        let e = install_hook_with(SANDBOX, &repo, false, true).expect_err("refused");
        assert!(e.contains("a link"), "{e}");
        install_hook_with(SANDBOX, &repo, true, true).expect("forced");
        assert_eq!(
            std::fs::read_to_string(&target).expect("their script"),
            "#!/bin/sh\nmake check\n"
        );
        assert_eq!(
            std::fs::read_to_string(hook_file(&repo)).expect("hook"),
            HOOK
        );
    }

    #[test]
    fn a_failing_step_stops_the_gate_and_names_itself() {
        let root = repo_root();
        let ok = [step("git runs", "git", &["--version"])];
        assert_eq!(run_steps(&root, &ok), Ok(()));
        let bad = [step("bad git", "git", &["no-such-command"])];
        let e = run_steps(&root, &bad).expect_err("git refuses");
        assert!(e.contains("bad git"), "{e}");
    }

    #[test]
    fn a_matching_hash_passes_whatever_its_line_ending() {
        assert_eq!(compare("abc\n", "abc\r\n"), Ok(()));
    }

    #[test]
    fn a_different_hash_fails_and_names_both() {
        let e = compare("abc\n", "abd\n").expect_err("different hashes");
        assert!(e.contains("abc") && e.contains("abd"), "{e}");
    }

    #[test]
    fn the_quick_steps_come_before_the_tests() {
        let names: Vec<_> = QUICK.iter().chain(FULL).map(|s| s.name).collect();
        let lints = names.iter().position(|n| *n == "rust lints");
        let tests = names.iter().position(|n| *n == "rust tests");
        assert!(lints < tests, "{names:?}");
    }
}
