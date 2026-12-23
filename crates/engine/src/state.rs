//! The race as the pit wall saw it at one moment, and the moment itself: the last at which a team
//! could still call its car in on a given lap.

use std::collections::{BTreeMap, BTreeSet};

use crate::race::{Car, Lap, Race, Status, Tyre, Weather};

/// How long before the pit entry a call must be made: the radio message and the driver's answer.
pub const CALL_MS: i64 = 3_000;

/// How much longer than at racing speed a car takes from the pit entry to the line while the race is
/// slowed, in tenths: about a virtual safety car's pace.
const SLOWED_TENTHS: i64 = 13;

/// A car that has not crossed the line for this many times its usual lap has stopped.
const STOPPED_AFTER_LAPS: f64 = 1.8;
/// The same where the lap began in the pits or the race was slowed during it.
const STOPPED_AFTER_SLOW_LAPS: f64 = 2.7;

/// One car, as the timing screen showed it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CarNow {
    /// The car's number.
    pub number: u32,
    /// Where it runs, from 1.
    pub position: usize,
    /// The laps it has completed.
    pub laps_done: u32,
    /// When it last crossed the line; for a car yet to finish lap 1, the start.
    pub crossed_ms: i64,
    /// Seconds behind the leader in milliseconds, at the last lap both have finished; `None` before
    /// lap 1 ends.
    pub gap_ms: Option<i64>,
    /// The tyres on the car.
    pub tyre: Tyre,
    /// How many laps those tyres have done.
    pub tyre_age: u32,
    /// The laps this car has pitted at the end of.
    pub stops: Vec<u32>,
    /// The dry compounds it has raced on so far.
    pub used: BTreeSet<Tyre>,
    /// The unused sets of each dry compound it has left.
    pub new_sets: BTreeMap<Tyre, u32>,
    /// Whether it is in the pit lane.
    pub in_pit: bool,
    /// Whether it has stopped for good, as far as anyone can see.
    pub stopped: bool,
}

/// The race at one moment.
#[derive(Debug, Clone, PartialEq)]
pub struct RaceState {
    /// The moment.
    pub t_ms: i64,
    /// The race's length in laps.
    pub laps: u32,
    /// The lap the leader is on.
    pub lap: u32,
    /// The cars, in race order, stopped ones last.
    pub cars: Vec<CarNow>,
    /// The track's state.
    pub status: Status,
    /// When it took that state.
    pub status_since_ms: i64,
    /// Whether the pit lane's entry is closed.
    pub pit_closed: bool,
    /// The last weather reading.
    pub weather: Option<Weather>,
}

impl RaceState {
    /// The car with this number.
    #[must_use]
    pub fn car(&self, number: u32) -> Option<&CarNow> {
        self.cars.iter().find(|c| c.number == number)
    }
}

/// The last moment a team could call this car in at the end of `lap`; `None` where the car never
/// finished that lap.
///
/// It is when the car reached the pit entry, less the time the call takes. A car that stayed out
/// drove from there to the line at racing speed, or slower where the race was slowed. When a car got
/// somewhere is where to stand to look, not something the state then shows.
#[must_use]
pub fn deadline(race: &Race, number: u32, lap: u32) -> Option<i64> {
    let car = race.cars.iter().find(|c| c.number == number)?;
    let lap = car.laps.iter().find(|l| l.n == lap)?;
    let entry = lap.entry_ms.unwrap_or_else(|| {
        // Slowed only if it was so by the earlier of the two moments: the signal may not move the
        // question to before itself.
        let slowed = lap.end_ms - race.entry_to_line_ms * SLOWED_TENTHS / 10;
        if status_at(race, slowed - CALL_MS).0 == Status::Green {
            lap.end_ms - race.entry_to_line_ms
        } else {
            slowed
        }
    });
    Some(entry.min(lap.end_ms) - CALL_MS)
}

/// How long before the pit entry the race was slowed, for a call made while it is; `None` on a
/// green track, or where the car never finished that lap.
#[must_use]
pub fn notice_ms(race: &Race, number: u32, lap: u32) -> Option<i64> {
    let entry = deadline(race, number, lap)? + CALL_MS;
    let then = at(race, entry - CALL_MS);
    (then.status != Status::Green).then_some(entry - then.status_since_ms)
}

/// The track's state at a moment, and when it took it.
pub(crate) fn status_at(race: &Race, t_ms: i64) -> (Status, i64) {
    let change = race.track.iter().take_while(|c| c.t_ms <= t_ms).last();
    change.map_or((Status::Green, 0), |c| (c.status, c.t_ms))
}

/// The race as it stood at `t_ms`. Reads nothing that happened later.
#[must_use]
pub fn at(race: &Race, t_ms: i64) -> RaceState {
    let (status, status_since_ms) = status_at(race, t_ms);
    let mut cars: Vec<CarNow> = race
        .cars
        .iter()
        .map(|car| car_at(race, car, t_ms, status))
        .collect();
    let grid: BTreeMap<u32, u32> = race.cars.iter().map(|c| (c.number, c.grid)).collect();
    // Most laps first, then whoever crossed the line first; on lap 1, the grid.
    cars.sort_by_key(|c| {
        (
            c.stopped,
            core::cmp::Reverse(c.laps_done),
            c.crossed_ms,
            grid[&c.number],
            c.number,
        )
    });
    let leader = cars.first().map(|c| (c.number, c.laps_done));
    let crossed = |number: u32, lap: u32| {
        let car = race.cars.iter().find(|c| c.number == number)?;
        let lap = car.laps.iter().find(|l| l.n == lap)?;
        // A car that stopped a lap up on the leader ran laps the leader has yet to.
        (lap.end_ms <= t_ms).then_some(lap.end_ms)
    };
    for (i, car) in cars.iter_mut().enumerate() {
        car.position = i + 1;
        car.gap_ms = leader
            .and_then(|(number, _)| crossed(number, car.laps_done))
            .map(|led| car.crossed_ms - led);
    }
    RaceState {
        t_ms,
        laps: race.laps,
        lap: leader.map_or(1, |(_, done)| (done + 1).min(race.laps)),
        cars,
        status,
        status_since_ms,
        pit_closed: race
            .pit_closed
            .iter()
            .any(|c| c.from_ms <= t_ms && c.to_ms.is_none_or(|to| to > t_ms)),
        weather: race
            .weather
            .iter()
            .take_while(|w| w.t_ms <= t_ms)
            .last()
            .copied(),
    }
}

fn car_at(race: &Race, car: &Car, t_ms: i64, status: Status) -> CarNow {
    let done: Vec<&Lap> = car.laps.iter().take_while(|l| l.end_ms <= t_ms).collect();
    let last = done.last().copied();
    let entered = |l: &&Lap| l.pit_in && l.entry_ms.unwrap_or(l.end_ms) <= t_ms;
    let left = |l: &Lap| l.exit_ms.unwrap_or(l.end_ms) <= t_ms;
    let visits: Vec<&Lap> = car.laps.iter().filter(entered).collect();
    let in_pit = visits.last().is_some_and(|l| !left(l));
    // The tyres on the car now are those of the lap it is on, once it is out of the pits on them.
    // A lap that never finished is not in the file, so its tyres are read from the last lap's.
    let now = match car.laps.get(done.len()) {
        Some(next) if !(next.pit_out && in_pit) => Some((next.tyre, next.age)),
        _ => last.map(|l| (l.tyre, l.age + 1)),
    };
    let (tyre, tyre_age) = now.unwrap_or((Tyre::Unknown, 0));
    // Tyres are seen once the car has been on them: every finished lap's, and the current ones.
    let raced = done.iter().map(|l| l.tyre).chain([tyre]);
    let used = raced.filter(|t| t.is_slick()).collect();
    CarNow {
        number: car.number,
        position: 0,
        laps_done: last.map_or(0, |l| l.n),
        crossed_ms: last.map_or(0, |l| l.end_ms),
        gap_ms: None,
        tyre,
        tyre_age,
        stops: visits.iter().map(|l| l.n).collect(),
        used,
        new_sets: sets_left(car, &done, tyre, tyre_age),
        in_pit,
        stopped: status != Status::Red && !in_pit && has_stopped(race, &done, t_ms),
    }
}

/// The grid's unused sets, less each one this race has opened so far.
fn sets_left(car: &Car, done: &[&Lap], tyre: Tyre, tyre_age: u32) -> BTreeMap<Tyre, u32> {
    let mut left = car.new_sets.clone();
    let opened = done
        .iter()
        .filter(|l| l.age == 0)
        .map(|l| l.tyre)
        .chain((tyre_age == 0).then_some(tyre));
    for tyre in opened {
        if let Some(n) = left.get_mut(&tyre) {
            *n = n.saturating_sub(1);
        }
    }
    left
}

/// How much of a spell was spent under a red flag.
fn red_ms(race: &Race, from_ms: i64, to_ms: i64) -> i64 {
    let ends = race.track.iter().skip(1).map(|c| c.t_ms).chain([to_ms]);
    race.track
        .iter()
        .zip(ends)
        .filter(|(change, _)| change.status == Status::Red)
        .map(|(change, end)| (end.min(to_ms) - change.t_ms.max(from_ms)).max(0))
        .sum()
}

/// Whether a car has gone too long without crossing the line to be still running.
#[allow(clippy::cast_precision_loss)] // lap times in ms are far under 2^53
fn has_stopped(race: &Race, done: &[&Lap], t_ms: i64) -> bool {
    let Some(last) = done.last() else {
        return false;
    };
    let mut recent: Vec<i64> = done
        .iter()
        .rev()
        .take(5)
        .filter_map(|l| l.time_ms)
        .collect();
    recent.sort_unstable();
    let running_ms = t_ms - last.end_ms - red_ms(race, last.end_ms, t_ms);
    let slowed = race
        .track
        .iter()
        .any(|c| c.status != Status::Green && (last.end_ms..=t_ms).contains(&c.t_ms))
        || status_at(race, last.end_ms).0 != Status::Green;
    let patience = if slowed || last.pit_in {
        STOPPED_AFTER_SLOW_LAPS
    } else {
        STOPPED_AFTER_LAPS
    };
    recent
        .get(recent.len() / 2)
        .is_some_and(|&usual| running_ms as f64 > patience * usual as f64)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::race::{Closure, SCHEMA, TrackChange};
    use proptest::prelude::*;

    /// A car running even laps: a start offset, a lap time, and stops as (in-lap, new tyre).
    fn car(number: u32, grid: u32, lap_ms: i64, laps: u32, stops: &[(u32, Tyre)]) -> Car {
        let mut out = Vec::new();
        let (mut clock, mut tyre, mut age) = (i64::from(grid) * 200, Tyre::Medium, 0);
        for n in 1..=laps {
            let stop = stops.iter().find(|(lap, _)| *lap == n);
            let came_out = stops.iter().find(|(lap, _)| lap + 1 == n);
            if let Some((_, new)) = came_out {
                (tyre, age) = (*new, 0);
            }
            let time = lap_ms + if came_out.is_some() { 18_000 } else { 0 };
            clock += time;
            out.push(Lap {
                n,
                end_ms: clock,
                time_ms: Some(time),
                tyre,
                age,
                pit_in: stop.is_some(),
                pit_out: came_out.is_some(),
                new_tyres: came_out.is_some(),
                entry_ms: stop.map(|_| clock - 5_000),
                exit_ms: stop.map(|_| clock + 15_000),
            });
            age += 1;
        }
        Car {
            number,
            code: format!("C{number}"),
            team: String::new(),
            grid,
            new_sets: BTreeMap::from([(Tyre::Medium, 2), (Tyre::Hard, 1), (Tyre::Soft, 0)]),
            laps: out,
        }
    }

    fn race(laps: u32, cars: Vec<Car>) -> Race {
        Race {
            schema: SCHEMA,
            id: "test".into(),
            season: 2026,
            round: 1,
            name: String::new(),
            circuit: String::new(),
            date: String::new(),
            laps,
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

    fn numbers(state: &RaceState) -> Vec<u32> {
        state.cars.iter().map(|c| c.number).collect()
    }

    #[test]
    fn before_the_first_line_the_order_is_the_grid() {
        let race = race(
            3,
            vec![car(4, 2, 90_000, 3, &[]), car(1, 1, 90_000, 3, &[])],
        );
        assert_eq!(numbers(&at(&race, 1_000)), [1, 4]);
    }

    #[test]
    fn a_stop_drops_a_car_behind_who_crossed_the_line_first() {
        let race = race(
            6,
            vec![
                car(1, 1, 90_000, 6, &[(3, Tyre::Hard)]),
                car(4, 2, 91_000, 6, &[]),
            ],
        );
        assert_eq!(numbers(&at(&race, 275_000)), [1, 4], "lap 3 done, 1 leads");
        let after = at(&race, 380_000);
        assert_eq!(numbers(&after), [4, 1]);
        // Car 4: 400 + 4 x 91 000; car 1: 200 + 4 x 90 000 + 18 000 in the pits.
        assert_eq!(after.car(1).unwrap().gap_ms, Some(13_800));
    }

    #[test]
    fn a_lapped_cars_gap_is_measured_on_a_lap_both_have_done() {
        let race = race(
            6,
            vec![car(1, 1, 80_000, 6, &[]), car(5, 2, 100_000, 4, &[])],
        );
        let state = at(&race, 402_000);
        let lapped = state.car(5).unwrap();
        assert_eq!((state.lap, lapped.laps_done), (6, 4));
        assert_eq!(lapped.gap_ms, Some(400_400 - 320_200));
    }

    #[test]
    fn tyres_are_the_new_ones_once_the_car_is_out_of_the_pits() {
        let race = race(6, vec![car(1, 1, 90_000, 6, &[(3, Tyre::Hard)])]);
        let line = 270_200;
        let before = at(&race, line - 5_001);
        assert!(!before.cars[0].in_pit && before.cars[0].stops.is_empty());
        let inside = at(&race, line + 1);
        assert!(inside.cars[0].in_pit);
        assert_eq!(
            (inside.cars[0].tyre, &inside.cars[0].stops[..]),
            (Tyre::Medium, &[3][..])
        );
        let out = at(&race, line + 15_000);
        assert!(!out.cars[0].in_pit);
        assert_eq!((out.cars[0].tyre, out.cars[0].tyre_age), (Tyre::Hard, 0));
        assert_eq!(out.cars[0].used, BTreeSet::from([Tyre::Medium, Tyre::Hard]));
        assert_eq!(
            out.cars[0].new_sets,
            BTreeMap::from([(Tyre::Medium, 1), (Tyre::Hard, 0), (Tyre::Soft, 0)])
        );
    }

    #[test]
    fn the_age_is_the_laps_the_tyres_have_done() {
        let race = race(6, vec![car(1, 1, 90_000, 6, &[])]);
        assert_eq!(at(&race, 90_300).cars[0].tyre_age, 1);
        assert_eq!(at(&race, 180_300).cars[0].tyre_age, 2);
    }

    #[test]
    fn a_car_gone_too_long_has_stopped_and_drops_to_the_back() {
        let race = race(
            9,
            vec![car(1, 1, 90_000, 3, &[]), car(4, 2, 91_000, 9, &[])],
        );
        assert!(!at(&race, 270_200 + 160_000).car(1).unwrap().stopped);
        let state = at(&race, 270_200 + 163_000);
        assert!(state.car(1).unwrap().stopped);
        assert_eq!(numbers(&state), [4, 1]);
    }

    #[test]
    fn a_car_waiting_out_a_red_flag_has_not_stopped() {
        let mut race = race(9, vec![car(1, 1, 90_000, 3, &[])]);
        race.track.push(TrackChange {
            t_ms: 280_000,
            status: Status::Red,
        });
        let state = at(&race, 900_000);
        assert!(!state.cars[0].stopped);
        assert_eq!(
            (state.status, state.status_since_ms),
            (Status::Red, 280_000)
        );
    }

    #[test]
    fn a_red_flags_wait_does_not_count_against_a_car_once_it_is_over() {
        let mut race = race(9, vec![car(1, 1, 90_000, 3, &[])]);
        for (t_ms, status) in [(280_000, Status::Red), (2_080_000, Status::Green)] {
            race.track.push(TrackChange { t_ms, status });
        }
        // Ten seconds of the lap were run before the flag; the rest is under way again.
        assert!(!at(&race, 2_130_000).cars[0].stopped);
        assert!(at(&race, 2_330_000).cars[0].stopped);
    }

    #[test]
    fn a_lap_out_of_the_pits_behind_the_safety_car_is_given_longer() {
        let mut race = race(9, vec![car(1, 1, 90_000, 3, &[(3, Tyre::Hard)])]);
        race.track.push(TrackChange {
            t_ms: 260_000,
            status: Status::Sc,
        });
        assert!(!at(&race, 270_200 + 200_000).cars[0].stopped);
        assert!(at(&race, 270_200 + 250_000).cars[0].stopped);
    }

    #[test]
    fn notice_is_from_the_signal_to_the_pit_entry() {
        let mut race = race(6, vec![car(1, 1, 90_000, 6, &[])]);
        race.track.push(TrackChange {
            t_ms: 260_000,
            status: Status::Vsc,
        });
        assert_eq!(notice_ms(&race, 1, 2), None, "green");
        let line = race.cars[0].laps[2].end_ms;
        assert_eq!(notice_ms(&race, 1, 3), Some(line - 5_200 - 260_000));
        assert_eq!(notice_ms(&race, 1, 9), None, "it never ran lap 9");
    }

    #[test]
    fn a_signal_never_moves_the_call_to_before_itself() {
        let mut race = race(6, vec![car(1, 1, 90_000, 6, &[])]);
        let usual = deadline(&race, 1, 3).unwrap();
        for ago in [-1, 0, 600, 1_200, 5_000] {
            race.track.truncate(1);
            race.track.push(TrackChange {
                t_ms: usual - ago,
                status: Status::Vsc,
            });
            let t = deadline(&race, 1, 3).unwrap();
            assert!(t == usual || at(&race, t).status == Status::Vsc, "{ago}");
        }
    }

    #[test]
    fn the_pit_lane_is_closed_until_race_control_opens_it() {
        let mut race = race(6, vec![car(1, 1, 90_000, 6, &[])]);
        race.pit_closed = vec![Closure {
            from_ms: 100_000,
            to_ms: Some(165_000),
        }];
        let closed = |t| at(&race, t).pit_closed;
        assert_eq!(
            [99_999, 100_000, 164_999, 165_000].map(closed),
            [false, true, true, false]
        );
    }

    #[test]
    fn the_deadline_is_a_call_before_the_pit_entry() {
        let race = race(6, vec![car(1, 1, 90_000, 6, &[(3, Tyre::Hard)])]);
        assert_eq!(
            deadline(&race, 1, 3),
            Some(270_200 - 5_000 - CALL_MS),
            "it pitted"
        );
        assert_eq!(
            deadline(&race, 1, 4),
            Some(378_200 - 4_000 - CALL_MS),
            "it did not"
        );
        assert_eq!(deadline(&race, 1, 7), None);
        assert_eq!(deadline(&race, 9, 1), None);
    }

    /// The same race with everything after `t_ms` changed: what a state may not notice.
    fn another_future(race: &Race, t_ms: i64) -> Race {
        let mut other = race.clone();
        for car in &mut other.cars {
            let running = car.laps.iter().filter(|l| l.end_ms <= t_ms).count();
            // The lap under way keeps its tyres, which are on the car; how it ends is the future.
            car.laps.truncate(running + 1);
            if let Some(lap) = car.laps.get_mut(running) {
                lap.end_ms += 777_000;
                lap.time_ms = None;
                if lap.entry_ms.is_none_or(|e| e > t_ms) {
                    (lap.pit_in, lap.entry_ms, lap.exit_ms) = (true, Some(t_ms + 1), None);
                }
            }
            for lap in &mut car.laps[..running] {
                if lap.exit_ms.is_some_and(|e| e > t_ms) {
                    lap.exit_ms = Some(t_ms + 99_000);
                }
            }
        }
        other.track.retain(|c| c.t_ms <= t_ms);
        other.track.push(TrackChange {
            t_ms: t_ms + 1,
            status: Status::Red,
        });
        other.pit_closed.retain(|c| c.from_ms <= t_ms);
        for closed in &mut other.pit_closed {
            closed.to_ms = closed.to_ms.filter(|&to| to <= t_ms);
        }
        other.weather.retain(|w| w.t_ms <= t_ms);
        other.laps = race.laps;
        other.result.clear();
        other
    }

    prop_compose! {
        fn any_race()(
            field in prop::collection::vec(
                (85_000_i64..99_000, 1_u32..30, prop::collection::btree_set(2_u32..28, 0..3)),
                2..8,
            ),
            closed in (0_i64..3_000_000, prop::option::of(1_i64..600_000)),
        ) -> Race {
            let tyres = [Tyre::Hard, Tyre::Soft, Tyre::Medium];
            let cars = field.iter().zip(1_u32..).map(|((lap_ms, laps, stops), n)| {
                let stops: Vec<_> = stops.iter().copied().zip(tyres).collect();
                car(n, n, *lap_ms, *laps, &stops)
            });
            let mut race = race(30, cars.collect());
            let (from_ms, lasted) = closed;
            let to_ms = lasted.map(|ms| from_ms + ms);
            race.pit_closed = vec![Closure { from_ms, to_ms }];
            race
        }
    }

    proptest! {
        #[test]
        fn positions_are_always_a_reordering_of_the_field(race in any_race(), t in 0_i64..3_000_000) {
            let state = at(&race, t);
            let mut seen = numbers(&state);
            seen.sort_unstable();
            prop_assert_eq!(seen, race.cars.iter().map(|c| c.number).collect::<Vec<_>>());
            let positions: Vec<usize> = state.cars.iter().map(|c| c.position).collect();
            prop_assert_eq!(positions, (1..=race.cars.len()).collect::<Vec<_>>());
        }

        #[test]
        fn a_state_never_reads_what_happened_later(race in any_race(), t in 0_i64..3_000_000) {
            prop_assert_eq!(at(&race, t), at(&another_future(&race, t), t));
        }
    }
}
