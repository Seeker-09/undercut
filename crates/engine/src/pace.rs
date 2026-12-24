//! What the race so far says about pace, on top of what was believed before it.
//!
//! The model of a lap is `car + trend x laps to go + compound + wear x tyre age + stint + noise`.
//! Every unknown starts from the parameter file's belief and moves as clean laps come in (Bayesian
//! linear regression, solved exactly). Drawing from what is left unknown, rather than using the
//! best guess, is what puts an honest range on every answer.

use crate::chance::Chance;
use crate::params::{Belief, Params};
use crate::race::{Race, Tyre};
use crate::seen::{Seen, median};

/// Every belief is held on a lap of this length.
const REFERENCE_LAP_S: f64 = 90.0;
/// And for a race of this many laps.
const REFERENCE_LAPS: f64 = 57.0;
/// How far a race's typical lap may sit from [`REFERENCE_LAP_S`] once scaled: anywhere it likes.
const LEVEL_SD: f64 = 3.0;
/// Fewer clean laps than this and nothing about pace has been shown yet.
pub const MIN_CLEAN_LAPS: usize = 40;

/// Turns beliefs into this race's own seconds and laps.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Scale {
    /// Seconds here for one second on a 90 s lap.
    pub time: f64,
    /// Laps of a 57-lap race for one lap here.
    pub laps: f64,
    /// The race's length in laps.
    pub race_laps: f64,
}

/// What the lap times are made of: one draw, or the best guess.
#[derive(Debug, Clone, PartialEq)]
pub struct Truth {
    scale: Scale,
    /// Each car's lap on a fresh medium at mid-race, on a 90 s lap.
    cars: Vec<f64>,
    /// How far the stint each car is on sits off its usual.
    pub stint: Vec<f64>,
    trend: f64,
    compound: [f64; 3],
    wear: [f64; 3],
    life: [f64; 3],
    cliff: f64,
}

/// A slick's place in the tables: soft, medium, hard.
#[must_use]
pub fn index(tyre: Tyre) -> usize {
    match tyre {
        Tyre::Soft => 0,
        Tyre::Hard => 2,
        _ => 1,
    }
}

impl Truth {
    /// What tyres of this compound and age cost on one lap against a fresh medium, in this race's
    /// seconds.
    #[must_use]
    pub fn tyre(&self, compound: usize, age: u32) -> f64 {
        let age = f64::from(age) * self.scale.laps;
        let past = (age - self.life[compound]).max(0.0);
        // Each lap past its life costs `cliff` more than the last: the sum grows as a square.
        let cliff = self.cliff * past * (past + 1.0) / 2.0;
        self.scale.time * (self.compound[compound] + self.wear[compound] * age + cliff)
    }

    /// Whether tyres of this age have run longer than all but a few sets in earlier races: past it,
    /// what they cost is a guess, not a measurement.
    #[must_use]
    pub fn outlives(&self, compound: usize, age: u32) -> bool {
        f64::from(age) * self.scale.laps > self.life[compound]
    }

    /// A car's lap in clear air before tyres, stint and luck, in this race's seconds.
    #[must_use]
    pub fn car(&self, car: usize, lap: u32) -> f64 {
        let to_go = (self.scale.race_laps / 2.0 - f64::from(lap)) * self.scale.laps;
        self.scale.time * (self.cars[car] + self.trend * to_go)
    }

    /// How this race's seconds and laps compare with the reference's.
    #[must_use]
    pub fn scale(&self) -> Scale {
        self.scale
    }
}

/// Everything believed about pace at one moment.
#[derive(Debug, Clone, PartialEq)]
pub struct Pace {
    scale: Scale,
    cars: usize,
    /// Which unknown holds the stint each car is on, where a clean lap has shown it.
    stints: Vec<Option<usize>>,
    mean: Vec<f64>,
    /// The Cholesky factor of the precision matrix, row by row.
    factor: Vec<Vec<f64>>,
    stint_s: f64,
    life: [f64; 3],
    cliff: f64,
}

const EFFECTS: usize = 6;

/// Learns pace from the clean laps seen; `None` when there are too few to say anything.
#[must_use]
pub fn learn(race: &Race, seen: &Seen, params: &Params) -> Option<Pace> {
    if seen.clean.len() < MIN_CLEAN_LAPS {
        return None;
    }
    let mut times: Vec<f64> = seen.clean.iter().map(|l| l.time_s).collect();
    let race_laps = f64::from(race.laps);
    let scale = Scale {
        time: median(&mut times)? / REFERENCE_LAP_S,
        laps: REFERENCE_LAPS / race_laps,
        race_laps,
    };
    let cars = race.cars.len();
    // The unknowns: the race's level, each car's distance from it, the six effects, the stints.
    let first = 1 + cars;
    let mut stints: Vec<(usize, Tyre, i64)> = Vec::new();
    let mut rows = Vec::with_capacity(seen.clean.len());
    for lap in &seen.clean {
        let key = (lap.car, lap.tyre, i64::from(lap.lap) - i64::from(lap.age));
        let stint = stints.iter().position(|s| *s == key).unwrap_or_else(|| {
            stints.push(key);
            stints.len() - 1
        });
        let k = index(lap.tyre);
        let mut row = vec![
            (0, 1.0),
            (1 + lap.car, 1.0),
            (first, (race_laps / 2.0 - f64::from(lap.lap)) * scale.laps),
            (first + 3 + k, f64::from(lap.age) * scale.laps),
            (first + EFFECTS + stint, 1.0),
        ];
        if k != 1 {
            row.push((first + 1 + k / 2, 1.0));
        }
        rows.push((row, lap.time_s / scale.time));
    }
    let believed = params.pace.effects();
    let mut prior = vec![(REFERENCE_LAP_S, LEVEL_SD)];
    let slots = |grid: u32| f64::from(if grid == 0 { 22 } else { grid });
    let middle = race.cars.iter().map(|c| slots(c.grid)).sum::<f64>() / f64::from(count(cars));
    let field = params.field;
    prior.extend(race.cars.iter().map(|c| {
        let off = field.grid_s * (slots(c.grid) - middle);
        (off, field.car_sd.max(0.05))
    }));
    prior.extend(believed.map(|b| (b.mean, b.sd.max(1e-4))));
    prior.extend(stints.iter().map(|_| (0.0, params.pace.stint_s.max(0.01))));

    let n = prior.len();
    let mut precision = vec![vec![0.0; n]; n];
    let mut target = vec![0.0; n];
    for (i, (mean, sd)) in prior.iter().enumerate() {
        precision[i][i] = 1.0 / (sd * sd);
        target[i] = mean / (sd * sd);
    }
    // A track hard on one compound is hard on the others: the three wears lean on each other.
    let alike = params.pace.wear_alike.clamp(0.0, 0.95);
    let own = 1.0 / (1.0 - alike);
    let shared = own * alike / (1.0 + 2.0 * alike);
    let wears = first + 3..first + EFFECTS;
    for i in wears.clone() {
        target[i] = 0.0;
        for j in wears.clone() {
            let same = if i == j { own } else { 0.0 };
            let (mean, sd) = prior[j];
            precision[i][j] = (same - shared) / (prior[i].1 * sd);
            target[i] += precision[i][j] * mean;
        }
    }
    let weight = params.pace.learning / (params.pace.noise_s * params.pace.noise_s);
    for (row, y) in &rows {
        for &(i, xi) in row {
            target[i] += weight * xi * y;
            for &(j, xj) in row {
                precision[i][j] += weight * xi * xj;
            }
        }
    }
    let factor = cholesky(precision);
    let mean = solve_upper(&factor, solve_lower(&factor, target));
    let on = race.cars.iter().enumerate().map(|(i, car)| {
        let now = seen.state.car(car.number)?;
        let lap = i64::from(now.laps_done) + 1;
        let key = (i, now.tyre, lap - i64::from(now.tyre_age));
        stints
            .iter()
            .position(|s| *s == key)
            .map(|s| first + EFFECTS + s)
    });
    Some(Pace {
        scale,
        cars,
        stints: on.collect(),
        mean,
        factor,
        stint_s: params.pace.stint_s,
        life: Tyre::SLICKS
            .map(|t| REFERENCE_LAPS * params.tyres.life.get(&t).copied().unwrap_or(1.0)),
        cliff: params.tyres.cliff_s,
    })
}

impl Pace {
    /// The best guess at every unknown.
    #[must_use]
    pub fn best(&self) -> Truth {
        self.truth(&self.mean, |_| 0.0)
    }

    /// One draw of every unknown, as likely as the laps so far make it.
    #[must_use]
    pub fn draw(&self, chance: &mut Chance) -> Truth {
        let z: Vec<f64> = self.mean.iter().map(|_| chance.normal()).collect();
        let off = solve_upper(&self.factor, z);
        let drawn: Vec<f64> = self.mean.iter().zip(off).map(|(m, o)| m + o).collect();
        self.truth(&drawn, |_| self.stint_s * chance.normal())
    }

    /// What a set of `old` tyres run for `age` laps of a 57-lap race costs against a fresh `new`
    /// one, on a 90 s lap, and how unsure that is: what a stop turns on. Read off the regression,
    /// before the cliff.
    #[must_use]
    pub fn old_for_new(&self, old: Tyre, age: f64, new: Tyre) -> Belief {
        let first = 1 + self.cars;
        let mut asked = vec![0.0; self.mean.len()];
        asked[first + 3 + index(old)] += age;
        for (tyre, sign) in [(old, 1.0), (new, -1.0)] {
            let k = index(tyre);
            if k != 1 {
                asked[first + 1 + k / 2] += sign;
            }
        }
        let mean = asked.iter().zip(&self.mean).map(|(a, m)| a * m).sum();
        let half = solve_lower(&self.factor, asked);
        let sd = half.iter().map(|x| x * x).sum::<f64>().sqrt();
        Belief { mean, sd }
    }

    /// What it has learnt of each effect: trend, soft, hard, and the wear of soft, medium, hard.
    #[must_use]
    pub fn effects(&self) -> [f64; 6] {
        core::array::from_fn(|i| self.mean[1 + self.cars + i])
    }

    fn truth(&self, x: &[f64], mut unseen: impl FnMut(usize) -> f64) -> Truth {
        let effect = &x[1 + self.cars..];
        Truth {
            scale: self.scale,
            cars: (0..self.cars).map(|i| x[0] + x[1 + i]).collect(),
            stint: (0..self.cars)
                .map(|i| self.stints[i].map_or_else(|| unseen(i), |s| x[s]) * self.scale.time)
                .collect(),
            trend: effect[0],
            compound: [effect[1], 0.0, effect[2]],
            // Tyres only wear; a draw that says otherwise is the doubt about the trend speaking.
            wear: [effect[3], effect[4], effect[5]].map(|wear| wear.max(0.0)),
            life: self.life,
            cliff: self.cliff,
        }
    }
}

fn count(n: usize) -> u32 {
    u32::try_from(n).unwrap_or(u32::MAX)
}

/// The lower factor `L` of a symmetric positive matrix `L Lt`.
fn cholesky(mut a: Vec<Vec<f64>>) -> Vec<Vec<f64>> {
    for i in 0..a.len() {
        let (above, rest) = a.split_at_mut(i);
        let row = &mut rest[0];
        for (j, other) in above.iter().enumerate() {
            let sum: f64 = (0..j).map(|k| row[k] * other[k]).sum();
            row[j] = (row[j] - sum) / other[j];
        }
        let sum: f64 = row[..i].iter().map(|x| x * x).sum();
        row[i] = (row[i] - sum).sqrt();
        row.truncate(i + 1);
    }
    a
}

/// Solves `L x = b`.
fn solve_lower(l: &[Vec<f64>], mut b: Vec<f64>) -> Vec<f64> {
    for (i, row) in l.iter().enumerate() {
        let sum: f64 = (0..i).map(|k| row[k] * b[k]).sum();
        b[i] = (b[i] - sum) / row[i];
    }
    b
}

/// Solves `Lt x = b`.
fn solve_upper(l: &[Vec<f64>], mut b: Vec<f64>) -> Vec<f64> {
    for i in (0..l.len()).rev() {
        b[i] /= l[i][i];
        let done = b[i];
        for (k, x) in b[..i].iter_mut().enumerate() {
            *x -= l[i][k] * done;
        }
    }
    b
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{sample, seen, state};

    #[test]
    fn the_factor_solves_what_it_factored() {
        let a = vec![
            vec![4.0, 2.0, 0.6],
            vec![2.0, 5.0, 1.0],
            vec![0.6, 1.0, 3.0],
        ];
        let l = cholesky(a.clone());
        let x = solve_upper(&l, solve_lower(&l, vec![1.0, 2.0, 3.0]));
        for (row, want) in a.iter().zip([1.0, 2.0, 3.0]) {
            let got: f64 = row.iter().zip(&x).map(|(a, x)| a * x).sum();
            assert!((got - want).abs() < 1e-12, "{got} {want}");
        }
    }

    fn at_lap(race: &Race, lap: u32) -> Option<Pace> {
        let t = state::deadline(race, 1, lap).unwrap();
        learn(race, &seen::at(race, t), &sample::params())
    }

    #[test]
    fn what_a_race_was_built_from_comes_back() {
        let race = sample::race(1);
        let pace = at_lap(&race, 50).unwrap();
        // The scale is the median lap, not 90 s exactly, so a hair of difference is allowed.
        let [trend, _, hard, _, medium_wear, hard_wear] = pace.effects();
        assert!((trend - sample::TREND).abs() < 0.015, "trend {trend}");
        assert!(
            (medium_wear - sample::WEAR[1]).abs() < 0.015,
            "{medium_wear}"
        );
        assert!((hard_wear - sample::WEAR[2]).abs() < 0.015, "{hard_wear}");
        assert!((hard - sample::COMPOUND[2]).abs() < 0.3, "hard {hard}");
        let best = pace.best();
        let gap = best.car(19, 30) - best.car(0, 30);
        assert!((gap - 19.0 * sample::STEP).abs() < 0.25, "{gap}");
    }

    #[test]
    fn beliefs_tighten_as_laps_come_in() {
        let race = sample::race(2);
        let spread = |lap| {
            let pace = at_lap(&race, lap).unwrap();
            let mut chance = Chance::new(1, 1);
            let draws: Vec<f64> = (0..400)
                .map(|_| pace.draw(&mut chance).tyre(1, 20))
                .collect();
            let mean = draws.iter().sum::<f64>() / 400.0;
            draws.iter().map(|d| (d - mean) * (d - mean)).sum::<f64>()
        };
        assert!(spread(40) < 0.5 * spread(8));
    }

    #[test]
    fn one_compounds_wear_tells_of_the_others_as_far_as_they_go_together() {
        let race = sample::race(1);
        let t = state::deadline(&race, 1, 17).unwrap(); // everyone still on their first mediums
        let hard_wear = |alike, medium| {
            let mut params = sample::params();
            params.pace.wear_alike = alike;
            params.pace.trend.sd = 1e-3; // so that the laps can only speak of wear
            params.pace.wear_medium.mean = medium;
            learn(&race, &seen::at(&race, t), &params)
                .unwrap()
                .effects()[5]
        };
        let believed = sample::params().pace.wear_hard.mean;
        // Mediums believed to wear at 0.02 wear at 0.08: worse than thought, so hards may too.
        assert!((hard_wear(0.0, 0.02) - believed).abs() < 1e-9);
        assert!(hard_wear(0.8, 0.02) > believed + 0.01);
        assert!(hard_wear(0.8, 0.14) < believed - 0.01);
    }

    #[test]
    fn with_no_learning_the_race_changes_no_belief() {
        let race = sample::race(1);
        let t = state::deadline(&race, 1, 50).unwrap();
        let mut params = sample::params();
        params.pace.learning = 0.0;
        let pace = learn(&race, &seen::at(&race, t), &params).unwrap();
        for (now, before) in pace.effects().iter().zip(params.pace.effects()) {
            assert!((now - before.mean).abs() < 1e-9, "{now} {}", before.mean);
        }
    }

    #[test]
    fn no_draw_has_tyres_that_heal() {
        let race = sample::race(1);
        let mut params = sample::params();
        params.pace.wear_hard.sd = 0.5;
        let t = state::deadline(&race, 1, 12).unwrap();
        let pace = learn(&race, &seen::at(&race, t), &params).unwrap();
        let mut chance = Chance::new(1, 1);
        for _ in 0..200 {
            let truth = pace.draw(&mut chance);
            assert!(truth.tyre(2, 20) >= truth.tyre(2, 0));
        }
    }

    #[test]
    fn what_old_tyres_cost_is_said_with_the_doubt_its_draws_have() {
        let pace = at_lap(&sample::race(1), 30).unwrap();
        let said = pace.old_for_new(Tyre::Hard, 15.0, Tyre::Medium);
        let mut chance = Chance::new(1, 1);
        let draws: Vec<f64> = (0..4000)
            .map(|_| {
                let t = pace.draw(&mut chance);
                t.compound[2] + t.wear[2] * 15.0
            })
            .collect();
        let mean = draws.iter().sum::<f64>() / 4000.0;
        let var = draws.iter().map(|d| (d - mean) * (d - mean)).sum::<f64>() / 4000.0;
        assert!((said.mean - mean).abs() < 0.05 * said.sd, "{said:?} {mean}");
        assert!((said.sd / var.sqrt() - 1.0).abs() < 0.05, "{said:?} {var}");
    }

    #[test]
    fn nothing_is_said_from_a_handful_of_laps() {
        assert_eq!(at_lap(&sample::race(1), 4), None);
    }
}
