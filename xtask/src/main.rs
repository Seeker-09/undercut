//! Undercut's gate and repo chores, the same on Linux, Windows and macOS:
//!
//! - `cargo xtask check`: the gate. Rust format, lints and tests, the determinism probe in a
//!   release build against `data/determinism/probe.sha256`, then the Python half (`fit/`): ruff,
//!   mypy and pytest. The pre-push hook runs it, so a red gate refuses the push.
//! - `cargo xtask quick`: the format and lint steps alone, for between edits.
//! - `cargo xtask hook`: write the pre-push hook (`check` writes it too when it is missing).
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
        "check" => install_hook_if_missing(&root)
            .and_then(|()| run_steps(&root, QUICK))
            .and_then(|()| run_steps(&root, FULL))
            .and_then(|()| determinism(&root)),
        "quick" => run_steps(&root, QUICK),
        "hook" => install_hook(&root),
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

fn hook_path(root: &Path) -> Result<PathBuf, String> {
    let out = Command::new("git")
        .args(["rev-parse", "--git-path", "hooks/pre-push"])
        .current_dir(root)
        .output()
        .map_err(|e| format!("hook: could not run git: {e}"))?;
    if !out.status.success() {
        return Err("hook: not a git checkout".into());
    }
    Ok(root.join(String::from_utf8_lossy(&out.stdout).trim()))
}

fn install_hook_if_missing(root: &Path) -> Result<(), String> {
    let path = hook_path(root)?;
    if std::fs::read_to_string(&path).is_ok_and(|text| text == HOOK) {
        return Ok(());
    }
    install_hook(root)
}

fn install_hook(root: &Path) -> Result<(), String> {
    let path = hook_path(root)?;
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir).map_err(|e| format!("hook: {}: {e}", dir.display()))?;
    }
    std::fs::write(&path, HOOK).map_err(|e| format!("hook: {}: {e}", path.display()))?;
    make_executable(&path)?;
    println!("xtask: pre-push hook written to {}", path.display());
    Ok(())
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
