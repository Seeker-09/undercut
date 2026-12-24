//! The gap finder: calls that were worse than another the team could have made, by more than the
//! engine's own doubt.
//!
//! Three things keep it honest. A missed window is one gap, not one for every lap it stayed open:
//! each stint gives one question about stopping earlier, and each stop one about not making it.
//! The best of many options looks better than it is, so the option found on one set of futures is
//! measured again on fresh ones. And with many questions asked, some look like gaps by chance
//! alone: Benjamini and Hochberg's rule holds the share of those among the gaps reported.
//!
//! What clears all that still rests on this model being right about how much a race's own laps
//! tell. So it is asked again on other futures, with those laps believed half as much and twice as
//! much, and is a gap only if it holds every time.

use crate::decide::{BLOCKS, Decision, Estimate, GUESS, Verdict};
use crate::params::Params;
use crate::race::{Car, Race, Status};
use crate::sim::Call;
use crate::state;

/// At most this share of the gaps reported are expected to be chance.
pub const FALSE_SHARE: f64 = 0.10;
/// The least a gap is worth in points: half of the point the smallest gain on track brings. Inside the
/// model a smaller one can be certain; the model is not that good.
pub const SMALLEST: f64 = 0.5;
/// How much more or less a race's own laps are believed when a gap is asked again.
pub const AGAIN: [f64; 3] = [0.5, 1.0, 2.0];
/// The first lap looked at: before it, too little has been seen.
const FIRST_LAP: u32 = 5;
/// Futures a block plays while looking for the best option; the measurement plays all of them.
const LOOKING: u32 = 4;

/// One question about one car: could it have done better here?
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Question {
    /// The car's number.
    pub car: u32,
    /// The laps at the end of which the better call might have been made.
    pub laps: Vec<u32>,
    /// What the team did.
    pub did: Did,
}

/// What a team did.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Did {
    /// It stopped at the end of this lap for this compound; the question is whether to have
    /// stopped earlier.
    StoppedLater(u32, usize),
    /// It came in only when the race was slowed, or never: the question is the same, and it is
    /// judged as if it had been ready to stop whenever that paid.
    Waited,
    /// It stopped here for this compound; the question is whether to have done something else.
    Stopped(usize),
}

impl Did {
    /// The call this was, seen from a lap at which it could have been another.
    #[must_use]
    pub fn call(self) -> Call {
        match self {
            Self::StoppedLater(lap, tyre) => Call::WaitUntil(lap, tyre),
            Self::Waited => Call::Stay,
            Self::Stopped(tyre) => Call::Pit(tyre),
        }
    }
}

/// The better call a question turned up, before it is measured.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Candidate {
    /// The lap to have made it at the end of.
    pub lap: u32,
    /// The call.
    pub call: Call,
}

/// A better call, measured on fresh futures.
#[derive(Debug, Clone, PartialEq)]
pub struct Measured {
    /// The better call.
    pub better: Candidate,
    /// What the team's own call was worth, and what the better one was, on the same futures.
    pub verdicts: [Verdict; 2],
    /// How likely a difference this large is if there were none.
    pub chance: f64,
}

impl Measured {
    /// The points the better call gained.
    #[must_use]
    pub fn gained(&self) -> Estimate {
        self.verdicts[1].gained
    }

    /// Whether the better call rests on tyres lasting longer than teams have run them: then the
    /// engine cannot tell, however sure its numbers look.
    #[must_use]
    pub fn is_a_guess(&self) -> bool {
        self.verdicts[1].unseen >= GUESS
    }

    /// Whether the better call is better on its own evidence: worth having, no guess, and with its
    /// whole nine in ten range on the right side of nothing.
    #[must_use]
    pub fn holds(&self) -> bool {
        !self.is_a_guess() && self.gained().mean >= SMALLEST && self.gained().range().0 > 0.0
    }
}

/// Every question one race asks: for each car, each stint and the stop that ended it.
#[must_use]
pub fn questions(race: &Race) -> Vec<Question> {
    race.cars.iter().flat_map(|car| of_car(race, car)).collect()
}

fn of_car(race: &Race, car: &Car) -> Vec<Question> {
    let mut out = Vec::new();
    let mut from = 0;
    let last = car.laps.last().map_or(0, |l| l.n);
    let stops = car.laps.iter().filter(|l| l.pit_in);
    for stop in stops {
        let fitted = car.laps.iter().find(|l| l.n == stop.n + 1);
        let Some(fitted) = fitted.filter(|l| l.new_tyres && l.tyre.is_slick()) else {
            from = stop.n;
            continue; // a penalty served, a car put away, or a wet race
        };
        let tyre = crate::pace::index(fitted.tyre);
        let slowed = state::deadline(race, car.number, stop.n)
            .is_none_or(|t| state::at(race, t).status != Status::Green);
        out.push(Question {
            car: car.number,
            laps: (FIRST_LAP.max(from + 3)..stop.n).collect(),
            did: if slowed {
                Did::Waited
            } else {
                Did::StoppedLater(stop.n, tyre)
            },
        });
        out.push(Question {
            car: car.number,
            laps: vec![stop.n],
            did: Did::Stopped(tyre),
        });
        from = stop.n;
    }
    out.push(Question {
        car: car.number,
        laps: (FIRST_LAP.max(from + 3)..last.min(race.laps - 1)).collect(),
        did: Did::Waited,
    });
    out.retain(|q| !q.laps.is_empty());
    out
}

/// Looks through every option on every lap of a question for the one that beats what the team did
/// by the most. `None` where the engine can tell nothing on any of those laps.
#[must_use]
pub fn look(race: &Race, params: &Params, question: &Question, seed: u64) -> Option<Candidate> {
    let did = question.did.call();
    let mut best: Option<(f64, Candidate)> = None;
    for &lap in &question.laps {
        let Ok(decision) = Decision::new(race, params, question.car, lap, seed) else {
            continue;
        };
        let calls = options(did);
        let blocks: Vec<_> = (0..BLOCKS)
            .map(|k| decision.block(k, LOOKING, &calls))
            .collect();
        for verdict in &decision.verdicts(&calls, &blocks)[1..] {
            let gained = verdict.gained.mean;
            if best.is_none_or(|(most, _)| gained > most) {
                let call = verdict.call;
                best = Some((gained, Candidate { lap, call }));
            }
        }
    }
    best.map(|(_, candidate)| candidate)
}

/// What the team did, then everything else it could have done.
fn options(did: Call) -> Vec<Call> {
    let all = [Call::Pit(0), Call::Pit(1), Call::Pit(2)];
    let mut calls = vec![did];
    if let Call::Pit(_) = did {
        calls.push(Call::Stay);
    }
    calls.extend(all.into_iter().filter(|c| *c != did));
    calls
}

/// Measures a candidate on futures the search never saw, `futures` of them a block.
#[must_use]
pub fn measure(
    race: &Race,
    params: &Params,
    question: &Question,
    better: Candidate,
    seed: u64,
    futures: u32,
) -> Option<Measured> {
    let decision = Decision::new(race, params, question.car, better.lap, seed).ok()?;
    let calls = [question.did.call(), better.call];
    let blocks: Vec<_> = (0..BLOCKS)
        .map(|k| decision.block(k, futures, &calls))
        .collect();
    let verdicts: [Verdict; 2] = decision.verdicts(&calls, &blocks).try_into().ok()?;
    let gained = verdicts[1].gained;
    Some(Measured {
        better,
        chance: if gained.sd > 0.0 {
            // The upper tail of the normal curve.
            0.5 * libm::erfc(gained.mean / gained.sd / core::f64::consts::SQRT_2)
        } else {
            1.0
        },
        verdicts,
    })
}

/// Asks after one gap again, once for each of [`AGAIN`], each time on futures of its own. One that
/// does not hold every time was leaning on how this model is set, and is no gap.
#[must_use]
pub fn again(
    race: &Race,
    params: &Params,
    question: &Question,
    better: Candidate,
    seed: u64,
    futures: u32,
) -> Vec<Measured> {
    let once = |(seed, times): (u64, f64)| {
        let mut params = params.clone();
        params.pace.learning = (params.pace.learning * times).min(1.0);
        measure(race, &params, question, better, seed, futures)
    };
    (seed..).zip(AGAIN).filter_map(once).collect()
}

/// Which of these are gaps: worth having, not a guess, and not chance.
#[must_use]
pub fn named(asked: &[&Measured]) -> Vec<bool> {
    let sure = |m: &Measured| !m.is_a_guess();
    let judged = asked.iter().filter(|m| sure(m));
    let mut real = beyond_chance(&judged.map(|m| m.chance).collect::<Vec<_>>()).into_iter();
    asked
        .iter()
        .map(|m| sure(m) && real.next() == Some(true) && m.gained().mean >= SMALLEST)
        .collect()
}

/// Which of these are more than chance, when at most [`FALSE_SHARE`] of those named may be chance: the most
/// that can be named while the least sure of them still clears its share of the bar.
#[must_use]
pub fn beyond_chance(chances: &[f64]) -> Vec<bool> {
    let mut order: Vec<usize> = (0..chances.len()).collect();
    order.sort_by(|&a, &b| chances[a].total_cmp(&chances[b]).then(a.cmp(&b)));
    #[allow(clippy::cast_precision_loss)] // hundreds of questions
    let bar = |rank: usize| FALSE_SHARE * (rank + 1) as f64 / chances.len() as f64;
    let named = order
        .iter()
        .enumerate()
        .rposition(|(rank, &i)| chances[i] <= bar(rank))
        .map_or(0, |rank| rank + 1);
    let mut out = vec![false; chances.len()];
    for &i in &order[..named] {
        out[i] = true;
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::sample;

    fn measured(gained: f64, chance: f64, unseen: f64) -> Measured {
        let verdict = |call, mean, unseen| Verdict {
            call,
            place: 5.0,
            places: (4, 6),
            points: 10.0,
            gained: Estimate { mean, sd: 0.1 },
            unseen,
        };
        let better = Candidate {
            lap: 20,
            call: Call::Pit(1),
        };
        Measured {
            better,
            verdicts: [
                verdict(Call::Stay, 0.0, 0.9),
                verdict(better.call, gained, unseen),
            ],
            chance,
        }
    }

    #[test]
    fn a_better_call_on_tyres_older_than_anyone_has_run_is_no_gap() {
        let (sure, guess) = (measured(1.9, 1e-9, 0.0), measured(1.9, 1e-9, 0.86));
        assert_eq!(named(&[&sure, &guess]), [true, false]);
        assert!(guess.is_a_guess() && !sure.is_a_guess());
    }

    #[test]
    fn a_gap_too_small_to_show_is_no_gap() {
        assert_eq!(
            named(&[&measured(0.2, 1e-9, 0.0), &measured(0.5, 1e-9, 0.0)]),
            [false, true]
        );
    }

    #[test]
    fn a_gap_that_only_just_clears_nothing_does_not_hold() {
        let sure = |sd| {
            let mut m = measured(0.6, 0.01, 0.0);
            m.verdicts[1].gained.sd = sd;
            m.holds()
        };
        assert!(sure(0.3) && !sure(0.4)); // 0.6 less 1.645 of these: 0.11, and -0.06
        assert!(!measured(0.4, 1e-9, 0.0).holds());
        assert!(!measured(1.9, 1e-9, 0.5).holds());
    }

    #[test]
    fn asking_again_believes_the_laps_less_and_more_on_other_futures() {
        let race = sample::race(1);
        let mut params = sample::params();
        params.pace.learning = 0.2;
        let question = Question {
            car: 1,
            laps: vec![17],
            did: Did::Waited,
        };
        let better = Candidate {
            lap: 17,
            call: Call::Pit(2),
        };
        let found = again(&race, &params, &question, better, 9, 4);
        let by_hand = [(9, 0.1), (10, 0.2), (11, 0.4)].map(|(seed, learning)| {
            params.pace.learning = learning;
            measure(&race, &params, &question, better, seed, 4).unwrap()
        });
        assert_eq!(found, by_hand);
        assert_ne!(found[0].gained(), found[2].gained());
    }

    #[test]
    fn a_guess_does_not_raise_the_bar_for_the_rest() {
        // On its own 0.09 clears one question's bar; among ten, it would not.
        let mut all = vec![measured(1.0, 0.09, 0.0)];
        all.resize(10, measured(1.0, 0.9, 0.5));
        assert!(named(&all.iter().collect::<Vec<_>>())[0]);
    }

    #[test]
    fn chance_alone_is_not_named() {
        // Twenty questions with nothing in them: one is under 5% by luck.
        let nothing: Vec<f64> = (1..=20).map(|i| f64::from(i) / 21.0).collect();
        assert!(beyond_chance(&nothing).iter().all(|named| !named));
    }

    #[test]
    fn a_clear_gap_is_named_among_many_questions() {
        let mut chances: Vec<f64> = (1..=20).map(|i| f64::from(i) / 21.0).collect();
        chances[7] = 0.001;
        let named = beyond_chance(&chances);
        assert_eq!(named.iter().filter(|n| **n).count(), 1);
        assert!(named[7]);
    }

    #[test]
    fn the_bar_rises_with_each_gap_that_clears_it() {
        // 0.04 misses the bar for one in ten questions (0.01) and clears the one for four (0.04).
        let named = beyond_chance(&[0.04, 0.02, 0.03, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.005]);
        assert_eq!(
            named,
            [
                true, true, true, false, false, false, false, false, false, true
            ]
        );
        assert_eq!(beyond_chance(&[]), [] as [bool; 0]);
    }
}
