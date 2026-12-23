//! One pit wall decision: the options, each played on the same thousands of futures, and what each
//! is worth in finishing places and points, with a range that says how sure that is.
//!
//! Futures come in blocks. A block draws the unknowns once (how quick each car is, how fast the
//! tyres wear, what a stop costs here) and plays many futures on that draw. How far blocks
//! disagree is what is still unknown about the race; how far futures inside a block disagree is
//! luck, which no team can know, and which averages away.

use crate::chance::Chance;
use crate::pace::{self, Pace};
use crate::params::Params;
use crate::plan::Plan;
use crate::race::{Race, Status, Tyre};
use crate::seen::{self, Seen};
use crate::sim::{Call, Facts, Field, Luck, Rules, Weighed, Workspace, play};
use crate::state;

/// The blocks a call is judged on.
pub const BLOCKS: u64 = 64;
/// The share of an option's futures on tyres older than teams have run them from which its worth is
/// a guess.
pub const GUESS: f64 = 0.10;
/// The futures in each: [`BLOCKS`] times this is what a live call plays for every option.
pub const FUTURES: u32 = 160;
/// How many standard deviations hold nine in ten.
const NINE_IN_TEN: f64 = 1.645;

/// Everything a call rests on.
#[derive(Debug, Clone)]
pub struct Decision<'a> {
    params: &'a Params,
    field: Field,
    pace: Pace,
    plan: Plan,
    car: usize,
    /// The lap the car is on.
    pub lap: u32,
    seed: u64,
}

/// What one block of futures gave for each option.
#[derive(Debug, Clone, PartialEq)]
pub struct Block {
    /// By option: how often the car finished in each place, from first.
    pub places: Vec<Vec<u32>>,
    /// By option: the mean points gained on the first option, and the variance of that mean.
    pub gained: Vec<(f64, f64)>,
    /// By option: how often the car ran a set for longer than teams have been seen to.
    pub unseen: Vec<u32>,
}

/// What an option is worth.
#[derive(Debug, Clone, PartialEq)]
pub struct Verdict {
    /// The option.
    pub call: Call,
    /// The mean finishing place.
    pub place: f64,
    /// The places nine futures in ten end between.
    pub places: (u32, u32),
    /// The mean points.
    pub points: f64,
    /// Points gained on the first option: the mean, and how unsure it is.
    pub gained: Estimate,
    /// The share of futures that ran a set for longer than teams have been seen to: how much of
    /// this answer rests on a guess about old tyres.
    pub unseen: f64,
}

/// A mean and the range it is thought to lie in, nine times in ten.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Estimate {
    /// The mean.
    pub mean: f64,
    /// Its standard deviation: what is unknown about the race, and what is left of the luck.
    pub sd: f64,
}

impl Estimate {
    /// The range that holds it nine times in ten.
    #[must_use]
    pub fn range(&self) -> (f64, f64) {
        let half = NINE_IN_TEN * self.sd;
        (self.mean - half, self.mean + half)
    }
}

/// The whole field's race from here, if every team does what teams usually do.
#[derive(Debug, Clone, PartialEq)]
pub struct Forecast {
    /// `places[car][place - 1]`: how many futures put the car there.
    pub places: Vec<Vec<u32>>,
    /// `next_stop[car][lap]`: how many futures have the car's next stop at the end of that lap; at
    /// 0, no further stop.
    pub next_stop: Vec<Vec<u32>>,
}

/// What both kinds of question need: the race as it stands and what is believed about it.
fn prepare<'a>(
    race: &Race,
    params: &'a Params,
    now: &Seen,
    seed: u64,
) -> Result<Decision<'a>, String> {
    params.check(race)?;
    if now.state.status == Status::Red {
        return Err("the race is stopped: every car may change tyres for free".into());
    }
    let wet = |t| matches!(t, Tyre::Intermediate | Tyre::Wet);
    let raining = now.state.weather.is_some_and(|w| w.rain);
    let running = || now.state.cars.iter().filter(|c| !c.stopped);
    // Once anyone has raced on wet tyres the track is drying or worse, and may be for an hour.
    let run_so_far = race.cars.iter().flat_map(|c| &c.laps);
    let mut run_so_far = run_so_far.filter(|l| l.end_ms <= now.state.t_ms);
    if raining || run_so_far.any(|l| wet(l.tyre)) || running().any(|c| wet(c.tyre)) {
        return Err("the track is or has been wet: this model only knows dry tyres".into());
    }
    let pace = pace::learn(race, now, params)
        .ok_or("too few clean laps have been run to know anyone's pace")?;
    let field = Field::new(race, now, params).ok_or("the first lap is not over")?;
    let left = race.laps - running().map(|c| c.laps_done).min().unwrap_or(0);
    let plan = Plan::new(&pace.best(), params, left);
    Ok(Decision {
        params,
        field,
        pace,
        plan,
        car: 0,
        lap: 0,
        seed,
    })
}

impl<'a> Decision<'a> {
    /// The call car `number` could make at the end of `lap`, at the last moment it could be made.
    ///
    /// # Errors
    ///
    /// Says why the engine cannot tell: a wet track, a red flag, too little seen, or a car that
    /// has no such call to make.
    pub fn new(
        race: &Race,
        params: &'a Params,
        number: u32,
        lap: u32,
        seed: u64,
    ) -> Result<Self, String> {
        let t = state::deadline(race, number, lap)
            .ok_or_else(|| format!("car {number} did not finish lap {lap}"))?;
        let now = seen::at(race, t);
        if now.state.pit_closed {
            return Err("the pit lane's entry was closed, so there was no stop to make".into());
        }
        let mut decision = prepare(race, params, &now, seed)?;
        let car = race.cars.iter().position(|c| c.number == number);
        decision.car = car.ok_or("no such car")?;
        decision.lap = decision.field.lap_of(decision.car);
        if !decision.field.can_be_called(decision.car) {
            return Err(format!("car {number} is in the pits or out of the race"));
        }
        if decision.lap >= race.laps {
            return Err("it is the last lap".into());
        }
        Ok(decision)
    }

    /// Staying out, then a stop now for each compound.
    #[must_use]
    pub fn options(&self) -> Vec<Call> {
        vec![Call::Stay, Call::Pit(0), Call::Pit(1), Call::Pit(2)]
    }

    /// Plays block number `block` of the futures for every option. Blocks stand alone, so they
    /// can be played in any order, on any number of threads, and put together by number.
    #[must_use]
    pub fn block(&self, block: u64, futures: u32, calls: &[Call]) -> Block {
        let n = self.field.len();
        let mut places = vec![vec![0; n]; calls.len()];
        let mut sums = vec![(0.0, 0.0); calls.len()];
        let mut unseen = vec![0; calls.len()];
        self.futures(block, futures, |rules, facts, work| {
            let mut first = 0.0;
            for (i, &call) in calls.iter().enumerate() {
                play(rules, facts, self.car, call, work);
                let place = work.ending.position[self.car];
                places[i][place as usize - 1] += 1;
                unseen[i] += u32::from(work.ending.unseen);
                let points = self.points(place);
                if i == 0 {
                    first = points;
                }
                let gained = points - first;
                sums[i].0 += gained;
                sums[i].1 += gained * gained;
            }
        });
        let count = f64::from(futures);
        let gained = sums.into_iter().map(|(sum, squares)| {
            let mean = sum / count;
            (mean, (squares / count - mean * mean).max(0.0) / count)
        });
        Block {
            places,
            gained: gained.collect(),
            unseen,
        }
    }

    /// Puts blocks together, in the order given, into what each option is worth.
    #[must_use]
    pub fn verdicts(&self, calls: &[Call], blocks: &[Block]) -> Vec<Verdict> {
        let verdict = |(i, &call): (usize, &Call)| {
            let mut places = vec![0_u32; self.field.len()];
            for block in blocks {
                for (sum, n) in places.iter_mut().zip(&block.places[i]) {
                    *sum += n;
                }
            }
            let total = f64::from(places.iter().sum::<u32>());
            let mean = |worth: &dyn Fn(u32) -> f64| {
                let sum: f64 = (1..)
                    .zip(&places)
                    .map(|(place, &n)| worth(place) * f64::from(n))
                    .sum();
                sum / total
            };
            let place_at = |share: f64| {
                let mut seen = 0.0;
                (1..)
                    .zip(&places)
                    .find(|&(_, &n)| {
                        seen += f64::from(n);
                        seen >= share * total
                    })
                    .map_or(1, |(place, _)| place)
            };
            Verdict {
                call,
                place: mean(&f64::from),
                places: (place_at(0.05), place_at(0.95)),
                points: mean(&|place| self.points(place)),
                gained: estimate(blocks.iter().map(|b| b.gained[i])),
                unseen: f64::from(blocks.iter().map(|b| b.unseen[i]).sum::<u32>()) / total,
            }
        };
        calls.iter().enumerate().map(verdict).collect()
    }

    fn points(&self, place: u32) -> f64 {
        let points = &self.params.rules.points;
        points.get(place as usize - 1).copied().unwrap_or(0.0)
    }

    fn futures(
        &self,
        block: u64,
        futures: u32,
        mut each: impl FnMut(Rules, Facts, &mut Workspace),
    ) {
        let rules = Rules {
            field: &self.field,
            plan: &self.plan,
            params: self.params,
        };
        // Stream 0 of each block draws the unknowns; the futures take the ones after it.
        let stream = block << 32;
        let mut chance = Chance::new(self.seed, stream);
        let truth = self.pace.draw(&mut chance);
        let loss = self.params.stop.loss_s;
        let stop_s = loss.mean + loss.sd * chance.normal();
        let (mut luck, mut work) = (Luck::default(), Workspace::default());
        for future in 1..=u64::from(futures) {
            let mut chance = Chance::new(self.seed, stream + future);
            luck.draw(&self.field, &truth, self.params, &mut chance);
            let facts = Facts {
                truth: &truth,
                stop_s,
                luck: &luck,
            };
            each(rules, facts, &mut work);
        }
    }
}

/// Plays one block of the whole field's race from `t_ms`, every team doing what teams usually do.
///
/// # Errors
///
/// Says why the engine cannot tell.
pub fn forecaster<'a>(
    race: &Race,
    params: &'a Params,
    t_ms: i64,
    seed: u64,
) -> Result<Decision<'a>, String> {
    prepare(race, params, &seen::at(race, t_ms), seed)
}

impl Decision<'_> {
    /// Plays block number `block` of the whole field's race, every team doing as teams usually do.
    #[must_use]
    pub fn forecast(&self, block: u64, futures: u32, race_laps: u32) -> Forecast {
        let n = self.field.len();
        let mut out = Forecast {
            places: vec![vec![0; n]; n],
            next_stop: vec![vec![0; race_laps as usize + 1]; n],
        };
        self.futures(block, futures, |rules, facts, work| {
            play(rules, facts, 0, Call::Usual, work);
            for car in 0..n {
                out.places[car][work.ending.position[car] as usize - 1] += 1;
                out.next_stop[car][work.ending.next_stop[car] as usize] += 1;
            }
        });
        out
    }

    /// How long the best guess has a car's lap take in clear air on these tyres. `same_set` says
    /// they are the ones on the car now.
    #[must_use]
    pub fn lap_s(&self, car: usize, lap: u32, tyre: Tyre, age: u32, same_set: bool) -> f64 {
        let truth = self.pace.best();
        let stint = if same_set { truth.stint[car] } else { 0.0 };
        truth.car(car, lap) + truth.tyre(pace::index(tyre), age) + stint
    }

    /// What the call looks like from the pit wall: the numbers [`crate::params::Policy`] weighs.
    #[must_use]
    pub fn weigh(&self) -> Weighed {
        self.field.weigh(self.car, &self.plan)
    }

    /// What the race so far says about pace.
    #[must_use]
    pub fn pace(&self) -> &Pace {
        &self.pace
    }
}

/// Pools block means: the spread between blocks beyond their own luck is what is unknown.
fn estimate(blocks: impl Iterator<Item = (f64, f64)>) -> Estimate {
    let all: Vec<(f64, f64)> = blocks.collect();
    #[allow(clippy::cast_precision_loss)] // tens of blocks
    let count = all.len() as f64;
    let mean = all.iter().map(|b| b.0).sum::<f64>() / count;
    let spread = all.iter().map(|b| (b.0 - mean) * (b.0 - mean)).sum::<f64>();
    let spread = spread / (count - 1.0).max(1.0);
    let luck = all.iter().map(|b| b.1).sum::<f64>() / count;
    Estimate {
        mean,
        sd: ((spread - luck).max(0.0) + spread / count).sqrt(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::race::{Closure, TrackChange};
    use crate::sample;

    fn verdicts(race: &Race, car: u32, lap: u32) -> Vec<Verdict> {
        let params = sample::params();
        let decision = Decision::new(race, &params, car, lap, 5).unwrap();
        let calls = decision.options();
        let blocks: Vec<Block> = (0..16).map(|k| decision.block(k, 40, &calls)).collect();
        decision.verdicts(&calls, &blocks)
    }

    #[test]
    fn stopping_ten_laps_in_costs_points() {
        let race = sample::race(1);
        for v in &verdicts(&race, 3, 10)[1..] {
            assert!(v.gained.mean < 0.0, "{v:?}");
        }
    }

    #[test]
    fn tyres_run_to_the_ground_are_worth_changing() {
        let mut race = sample::race(1);
        // Car 3 never made its stop: lap 45 on the mediums it started on.
        for lap in &mut race.cars[2].laps {
            *lap = crate::race::Lap {
                tyre: Tyre::Medium,
                age: lap.n - 1,
                pit_in: false,
                pit_out: false,
                new_tyres: false,
                entry_ms: None,
                exit_ms: None,
                ..*lap
            };
        }
        let all = verdicts(&race, 3, 45);
        assert!(
            all[1..].iter().any(|v| v.gained.range().0 > -0.5),
            "{all:?}"
        );
        assert!(
            all[2].gained.mean < all[1].gained.mean.max(all[3].gained.mean),
            "a second compound is owed"
        );
    }

    #[test]
    fn it_flags_tyres_run_for_longer_than_anyone_has() {
        let race = sample::race(1);
        // Softs last 34 of 57 laps here: from lap 10 they must be stretched or changed again.
        let all = verdicts(&race, 3, 45);
        assert!(all.iter().all(|v| v.unseen < 1e-9), "{all:?}");
        let mut params = sample::params();
        params.tyres.life.insert(Tyre::Hard, 0.1);
        let decision = Decision::new(&race, &params, 3, 45, 5).unwrap();
        let calls = decision.options();
        let v = &decision.verdicts(&calls, &[decision.block(0, 40, &calls)])[3];
        assert!(v.unseen > 0.9, "{v:?}");
    }

    #[test]
    fn a_decision_never_reads_what_happened_later() {
        let race = sample::race(1);
        let t = state::deadline(&race, 3, 20).unwrap();
        let mut other = race.clone();
        for car in &mut other.cars {
            let running = car.laps.iter().filter(|l| l.end_ms <= t).count();
            car.laps.truncate(running + 1);
            for lap in &mut car.laps[running..] {
                // The asked car's own lap places the question; every other one may change.
                if car.number != 3 {
                    lap.end_ms += 60_000;
                }
                lap.time_ms = None;
            }
        }
        other.track.push(TrackChange {
            t_ms: t + 1,
            status: Status::Red,
        });
        assert_eq!(verdicts(&race, 3, 20), verdicts(&other, 3, 20));
    }

    #[test]
    fn parameters_that_saw_the_race_are_refused() {
        let race = sample::race(1);
        let mut params = sample::params();
        params.fitted_through.clone_from(&race.date);
        let error = Decision::new(&race, &params, 3, 20, 5).unwrap_err();
        assert!(error.contains("hindsight"), "{error}");
        params.race = "2026-98".into();
        let error = Decision::new(&race, &params, 3, 20, 5).unwrap_err();
        assert!(error.contains("2026-98"), "{error}");
    }

    #[test]
    fn it_says_when_it_cannot_tell() {
        let params = sample::params();
        let why = |race: &Race, lap| Decision::new(race, &params, 3, lap, 5).unwrap_err();
        let race = sample::race(1);
        assert!(why(&race, 3).contains("too few"));
        assert!(why(&race, 57).contains("last lap"));
        assert!(why(&race, 58).contains("did not finish"));
        let mut wet = race.clone();
        wet.cars[7].laps[0].tyre = Tyre::Intermediate;
        assert!(why(&wet, 30).contains("wet"));
        let mut shut = race.clone();
        shut.pit_closed = vec![Closure {
            from_ms: 1_000_000,
            to_ms: None,
        }];
        assert!(why(&shut, 30).contains("closed"));
        let mut red = race;
        red.track.push(TrackChange {
            t_ms: 1_000_000,
            status: Status::Red,
        });
        assert!(why(&red, 30).contains("stopped"));
    }

    #[test]
    fn a_forecast_counts_every_future_once() {
        let race = sample::race(1);
        let params = sample::params();
        let decision = forecaster(&race, &params, 2_000_000, 5).unwrap();
        let forecast = decision.forecast(0, 50, race.laps);
        for car in 0..20 {
            assert_eq!(forecast.places[car].iter().sum::<u32>(), 50);
            assert_eq!(forecast.next_stop[car].iter().sum::<u32>(), 50);
        }
    }

    #[test]
    fn what_blocks_disagree_on_is_doubt_and_luck_is_not() {
        // Four blocks that agree but for their own luck: only the error of the mean is left.
        let lucky = estimate([(1.0, 0.5), (2.0, 0.5), (1.0, 0.5), (2.0, 0.5)].into_iter());
        assert!((lucky.mean - 1.5).abs() < 1e-12);
        assert!((lucky.sd - (1.0 / 3.0 / 4.0_f64).sqrt()).abs() < 1e-12);
        let sure = estimate([(1.0, 0.0), (2.0, 0.0), (1.0, 0.0), (2.0, 0.0)].into_iter());
        assert!((sure.sd - (1.0_f64 / 3.0 + 1.0 / 12.0).sqrt()).abs() < 1e-12);
    }
}
