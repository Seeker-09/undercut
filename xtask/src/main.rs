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

/// `existing` is the hook file's text, if any; `in_repo` is whether git's hook folder is this
/// repo's own (not a shared `core.hooksPath` folder); `force` is `cargo xtask hook --force`.
fn decide(existing: Option<&str>, in_repo: bool, force: bool) -> Action {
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
    match existing {
        None => Action::Write,
        Some(text) if text == HOOK => Action::Keep,
        Some(text) if text.contains(HOOK_MARK) => Action::Write,
        Some(_) => Action::Refuse(
            "a pre-push hook that this task did not write is in place; left as it is. Make it run \
             `cargo xtask check`, or replace it with `cargo xtask hook --force`"
                .into(),
        ),
    }
}

fn git_path(root: &Path, args: &[&str]) -> Result<PathBuf, String> {
    let out = Command::new("git")
        .args(args)
        .current_dir(root)
        .output()
        .map_err(|e| format!("hook: could not run git: {e}"))?;
    if !out.status.success() {
        return Err("hook: not a git checkout".into());
    }
    Ok(root.join(String::from_utf8_lossy(&out.stdout).trim()))
}

/// Writes the pre-push hook if `decide` says so; `check` only warns where it refuses.
fn install_hook(root: &Path, force: bool, strict: bool) -> Result<(), String> {
    let path = git_path(root, &["rev-parse", "--git-path", "hooks/pre-push"])?;
    let git_dir = git_path(root, &["rev-parse", "--git-common-dir"])?;
    let in_repo = match (path.canonicalize(), git_dir.canonicalize()) {
        // The hook file may not exist yet: judge by its folder.
        (Ok(p), Ok(g)) => p.starts_with(g),
        (Err(_), Ok(g)) => path
            .parent()
            .and_then(|d| d.canonicalize().ok())
            .map_or_else(|| path.starts_with(&git_dir), |d| d.starts_with(g)),
        _ => false,
    };
    let existing = std::fs::read_to_string(&path).ok();
    match decide(existing.as_deref(), in_repo, force) {
        Action::Keep => Ok(()),
        Action::Refuse(why) if strict => Err(format!("hook: {why}")),
        Action::Refuse(why) => {
            eprintln!("xtask: warning: pre-push hook not written: {why}");
            Ok(())
        }
        Action::Write => {
            if let Some(dir) = path.parent() {
                std::fs::create_dir_all(dir)
                    .map_err(|e| format!("hook: {}: {e}", dir.display()))?;
            }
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
        assert_eq!(decide(None, true, false), Action::Write);
    }

    #[test]
    fn our_own_hook_is_kept_as_it_is() {
        assert_eq!(decide(Some(HOOK), true, false), Action::Keep);
    }

    #[test]
    fn an_older_hook_of_ours_is_rewritten() {
        let older =
            "#!/bin/sh\n# Undercut's gate, written by `cargo xtask hook`\nexec cargo test\n";
        assert_eq!(decide(Some(older), true, false), Action::Write);
    }

    #[test]
    fn someone_elses_hook_is_left_alone_unless_forced() {
        let theirs = "#!/bin/sh\nnpm test\n";
        assert!(matches!(
            decide(Some(theirs), true, false),
            Action::Refuse(_)
        ));
        assert_eq!(decide(Some(theirs), true, true), Action::Write);
    }

    #[test]
    fn a_hooks_folder_outside_this_repo_is_left_alone_unless_forced() {
        // core.hooksPath pointing at a shared folder: writing there would gate every repo with ours.
        assert!(matches!(decide(None, false, false), Action::Refuse(_)));
        assert_eq!(decide(None, false, true), Action::Write);
    }

    /// A fresh folder under the system temp folder, `git init`ed when `git` is true.
    fn sandbox(name: &str, git: bool) -> PathBuf {
        let dir =
            std::env::temp_dir().join(format!("undercut-xtask-{}-{name}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).expect("temp folder");
        if git {
            let ok = Command::new("git")
                .args(["init", "-q"])
                .current_dir(&dir)
                .status()
                .expect("git runs")
                .success();
            assert!(ok, "git init in {}", dir.display());
        }
        dir
    }

    fn hook_file(repo: &Path) -> PathBuf {
        repo.join(".git/hooks/pre-push")
    }

    #[test]
    fn a_fresh_clone_gets_the_hook_and_it_can_run() {
        let repo = sandbox("fresh", true);
        install_hook(&repo, false, true).expect("written");
        assert_eq!(
            std::fs::read_to_string(hook_file(&repo)).expect("hook"),
            HOOK
        );
        // A second run finds its own hook in place and keeps it.
        assert_eq!(install_hook(&repo, false, true), Ok(()));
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
        assert!(install_hook(&repo, false, true).is_err());
        assert_eq!(install_hook(&repo, false, false), Ok(()));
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
        assert!(install_hook(&repo, false, true).is_err());
        assert!(!shared.join("pre-push").exists());
    }

    #[test]
    fn outside_a_git_checkout_the_hook_task_fails() {
        let dir = sandbox("not-git", false);
        assert!(git_path(&dir, &["rev-parse", "--git-path", "hooks/pre-push"]).is_err());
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
