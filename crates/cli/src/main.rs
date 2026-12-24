//! Undercut's command line. Every question the engine answers is a command here first.

mod beliefs;
mod call;
mod explore;
mod features;
mod files;
mod forecast;
mod gaps;
mod show;
mod speed;

use std::process::ExitCode;

use undercut_engine::probe;

const USAGE: &str = "usage: undercut <command>

commands:
  state <race.json> --car N --lap N    the race as the pit wall saw it at the last moment it could
                                       call that car in on that lap
  call <race.json> --car N --lap N     what each option at the end of that lap is worth, judged only on
       [--params FILE] [--futures N]   what was known then
       [--seed N]
  gaps <race.json> [--json]            the calls in a race that were worse than another the team had,
                                       by more than chance, in points
  explore <race.json> [--futures N]    every call every car had in a race, weighed, as JSON: what the
                                       page shows
  features <race.json>...              every call every team had, as its pit wall saw it, and what it
                                       did: what `fit/` learns teams' habits from
  beliefs [--params-dir DIR]           what the laps so far had it believe of tyres, and what the laps
       [--learning A,B] <race.json>... after say, as JSON lines: what its error bars are checked on
  forecast [--params-dir DIR]
       <race.json>...                  the whole field's race foretold at five moments of each race, as
                                       JSON lines: what the backtest scores
  positions <race.json>                every car's position each time it crossed the line
  speed [--within MS] [--futures N]    how long one live call takes on this machine; fails if longer
                                       than MS milliseconds
  determinism [--seed N] [--draws N]   print the determinism probe's SHA-256 (CI compares it on
                                       Linux, Windows and macOS ARM with data/determinism/probe.sha256)";

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match run(&args) {
        Ok(out) => {
            println!("{out}");
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("undercut: {e}\n\n{USAGE}");
            ExitCode::FAILURE
        }
    }
}

fn run(args: &[String]) -> Result<String, String> {
    match args.split_first() {
        Some((cmd, rest)) if cmd == "determinism" => determinism(rest),
        Some((cmd, rest)) if cmd == "state" => state(rest),
        Some((cmd, rest)) if cmd == "call" => call::run(rest),
        Some((cmd, rest)) if cmd == "gaps" => gaps::run(rest),
        Some((cmd, rest)) if cmd == "explore" => explore::run(rest),
        Some((cmd, rest)) if cmd == "features" => features::run(rest),
        Some((cmd, rest)) if cmd == "beliefs" => beliefs::run(rest),
        Some((cmd, rest)) if cmd == "forecast" => forecast::run(rest),
        Some((cmd, rest)) if cmd == "speed" => speed::run(rest),
        Some((cmd, rest)) if cmd == "positions" => {
            let [path] = rest else {
                return Err("`positions` takes one race file".into());
            };
            Ok(show::positions(&files::race(path)?))
        }
        Some((cmd, _)) => Err(format!("unknown command `{cmd}`")),
        None => Err("no command given".into()),
    }
}

fn state(args: &[String]) -> Result<String, String> {
    let (path, flags) = args.split_first().ok_or("`state` needs a race file")?;
    let (mut car, mut lap) = (None, None);
    for (flag, value) in pairs(flags)? {
        match flag {
            "--car" => car = Some(number(flag, value)?),
            "--lap" => lap = Some(number(flag, value)?),
            _ => return Err(format!("unknown option `{flag}`")),
        }
    }
    let (car, lap) = car.zip(lap).ok_or("`state` needs --car and --lap")?;
    show::state(&files::race(path)?, car, lap)
}

fn determinism(args: &[String]) -> Result<String, String> {
    let mut seed = probe::SEED;
    let mut draws = probe::DRAWS;
    for (flag, value) in pairs(args)? {
        match flag {
            "--seed" => seed = number(flag, value)?,
            "--draws" => draws = number(flag, value)?,
            _ => return Err(format!("unknown option `{flag}`")),
        }
    }
    Ok(probe::hash(seed, draws))
}

/// The options as `--name value` pairs.
fn pairs(args: &[String]) -> Result<Vec<(&str, &str)>, String> {
    args.chunks(2)
        .map(|pair| match pair {
            [flag, value] => Ok((flag.as_str(), value.as_str())),
            _ => Err(format!("`{}` needs a value", pair[0])),
        })
        .collect()
}

fn number<T: std::str::FromStr>(flag: &str, value: &str) -> Result<T, String> {
    value
        .parse()
        .map_err(|_| format!("`{flag}` takes a whole number, not `{value}`"))
}
