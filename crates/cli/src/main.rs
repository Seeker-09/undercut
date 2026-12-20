//! Undercut's command line. Every question the engine answers is a command here first.

use std::process::ExitCode;

use undercut_engine::probe;

const USAGE: &str = "usage: undercut <command>

commands:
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
        Some((cmd, _)) => Err(format!("unknown command `{cmd}`")),
        None => Err("no command given".into()),
    }
}

fn determinism(args: &[String]) -> Result<String, String> {
    let mut seed = probe::SEED;
    let mut draws = probe::DRAWS;
    let mut rest = args.iter();
    while let Some(flag) = rest.next() {
        let value = rest
            .next()
            .ok_or_else(|| format!("`{flag}` needs a value"))?;
        match flag.as_str() {
            "--seed" => seed = number(flag, value)?,
            "--draws" => draws = number(flag, value)?,
            _ => return Err(format!("unknown option `{flag}`")),
        }
    }
    Ok(probe::hash(seed, draws))
}

fn number<T: std::str::FromStr>(flag: &str, value: &str) -> Result<T, String> {
    value
        .parse()
        .map_err(|_| format!("`{flag}` takes a whole number, not `{value}`"))
}
