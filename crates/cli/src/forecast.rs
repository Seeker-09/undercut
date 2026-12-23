//! `undercut forecast`: every race foretold from five moments of it, for the backtest to score.

use serde_json::{Value, json};
use undercut_engine::decide::{BLOCKS, Decision, FUTURES, forecaster};
use undercut_engine::params::Params;
use undercut_engine::race::Race;
use undercut_engine::seen::{CleanLap, seconds};
use undercut_engine::{seen, state};

use crate::call::{SEED, in_order};
use crate::files;

/// The moments, in hundredths of the race.
const MOMENTS: [u32; 5] = [15, 30, 45, 60, 75];

/// How many laps ahead of a moment lap times are foretold.
const AHEAD: u32 = 15;

/// Answers the command: one line of JSON for each race and moment. `--params-dir DIR` first reads
/// other parameters than the committed ones, which is how the backtest takes a factor out.
pub fn run(args: &[String]) -> Result<String, String> {
    let (folder, paths) = match args {
        [flag, folder, paths @ ..] if flag == "--params-dir" => (Some(folder), paths),
        paths => (None, paths),
    };
    let mut lines = Vec::new();
    for path in paths {
        let race = files::race(path)?;
        let own = folder.map(|folder| format!("{folder}/{}.toml", race.id));
        let params = files::params(&race, own.as_deref())?;
        for moment in MOMENTS {
            lines.push(at(&race, &params, moment).to_string());
        }
    }
    Ok(lines.join("\n"))
}

fn at(race: &Race, params: &Params, moment: u32) -> Value {
    let lap = (race.laps * moment + 50) / 100;
    let ends = race.cars.iter().flat_map(|c| &c.laps);
    let Some(t_ms) = ends.filter(|l| l.n == lap).map(|l| l.end_ms).min() else {
        return json!({"race": race.id, "moment": moment, "lap": lap, "cannot": "never run"});
    };
    let decision = match forecaster(race, params, t_ms, SEED) {
        Ok(decision) => decision,
        Err(why) => {
            return json!({"race": race.id, "moment": moment, "lap": lap, "cannot": why});
        }
    };
    let blocks = in_order(BLOCKS, |k| decision.forecast(k, FUTURES / 4, race.laps));
    let now = state::at(race, t_ms);
    let sum = |pick: &dyn Fn(usize) -> Vec<u32>| {
        let each: Vec<Vec<u32>> = (0..blocks.len()).map(pick).collect();
        (0..each[0].len())
            .map(|i| each.iter().map(|b| b[i]).sum::<u32>())
            .collect::<Vec<_>>()
    };
    let cars: Vec<Value> = race
        .cars
        .iter()
        .enumerate()
        .filter_map(|(i, car)| {
            let seen = now.car(car.number).filter(|c| !c.stopped)?;
            Some(json!({
                "number": car.number,
                "position": seen.position,
                "places": sum(&|b| blocks[b].places[i].clone()),
                "next_stop": sum(&|b| blocks[b].next_stop[i].clone()),
            }))
        })
        .collect();
    let laps = lap_times(race, &decision, t_ms, lap);
    json!({"race": race.id, "moment": moment, "lap": lap, "cars": cars, "laps": laps})
}

/// Every clean lap run soon after the moment: car, lap, tyre, its age, laps ahead, whether on the
/// set then on the car, and the seconds it took over the forecast.
fn lap_times(race: &Race, decision: &Decision, t_ms: i64, from: u32) -> Vec<Value> {
    let then = seen::at(race, t_ms);
    let whole = seen::at(race, i64::MAX);
    let soon = |l: &&CleanLap| l.lap > from && l.lap <= from + AHEAD;
    let scale = seconds(90_000) / decision.pace().best().scale().time / 90.0;
    whole
        .clean
        .iter()
        .filter(soon)
        .filter_map(|l| {
            let car = then.state.car(race.cars[l.car].number)?;
            let same = car.tyre == l.tyre && car.laps_done + 1 + l.age == l.lap + car.tyre_age;
            let expected = decision.lap_s(l.car, l.lap, l.tyre, l.age, same);
            let over = (l.time_s - expected) * scale;
            let over = thousandths(over);
            Some(json!([
                car.number,
                l.lap,
                format!("{:?}", l.tyre).to_uppercase(),
                l.age,
                l.lap - from,
                same,
                over
            ]))
        })
        .collect()
}

fn thousandths(x: f64) -> f64 {
    (x * 1000.0).round() / 1000.0
}
