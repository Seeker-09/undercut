//! Reading what `fit/` wrote.

use std::path::Path;

use undercut_engine::race::{Race, SCHEMA};

/// Reads a race file and refuses one laid out for another engine.
pub fn race(path: &str) -> Result<Race, String> {
    let text = std::fs::read_to_string(path).map_err(|e| {
        let hint = if Path::new(path).exists() {
            ""
        } else {
            " (write them with `uv --directory fit run python -m undercut_fit races`)"
        };
        format!("{path}: {e}{hint}")
    })?;
    let race: Race = serde_json::from_str(&text).map_err(|e| format!("{path}: {e}"))?;
    if race.schema != SCHEMA {
        return Err(format!(
            "{path} has layout {}, this engine reads {SCHEMA}: write the races again",
            race.schema
        ));
    }
    Ok(race)
}
