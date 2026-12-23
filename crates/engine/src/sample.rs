//! A made-up race with known pace, tyres and stops: what the determinism probe plays on every
//! platform, and what the tests know the answers to. No real race is in it.

use std::collections::BTreeMap;

use crate::chance::Chance;
use crate::params::{
    Belief, Caution, Cautions, Field, Pace, Params, Policy, Rules, SCHEMA as PARAMS, Stop, Tyres,
};
use crate::race::{Car, Lap, Race, SCHEMA, Status, TrackChange, Tyre};

/// Seconds a lap gains from each lap run.
pub const TREND: f64 = 0.05;
/// Seconds each lap of age costs a soft, a medium and a hard.
pub const WEAR: [f64; 3] = [0.12, 0.08, 0.04];
/// A fresh soft, medium and hard against a fresh medium.
pub const COMPOUND: [f64; 3] = [-0.5, 0.0, 0.3];
/// Seconds between one car and the next one's pace.
pub const STEP: f64 = 0.08;
/// Laps.
pub const LAPS: u32 = 57;

/// Twenty cars start in order of pace, each stopping once, on a lap of its own, from mediums to
/// hards. A lap is 90 s.
#[must_use]
pub fn race(seed: u64) -> Race {
    let mut chance = Chance::new(seed, u64::MAX);
    let cars = (1..=20)
        .map(|n| car(n, 18 + (n * 7) % 13, &mut chance))
        .collect();
    Race {
        schema: SCHEMA,
        id: "2026-99".into(),
        season: 2026,
        round: 99,
        name: "Made-up Grand Prix".into(),
        circuit: "Nowhere".into(),
        date: "2026-12-31".into(),
        laps: LAPS,
        entry_to_line_ms: 4_000,
        inputs: BTreeMap::new(),
        cars,
        track: vec![TrackChange {
            t_ms: 0,
            status: Status::Green,
        }],
        pit_closed: vec![],
        weather: vec![],
        result: vec![],
    }
}

#[allow(clippy::cast_possible_truncation)] // a race is far under 2^63 ms
fn car(n: u32, stop: u32, chance: &mut Chance) -> Car {
    let mut clock = 2.0 * f64::from(n);
    let laps = (1..=LAPS).map(|lap| {
        let first = lap <= stop;
        let (k, age) = if first {
            (1, lap - 1)
        } else {
            (2, lap - stop - 1)
        };
        let to_go = f64::from(LAPS) / 2.0 - f64::from(lap);
        let pace = 90.0 + STEP * f64::from(n) + TREND * to_go + COMPOUND[k];
        let out = if lap == stop + 1 { 22.0 } else { 0.0 };
        let time = pace + WEAR[k] * f64::from(age) + 0.3 * chance.normal() + out;
        clock += time;
        let end_ms = libm::round(clock * 1000.0) as i64;
        Lap {
            n: lap,
            end_ms,
            time_ms: Some(libm::round(time * 1000.0) as i64),
            tyre: Tyre::SLICKS[k],
            age,
            pit_in: lap == stop,
            pit_out: lap == stop + 1,
            new_tyres: lap == stop + 1,
            entry_ms: (lap == stop).then_some(end_ms - 4_000),
            exit_ms: (lap == stop).then_some(end_ms + 18_000),
        }
    });
    Car {
        number: n,
        code: format!("C{n:02}"),
        team: String::new(),
        grid: n,
        new_sets: BTreeMap::from([(Tyre::Soft, 1), (Tyre::Medium, 1), (Tyre::Hard, 2)]),
        laps: laps.collect(),
    }
}

/// What might be believed before [`race`]: near the truth, and unsure of it.
#[must_use]
pub fn params() -> Params {
    let belief = |mean, sd| Belief { mean, sd };
    let caution = |per_lap, laps, laps_sd, lap_factor| Caution {
        per_lap,
        laps,
        laps_sd,
        lap_factor,
    };
    Params {
        schema: PARAMS,
        race: "2026-99".into(),
        fitted_through: "2026-12-30".into(),
        fitted_on: 1,
        pace: Pace {
            trend: belief(0.045, 0.02),
            soft: belief(-0.3, 0.4),
            hard: belief(0.2, 0.3),
            wear_soft: belief(0.1, 0.06),
            wear_medium: belief(0.07, 0.04),
            wear_hard: belief(0.05, 0.03),
            noise_s: 0.35,
            stint_s: 0.1,
            wear_alike: 0.5,
            learning: 1.0,
        },
        tyres: Tyres {
            life: BTreeMap::from([(Tyre::Soft, 0.6), (Tyre::Medium, 0.7), (Tyre::Hard, 0.8)]),
            cliff_s: 0.05,
        },
        stop: Stop {
            loss_s: belief(22.0, 1.0),
            spread_s: 1.5,
            slow_share: 0.1,
            slow_extra_s: 10.0,
            under_sc: 0.7,
            under_vsc: 0.7,
        },
        cautions: Cautions {
            sc: caution(0.008, 5.5, 2.5, 1.55),
            vsc: caution(0.01, 1.5, 0.9, 1.3),
            red: caution(0.002, 1.0, 0.0, 1.0),
        },
        field: Field {
            retire_per_lap: 0.002,
            grid_s: 0.08,
            car_sd: 0.3,
            pass_ease: -2.7,
            pass_bite: 2.0,
        },
        policy: Policy {
            base: -2.5,
            gain: 0.2,
            caution: 2.0,
            cover: 0.6,
            traffic: -0.2,
            age: 2.4,
            run: -1.7,
        },
        rules: Rules {
            points: vec![25.0, 18.0, 15.0, 12.0, 10.0, 8.0, 6.0, 4.0, 2.0, 1.0],
            compounds_needed: 2,
            sets_needed: 1,
            max_laps_on_a_set: 999,
        },
    }
}
