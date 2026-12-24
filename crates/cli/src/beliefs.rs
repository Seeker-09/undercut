//! `undercut beliefs`: what the engine believed of the tyres part way through each race, beside what
//! the laps after that moment say on their own. An error bar is only honest if the second lands
//! inside the first as often as it says, and that only counts on laps the belief never saw.

use serde_json::{Value, json};
use undercut_engine::pace;
use undercut_engine::params::Params;
use undercut_engine::race::{Race, Tyre};
use undercut_engine::seen;

use crate::files;

/// The moments looked at, in hundredths of the race.
const MOMENTS: [u32; 3] = [30, 45, 60];
/// How old the old set is, in laps of a 57-lap race: about when a stop comes into question.
const OLD: f64 = 15.0;
/// How many times less sure the later laps are told to be to begin with than the parameters are, so
/// that they speak for themselves and not for what was believed before the race.
const VAGUE: f64 = 10.0;

/// Answers the command: one line of JSON for each race, moment and weight. `--params-dir DIR` reads
/// other parameters than the committed ones; `--learning A,B` weighs the race's own laps by each of
/// these in turn and not as the parameters say.
pub fn run(args: &[String]) -> Result<String, String> {
    let (folder, args) = files::params_dir(args);
    let (weights, paths) = match args {
        [flag, list, rest @ ..] if flag == "--learning" => (Some(weights(list)?), rest),
        rest => (None, rest),
    };
    let mut lines = Vec::new();
    for path in paths {
        let race = files::race(path)?;
        let wet = |t| matches!(t, Tyre::Intermediate | Tyre::Wet);
        if race.cars.iter().flat_map(|c| &c.laps).any(|l| wet(l.tyre)) {
            continue; // the engine says nothing of tyres on a wet track
        }
        let mut params = files::params_in(&race, folder)?;
        params.check(&race)?;
        let own = [params.pace.learning];
        for &weight in weights.as_deref().unwrap_or(&own) {
            params.pace.learning = weight;
            for moment in MOMENTS {
                lines.extend(at(&race, &params, moment).map(|v| v.to_string()));
            }
        }
    }
    Ok(lines.join("\n"))
}

fn weights(list: &str) -> Result<Vec<f64>, String> {
    let wrong = |_| format!("`--learning` takes numbers with commas between, not `{list}`");
    list.split(',').map(|w| w.parse().map_err(wrong)).collect()
}

fn at(race: &Race, params: &Params, moment: u32) -> Option<Value> {
    let lap = (race.laps * moment + 50) / 100;
    let ends = race.cars.iter().flat_map(|c| &c.laps);
    let t_ms = ends.filter(|l| l.n == lap).map(|l| l.end_ms).min()?;
    let believed = pace::learn(race, &seen::at(race, t_ms), params)?;
    let mut after = seen::at(race, i64::MAX);
    after.clean.retain(|l| l.lap > lap);
    let after = pace::learn(race, &after, &vague(params))?;
    let cost = |old, new| {
        let (then, later) = (
            believed.old_for_new(old, OLD, new),
            after.old_for_new(old, OLD, new),
        );
        [then.mean, then.sd, later.mean, later.sd]
    };
    Some(json!({
        "race": race.id, "moment": moment, "learning": params.pace.learning,
        "old mediums for hards": cost(Tyre::Medium, Tyre::Hard),
        "old hards for mediums": cost(Tyre::Hard, Tyre::Medium),
    }))
}

fn vague(params: &Params) -> Params {
    let mut params = params.clone();
    let pace = &mut params.pace;
    for belief in [
        &mut pace.trend,
        &mut pace.soft,
        &mut pace.hard,
        &mut pace.wear_soft,
        &mut pace.wear_medium,
        &mut pace.wear_hard,
    ] {
        belief.sd *= VAGUE;
    }
    pace.wear_alike = 0.0;
    params
}
