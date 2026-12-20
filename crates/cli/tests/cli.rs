//! The command line, run as a user runs it.

use std::process::Command;

fn undercut(args: &[&str]) -> std::process::Output {
    Command::new(env!("CARGO_BIN_EXE_undercut"))
        .args(args)
        .output()
        .expect("undercut runs")
}

#[test]
fn determinism_prints_the_probe_hash() {
    let out = undercut(&["determinism"]);
    assert!(out.status.success(), "{out:?}");
    let expected =
        undercut_engine::probe::hash(undercut_engine::probe::SEED, undercut_engine::probe::DRAWS);
    assert_eq!(
        String::from_utf8_lossy(&out.stdout),
        format!("{expected}\n")
    );
}

#[test]
fn determinism_takes_a_seed_and_a_draw_count() {
    let out = undercut(&["determinism", "--seed", "7", "--draws", "10"]);
    assert!(out.status.success(), "{out:?}");
    assert_eq!(
        String::from_utf8_lossy(&out.stdout).trim(),
        undercut_engine::probe::hash(7, 10)
    );
}

#[test]
fn an_unknown_command_fails_and_names_the_commands() {
    let out = undercut(&["pitnow"]);
    assert!(!out.status.success());
    let err = String::from_utf8_lossy(&out.stderr);
    assert!(err.contains("determinism"), "{err}");
}

#[test]
fn a_bad_number_fails_and_says_which() {
    let out = undercut(&["determinism", "--seed", "soft"]);
    assert!(!out.status.success());
    let err = String::from_utf8_lossy(&out.stderr);
    assert!(err.contains("--seed"), "{err}");
}
