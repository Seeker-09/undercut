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

/// Two cars, three laps: 4 pits at the end of lap 1.
const RACE: &str = r#"{"schema":2,"id":"2026-01","season":2026,"round":1,"name":"Test Grand Prix",
"circuit":"Test","date":"2026-03-08","laps":3,"entry_to_line_ms":4000,"inputs":{},
"cars":[{"number":4,"code":"NOR","team":"M","grid":1,"new_sets":{"HARD":1,"MEDIUM":2,"SOFT":3},
"laps":[{"n":1,"end_ms":90000,"time_ms":90000,"tyre":"MEDIUM","age":0,"in":true,"entry_ms":86000,"exit_ms":106000},
{"n":2,"end_ms":200000,"time_ms":110000,"tyre":"HARD","age":0,"out":true,"new_tyres":true},
{"n":3,"end_ms":290000,"time_ms":90000,"tyre":"HARD","age":1}]},
{"number":63,"code":"RUS","team":"M","grid":2,"new_sets":{"HARD":1},
"laps":[{"n":1,"end_ms":91000,"time_ms":91000,"tyre":"MEDIUM","age":0},
{"n":2,"end_ms":182000,"time_ms":91000,"tyre":"MEDIUM","age":1},
{"n":3,"end_ms":273000,"time_ms":91000,"tyre":"MEDIUM","age":2}]}],
"track":[{"t_ms":0,"status":"green"}],"pit_closed":[],"weather":[],"result":[]}"#;

fn race_file(name: &str, text: &str) -> String {
    let path = std::path::Path::new(env!("CARGO_TARGET_TMPDIR")).join(name);
    std::fs::write(&path, text).expect("the race is written");
    path.to_string_lossy().into_owned()
}

#[test]
fn positions_lists_each_car_at_each_line() {
    let out = undercut(&["positions", &race_file("positions.json", RACE)]);
    assert!(out.status.success(), "{out:?}");
    assert_eq!(
        String::from_utf8_lossy(&out.stdout),
        "1 4 1\n2 4 2\n3 4 2\n1 63 2\n2 63 1\n3 63 1\n"
    );
}

#[test]
fn state_shows_the_race_at_the_last_moment_to_call() {
    let race = race_file("state.json", RACE);
    let out = undercut(&["state", &race, "--car", "63", "--lap", "2"]);
    let text = String::from_utf8_lossy(&out.stdout);
    assert!(text.contains("lap 2 of 3"), "{text}");
    assert!(
        text.contains("0:02:55"),
        "182 s, less 4 to the entry and 3 for the call: {text}"
    );
    assert!(
        text.lines().any(|l| l.contains("63") && l.ends_with('<')),
        "{text}"
    );
}

#[test]
fn a_race_file_of_another_layout_is_refused() {
    let race = race_file("layout.json", &RACE.replace("\"schema\":2", "\"schema\":9"));
    let out = undercut(&["positions", &race]);
    assert!(!out.status.success());
    let err = String::from_utf8_lossy(&out.stderr);
    assert!(err.contains("layout 9"), "{err}");
}

#[test]
fn both_halves_pick_the_same_clean_laps() {
    // `fit/tests/test_laps.py` reads the same two files.
    let fixture = |name: &str| {
        let path = format!("{}/../../data/fixtures/{name}", env!("CARGO_MANIFEST_DIR"));
        std::fs::read_to_string(path).expect("the fixture is there")
    };
    let race: undercut_engine::race::Race =
        serde_json::from_str(&fixture("clean-laps.race.json")).expect("a race");
    let expected: Vec<(u32, u32, undercut_engine::race::Tyre, u32, i64)> =
        serde_json::from_str(&fixture("clean-laps.json")).expect("laps");
    let whole = undercut_engine::seen::at(&race, i64::MAX);
    #[allow(clippy::cast_possible_truncation)] // a lap is under 2^31 ms
    let picked: Vec<_> = whole
        .clean
        .iter()
        .map(|l| {
            let ms = (l.time_s * 1000.0).round() as i64;
            (race.cars[l.car].number, l.lap, l.tyre, l.age, ms)
        })
        .collect();
    assert_eq!(picked, expected);
}

/// A race of eight cars, 24 laps, and what is believed before it.
fn fixture_call(more: &[&str]) -> std::process::Output {
    let root = env!("CARGO_MANIFEST_DIR");
    let race = format!("{root}/../../data/fixtures/dry.race.json");
    let params = format!("{root}/../../data/fixtures/dry.params.toml");
    let mut args = vec!["call", &race, "--params", &params, "--futures", "640"];
    args.extend(more);
    undercut(&args)
}

#[test]
fn call_weighs_four_options_and_says_the_same_every_time() {
    let ask = || fixture_call(&["--car", "9", "--lap", "10"]);
    let (first, second) = (ask(), ask());
    assert!(first.status.success(), "{first:?}");
    assert_eq!(first.stdout, second.stdout);
    let text = String::from_utf8_lossy(&first.stdout);
    for option in ["stay out", "pit for soft", "pit for medium", "pit for hard"] {
        assert!(text.contains(option), "{text}");
    }
    let other = fixture_call(&["--car", "9", "--lap", "10", "--seed", "1"]);
    assert_ne!(first.stdout, other.stdout);
}

#[test]
fn call_says_when_it_cannot_tell() {
    let out = fixture_call(&["--car", "9", "--lap", "24"]);
    assert!(out.status.success(), "{out:?}");
    let text = String::from_utf8_lossy(&out.stdout);
    assert!(text.starts_with("can't tell: "), "{text}");
}

#[test]
fn a_race_without_parameters_says_how_to_make_them() {
    let out = undercut(&["gaps", &race_file("gaps.json", RACE)]);
    assert!(!out.status.success());
    let err = String::from_utf8_lossy(&out.stderr);
    assert!(err.contains("params 2026-01"), "{err}");
}

#[test]
fn speed_fails_when_it_is_too_slow() {
    let out = undercut(&["speed", "--within", "0", "--futures", "640"]);
    assert!(!out.status.success());
    let err = String::from_utf8_lossy(&out.stderr);
    assert!(err.contains("ms allowed"), "{err}");
}
