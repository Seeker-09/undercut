//! What had been seen by one moment: every line crossed, and the clean laps that tell pace.

use crate::race::{Lap, Race, Status, Tyre};
use crate::state::{self, RaceState};

/// Closer than this to the car ahead at the line, a car was held up.
const CLEAR_AIR_MS: i64 = 1_200;

/// A lap this far over the car's usual had a mistake or a yellow flag in it.
const SLOW_LAP: f64 = 1.03;

/// About one lap: the lap after a caution is run in a queue.
const AFTER_CAUTION_MS: i64 = 100_000;

/// A green lap in clear air, neither into nor out of the pits. `fit/`'s `laps.py` picks laps by
/// the same rules, and a test there holds the two together.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct CleanLap {
    /// The car's place in [`Race::cars`].
    pub car: usize,
    /// The lap.
    pub lap: u32,
    /// The tyres.
    pub tyre: Tyre,
    /// The laps they had done before it.
    pub age: u32,
    /// How long it took, in seconds.
    pub time_s: f64,
}

/// Everything known at one moment that a call may rest on.
#[derive(Debug, Clone, PartialEq)]
pub struct Seen {
    /// The timing screen.
    pub state: RaceState,
    /// When each car ended each lap, in seconds: `lines[lap][car]`, infinite where it has not.
    pub lines: Vec<Vec<f64>>,
    /// The laps that tell pace.
    pub clean: Vec<CleanLap>,
}

/// Looks at the race as it stood at `t_ms`. Reads nothing that happened later.
#[must_use]
pub fn at(race: &Race, t_ms: i64) -> Seen {
    let done: Vec<&[Lap]> = race
        .cars
        .iter()
        .map(|c| &c.laps[..c.laps.iter().take_while(|l| l.end_ms <= t_ms).count()])
        .collect();
    let laps = done.iter().filter_map(|d| d.last()).map(|l| l.n).max();
    let mut lines = vec![vec![f64::INFINITY; race.cars.len()]; laps.unwrap_or(0) as usize + 1];
    for (car, laps) in done.iter().enumerate() {
        for lap in *laps {
            lines[lap.n as usize][car] = seconds(lap.end_ms);
        }
    }
    let slow = cautions(race, t_ms);
    let mut clean = Vec::new();
    for (car, laps) in done.iter().enumerate() {
        let mine: Vec<&Lap> = laps
            .iter()
            .filter(|l| {
                let racing = l.n > 2 && !l.pit_in && !l.pit_out && l.tyre.is_slick();
                racing
                    && l.time_ms
                        .is_some_and(|t| t > 0 && is_green(l.end_ms, t, &slow))
            })
            .collect();
        let mut all: Vec<f64> = mine.iter().filter_map(|l| l.time_ms.map(seconds)).collect();
        let Some(usual) = median(&mut all) else {
            continue;
        };
        clean.extend(mine.iter().filter_map(|l| {
            let time_s = seconds(l.time_ms?);
            let ahead = done.iter().flat_map(|d| d.iter()).any(|other| {
                other.n == l.n
                    && (0..=CLEAR_AIR_MS).contains(&(l.end_ms - other.end_ms))
                    && !core::ptr::eq(other, *l)
            });
            (time_s <= usual * SLOW_LAP && !ahead).then_some(CleanLap {
                car,
                lap: l.n,
                tyre: l.tyre,
                age: l.age,
                time_s,
            })
        }));
    }
    Seen {
        state: state::at(race, t_ms),
        lines,
        clean,
    }
}

/// When the track was not green, as far as anyone knew: from and to.
fn cautions(race: &Race, t_ms: i64) -> Vec<(i64, i64)> {
    let known = race.track.iter().take_while(|c| c.t_ms <= t_ms).count();
    let ends = race.track[..known].iter().skip(1).map(|c| c.t_ms);
    race.track[..known]
        .iter()
        .zip(ends.chain([i64::MAX - AFTER_CAUTION_MS]))
        .filter(|(change, _)| change.status != Status::Green)
        .map(|(change, end)| (change.t_ms, end))
        .collect()
}

fn is_green(end_ms: i64, time_ms: i64, slow: &[(i64, i64)]) -> bool {
    !slow
        .iter()
        .any(|&(a, b)| a < end_ms && b + AFTER_CAUTION_MS > end_ms - time_ms)
}

/// The middle value, or the mean of the middle two.
pub fn median(values: &mut [f64]) -> Option<f64> {
    values.sort_by(f64::total_cmp);
    let half = values.len() / 2;
    match values.len() {
        0 => None,
        n if n % 2 == 1 => Some(values[half]),
        _ => Some(f64::midpoint(values[half - 1], values[half])),
    }
}

/// Milliseconds as seconds.
#[allow(clippy::cast_precision_loss)] // a race is far under 2^53 ms
#[must_use]
pub fn seconds(ms: i64) -> f64 {
    ms as f64 / 1000.0
}
