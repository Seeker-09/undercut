//! Reading what `fit/` wrote.

use std::path::Path;

use undercut_engine::params::Params;
use undercut_engine::race::{Race, SCHEMA};

/// Reads a race file and refuses one laid out for another engine.
pub fn race(path: &str) -> Result<Race, String> {
    let text = read(path, "races")?;
    let race: Race = serde_json::from_str(&text).map_err(|e| format!("{path}: {e}"))?;
    if race.schema != SCHEMA {
        return Err(format!(
            "{path} has layout {}, this engine reads {SCHEMA}: write the races again",
            race.schema
        ));
    }
    Ok(race)
}

/// Reads a race's parameter file: the one named, or the race's own.
pub fn params(race: &Race, path: Option<&str>) -> Result<Params, String> {
    let own = format!("data/params/{}.toml", race.id);
    let path = path.unwrap_or(&own);
    let hint = format!("params {}", race.id);
    toml::from_str(&read(path, &hint)?).map_err(|e| format!("{path}: {e}"))
}

/// Splits `--params-dir DIR` off the front of a command's arguments.
pub fn params_dir(args: &[String]) -> (Option<&str>, &[String]) {
    match args {
        [flag, folder, rest @ ..] if flag == "--params-dir" => (Some(folder), rest),
        rest => (None, rest),
    }
}

/// Reads a race's parameters from a folder, or the committed ones.
pub fn params_in(race: &Race, folder: Option<&str>) -> Result<Params, String> {
    let own = folder.map(|folder| format!("{folder}/{}.toml", race.id));
    params(race, own.as_deref())
}

fn read(path: &str, written_by: &str) -> Result<String, String> {
    std::fs::read_to_string(path).map_err(|e| {
        let hint = if Path::new(path).exists() {
            String::new()
        } else {
            format!(" (write it with `uv --directory fit run python -m undercut_fit {written_by}`)")
        };
        format!("{path}: {e}{hint}")
    })
}
