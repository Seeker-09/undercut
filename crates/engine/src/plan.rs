//! When a stop pays in clear air: the best that can be done from here with these tyres, worked
//! back from the flag (dynamic programming). It is how every simulated team weighs a stop; the
//! traffic, the rivals and the luck are the simulation's.

use crate::pace::Truth;
use crate::params::Params;
use crate::race::Status;

/// A race that breaks the tyre rules is thrown out, which no time gain is worth.
const THROWN_OUT_S: f64 = 1_000.0;

/// Past this many seconds either way, more gain tells a team nothing new.
pub const GAIN_CAP_S: f64 = 10.0;

/// How old a used set is when a car has no new one of that compound left.
pub const USED_SET_AGE: u32 = 3;

/// What the tyre rules still ask of a car.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Owed {
    /// Sets still to be fitted, 0 to 2.
    pub sets: u8,
    /// Whether it has yet to race on a second compound.
    pub compound: bool,
}

impl Owed {
    fn index(self) -> usize {
        usize::from(self.sets.min(2)) * 2 + usize::from(self.compound)
    }

    /// What is still owed once a set of `to` replaces one of `from`.
    #[must_use]
    pub fn after(self, from: usize, to: usize) -> Self {
        Self {
            sets: self.sets.saturating_sub(1),
            compound: self.compound && from == to,
        }
    }

    const ALL: [Self; 6] = {
        const fn owed(sets: u8, compound: bool) -> Owed {
            Owed { sets, compound }
        }
        [
            owed(0, false),
            owed(0, true),
            owed(1, false),
            owed(1, true),
            owed(2, false),
            owed(2, true),
        ]
    };
}

/// The expected cost of the rest of the race, in seconds against fresh mediums and no stops.
#[derive(Debug, Clone)]
pub struct Plan {
    laps: usize,
    ages: usize,
    /// By laps left, then what is owed, compound and age.
    cost: Vec<f64>,
    /// What a stop costs under green, a safety car and a virtual safety car.
    stop: [f64; 3],
}

impl Plan {
    /// Works back from the flag with the best guess at pace.
    #[must_use]
    pub fn new(truth: &Truth, params: &Params, laps_left: u32) -> Self {
        let laps = laps_left as usize;
        let race_laps = params_laps(truth);
        let ages = race_laps + USED_SET_AGE as usize + 1;
        let stop = params.stop.clone();
        let usual = stop.loss_s.mean + stop.slow_share * stop.slow_extra_s;
        let costs = [usual, usual * stop.under_sc, usual * stop.under_vsc];
        // Tyres only wear: a fit that says otherwise is being fooled by the fuel.
        let mut wear = vec![0.0; 3 * ages];
        for (c, row) in wear.chunks_mut(ages).enumerate() {
            let mut worst = f64::NEG_INFINITY;
            for (age, cost) in (0_u32..).zip(row.iter_mut()) {
                worst = worst.max(truth.tyre(c, age));
                let worn_out = age >= params.rules.max_laps_on_a_set;
                *cost = worst + if worn_out { THROWN_OUT_S } else { 0.0 };
            }
        }
        // On any lap the race may be slowed, and a stop is then cheaper: worth waiting for. What
        // counts is one *coming out* that lasts until the pit entry. The share of laps run slowed
        // is several times that, and had teams waiting ten laps too long for a second chance.
        let c = params.cautions;
        let odds = [c.sc, c.vsc]
            .map(|k| k.per_lap * (k.laps / k.lap_factor.max(1.0)).min(1.0))
            .map(|chance| chance.min(0.4));
        let mut plan = Self {
            laps,
            ages,
            cost: vec![0.0; (laps + 1) * 18 * ages],
            stop: costs,
        };
        for owed in Owed::ALL {
            let out = owed.compound || owed.sets > 0;
            for c in 0..3 {
                for age in 0..ages {
                    let at = plan.at(0, owed, c, age);
                    plan.cost[at] = if out { THROWN_OUT_S } else { 0.0 };
                }
            }
        }
        for left in 1..=laps {
            for owed in Owed::ALL {
                for c in 0..3 {
                    let fresh = plan.best_tyre(left - 1, owed, c, [true; 3]).1;
                    for age in 0..ages {
                        let stay = plan.cost[plan.at(left - 1, owed, c, (age + 1).min(ages - 1))];
                        // There is no stopping at the end of the last lap.
                        let best = |stop: f64| {
                            if left == 1 {
                                stay
                            } else {
                                stay.min(stop + fresh)
                            }
                        };
                        let green = 1.0 - odds[0] - odds[1];
                        let then = green * best(costs[0])
                            + odds[0] * best(costs[1])
                            + odds[1] * best(costs[2]);
                        let at = plan.at(left, owed, c, age);
                        plan.cost[at] = wear[c * ages + age] + then;
                    }
                }
            }
        }
        plan
    }

    fn at(&self, left: usize, owed: Owed, compound: usize, age: usize) -> usize {
        ((left * 6 + owed.index()) * 3 + compound) * self.ages + age
    }

    /// What a stop is expected to cost with the track in this state.
    #[must_use]
    pub fn stop_s(&self, status: Status) -> f64 {
        self.stop[slow(status)]
    }

    /// The best set to fit with `left` laps to run on it, and the cost of the race from there.
    /// `new` says which compounds the car has an unused set of; the others come out of the used
    /// ones.
    #[must_use]
    pub fn best_tyre(&self, left: usize, owed: Owed, from: usize, new: [bool; 3]) -> (usize, f64) {
        let mut best = (1, f64::INFINITY);
        for (to, new) in new.into_iter().enumerate() {
            let age = if new { 0 } else { USED_SET_AGE as usize };
            let cost = self.cost[self.at(left.min(self.laps), owed.after(from, to), to, age)];
            if cost < best.1 {
                best = (to, cost);
            }
        }
        best
    }

    /// Seconds a stop at the end of this lap gains over carrying on, with `left` laps to run after
    /// it and tyres that will then have done `age` laps.
    #[must_use]
    pub fn gain(&self, car: Tyres, left: usize, status: Status) -> f64 {
        let age = (car.age as usize).min(self.ages - 1);
        let left = left.min(self.laps);
        let stay = self.cost[self.at(left, car.owed, car.compound, age)];
        let (_, fresh) = self.best_tyre(left, car.owed, car.compound, car.new);
        stay - fresh - self.stop[slow(status)]
    }
}

/// A car's tyres as a stop is weighed.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Tyres {
    /// The compound on the car.
    pub compound: usize,
    /// The laps the set will have done at the end of this lap.
    pub age: u32,
    /// What the rules still ask.
    pub owed: Owed,
    /// Which compounds it has an unused set of.
    pub new: [bool; 3],
}

/// A status's place in the table of what stops cost.
#[must_use]
pub fn slow(status: Status) -> usize {
    match status {
        Status::Green => 0,
        Status::Sc | Status::ScEnding | Status::Red => 1,
        Status::Vsc => 2,
    }
}

#[allow(clippy::cast_possible_truncation, clippy::cast_sign_loss)] // a whole number of laps
fn params_laps(truth: &Truth) -> usize {
    truth.scale().race_laps as usize
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::params::Params;
    use crate::{pace, sample, seen};

    const NOTHING: Owed = Owed {
        sets: 0,
        compound: false,
    };
    const COMPOUND: Owed = Owed {
        sets: 0,
        compound: true,
    };

    fn plan(params: &Params) -> Plan {
        let race = sample::race(1);
        let now = seen::at(&race, i64::MAX);
        let pace = pace::learn(&race, &now, params).unwrap();
        Plan::new(&pace.best(), params, race.laps)
    }

    fn tyres(age: u32, owed: Owed) -> Tyres {
        Tyres {
            compound: 1,
            age,
            owed,
            new: [true; 3],
        }
    }

    #[test]
    fn one_stop_is_best_somewhere_in_the_middle() {
        let plan = plan(&sample::params());
        // Laps run on the first mediums when stopping first pays.
        let first = (1..57)
            .find(|&lap| plan.gain(tyres(lap, COMPOUND), (57 - lap) as usize, Status::Green) > 0.0);
        // Wear 0.08 on mediums against 0.04 on hards: by hand, a third of the way or a bit past.
        assert!((15..=30).contains(&first.unwrap()), "{first:?}");
    }

    #[test]
    fn waiting_for_a_safety_car_is_worth_what_its_odds_say() {
        // A safety car would make the stop 6.9 s cheaper, and one comes out every hundred laps here:
        // on tyres past their best, waiting a lap offers a hundredth of that. How long it lasts is
        // no matter, for a team stops at its first chance.
        let mut params = sample::params();
        params.cautions.vsc.per_lap = 0.0;
        let gain = |sc: f64, params: &mut Params| {
            params.cautions.sc.per_lap = sc;
            plan(params).gain(tyres(30, COMPOUND), 27, Status::Green)
        };
        let (never, often) = (gain(0.0, &mut params), gain(0.01, &mut params));
        let waiting = never - often;
        assert!((waiting - 0.069).abs() < 0.01, "{waiting}");
    }

    #[test]
    fn a_stop_never_pays_on_fresh_tyres_or_near_the_flag() {
        let plan = plan(&sample::params());
        assert!(plan.gain(tyres(2, NOTHING), 50, Status::Green) < 0.0);
        assert!(plan.gain(tyres(30, NOTHING), 3, Status::Green) < 0.0);
    }

    #[test]
    fn a_car_that_owes_a_compound_must_stop_before_the_flag() {
        let plan = plan(&sample::params());
        assert!(plan.gain(tyres(30, COMPOUND), 1, Status::Green) > 500.0);
        let (to, _) = plan.best_tyre(1, COMPOUND, 1, [true; 3]);
        assert_ne!(to, 1, "another medium would not count");
    }

    #[test]
    fn a_stop_is_worth_more_behind_the_safety_car() {
        let plan = plan(&sample::params());
        let gain = |status| plan.gain(tyres(15, COMPOUND), 42, status);
        // Seven tenths of a 23 s stop: 6.9 s saved.
        assert!((gain(Status::Sc) - gain(Status::Green) - 6.9).abs() < 0.01);
    }

    #[test]
    fn a_limit_on_a_sets_laps_forces_the_stop() {
        let mut params = sample::params();
        params.rules.max_laps_on_a_set = 20;
        let plan = plan(&params);
        assert!(plan.gain(tyres(20, NOTHING), 15, Status::Green) > 500.0);
        assert!(plan.gain(tyres(3, NOTHING), 15, Status::Green) < 0.0);
    }

    #[test]
    fn sets_owed_run_down_with_each_stop() {
        let owed = Owed {
            sets: 2,
            compound: true,
        };
        assert_eq!(owed.after(1, 1).sets, 1);
        assert!(owed.after(1, 1).compound && !owed.after(1, 2).compound);
        assert_eq!(NOTHING.after(0, 0), NOTHING);
    }
}
