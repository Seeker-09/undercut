//! `undercut explore`: every call every car had in a race, weighed: what the page shows.

use serde_json::{Value, json};
use undercut_engine::decide::{BLOCKS, Decision, Verdict};
use undercut_engine::params::Params;
use undercut_engine::race::{Car, Race, Status};
use undercut_engine::state;

use crate::call::{SEED, in_order};
use crate::gaps::notice_s;
use crate::{files, number, pairs};

/// Futures in each block unless told another: an eighth of a live call's, for a race has over
/// a thousand calls. The range hardly moves with it, for most of the doubt is not luck.
const FUTURES: u32 = 20;

/// Answers the command, as one line of JSON.
pub fn run(args: &[String]) -> Result<String, String> {
    let (path, flags) = args.split_first().ok_or("`explore` needs a race file")?;
    let mut futures = FUTURES;
    for (flag, value) in pairs(flags)? {
        match flag {
            "--futures" => futures = number::<u32>(flag, value)?.div_ceil(64).max(2),
            _ => return Err(format!("unknown option `{flag}`")),
        }
    }
    let race = files::race(path)?;
    let params = files::params(&race, None)?;
    params.check(&race)?;
    let asked: Vec<(&Car, u32)> = race
        .cars
        .iter()
        .flat_map(|car| car.laps.iter().map(move |l| (car, l.n)))
        .collect();
    let count = u64::try_from(asked.len()).map_err(|e| e.to_string())?;
    let calls = in_order(count, |k| {
        let (car, lap) = asked[usize::try_from(k).unwrap_or(0)];
        weigh(&race, &params, car.number, lap, futures)
    });
    let mut calls = calls.into_iter();
    let cars: Vec<Value> = race
        .cars
        .iter()
        .map(|car| {
            let laps: Vec<Value> = car
                .laps
                .iter()
                .zip(calls.by_ref())
                .map(|(lap, call)| {
                    let t = state::deadline(&race, car.number, lap.n).unwrap_or(lap.end_ms);
                    let place = state::at(&race, lap.end_ms)
                        .car(car.number)
                        .map_or(0, |c| c.position);
                    let status = match state::at(&race, t).status {
                        Status::Green => "",
                        Status::Vsc => "vsc",
                        Status::Sc | Status::ScEnding => "sc",
                        Status::Red => "red",
                    };
                    json!({"lap": lap.n, "place": place, "tyre": format!("{:?}", lap.tyre),
                           "age": lap.age, "in": lap.pit_in, "status": status,
                           "notice_s": notice_s(&race, car.number, lap.n), "options": call})
                })
                .collect();
            json!({"number": car.number, "code": car.code, "grid": car.grid, "laps": laps})
        })
        .collect();
    Ok(json!({
        "race": race.id, "name": race.name, "season": race.season, "laps": race.laps,
        "futures": BLOCKS * u64::from(futures), "cars": cars,
    })
    .to_string())
}

/// Each option's points, mean place, the places nine in ten futures end between, and the points
/// gained on staying out with their range; or, in words, why it cannot tell.
fn weigh(race: &Race, params: &Params, car: u32, lap: u32, futures: u32) -> Value {
    let decision = match Decision::new(race, params, car, lap, SEED) {
        Ok(decision) => decision,
        Err(why) => return json!(why),
    };
    let calls = decision.options();
    let blocks: Vec<_> = (0..BLOCKS)
        .map(|k| decision.block(k, futures, &calls))
        .collect();
    let each = decision.verdicts(&calls, &blocks);
    each.iter().map(row).collect()
}

fn row(v: &Verdict) -> Value {
    let (low, high) = v.gained.range();
    let two = |x: f64| (x * 100.0).round() / 100.0;
    json!([
        two(v.points),
        two(v.place),
        v.places.0,
        v.places.1,
        two(v.gained.mean),
        two(low),
        two(high),
        two(v.unseen)
    ])
}
