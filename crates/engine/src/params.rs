//! What the engine believes before a race: the parameter file `fit/` writes, one per race.
//!
//! Times are in seconds on a 90 s lap and tyre ages in laps of a 57-lap race, so that one number
//! means the same at Monaco and at Spa; [`crate::pace::Scale`] turns them into the race's own.

use std::collections::BTreeMap;

use serde::Deserialize;

use crate::race::{Race, Tyre};

/// The layout of the parameter file this engine reads.
pub const SCHEMA: u32 = 1;

/// A mean and how unsure it is.
#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
pub struct Belief {
    /// The best guess.
    pub mean: f64,
    /// Its standard deviation.
    pub sd: f64,
}

/// What moves a lap time.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Pace {
    /// Seconds gained for each lap run: fuel burnt off and grip laid down, which cannot be told
    /// apart.
    pub trend: Belief,
    /// A fresh soft against a fresh medium.
    pub soft: Belief,
    /// A fresh hard against a fresh medium.
    pub hard: Belief,
    /// What each lap of age costs a soft.
    pub wear_soft: Belief,
    /// What each lap of age costs a medium.
    pub wear_medium: Belief,
    /// What each lap of age costs a hard.
    pub wear_hard: Belief,
    /// How far one lap is from the next, all else equal.
    pub noise_s: f64,
    /// How far one stint is from the next, all else equal.
    pub stint_s: f64,
    /// How far a track that is hard on one compound is hard on the others: 0 not at all, 1 wholly.
    pub wear_alike: f64,
    /// How much of what this race's own laps say is taken in: 1 all of it, 0 none. Only the backtest
    /// asks for less, to see what listening earns.
    #[serde(default = "all_of_it")]
    pub learning: f64,
}

fn all_of_it() -> f64 {
    1.0
}

impl Pace {
    /// The six effects, in the order the regression holds them.
    #[must_use]
    pub fn effects(&self) -> [Belief; 6] {
        [
            self.trend,
            self.soft,
            self.hard,
            self.wear_soft,
            self.wear_medium,
            self.wear_hard,
        ]
    }
}

/// How long tyres last.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Tyres {
    /// The share of a race each compound has been made to last by all but the longest stints.
    pub life: BTreeMap<Tyre, f64>,
    /// Past that, each lap costs this much more than the one before: a guess, for nobody has
    /// shown us.
    pub cliff_s: f64,
}

/// What a stop costs.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Stop {
    /// Seconds lost to a car that stays out, on this circuit.
    pub loss_s: Belief,
    /// How far one clean stop is from the next.
    pub spread_s: f64,
    /// The share of stops that go wrong.
    pub slow_share: f64,
    /// What a stop gone wrong costs on top.
    pub slow_extra_s: f64,
    /// The share of a green stop's cost paid behind the safety car.
    pub under_sc: f64,
    /// The share paid under a virtual safety car.
    pub under_vsc: f64,
}

/// One kind of caution.
#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
pub struct Caution {
    /// The odds of one starting on any one lap.
    pub per_lap: f64,
    /// How long one lasts on average, counted in laps at racing speed.
    pub laps: f64,
    /// How far one's length is from the next's.
    pub laps_sd: f64,
    /// How many times longer the leader's laps take.
    pub lap_factor: f64,
}

/// The three kinds.
#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
pub struct Cautions {
    /// The safety car.
    pub sc: Caution,
    /// The virtual safety car.
    pub vsc: Caution,
    /// The red flag.
    pub red: Caution,
}

/// The other cars.
#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
pub struct Field {
    /// The odds that a running car stops for good on any one lap.
    pub retire_per_lap: f64,
    /// How much slower each grid slot further back tends to race.
    pub grid_s: f64,
    /// How far cars sit from that line.
    pub car_sd: f64,
    /// The odds of passing the car within reach ahead are
    /// `1 / (1 + exp(-(pass_ease + pass_bite x pace advantage)))` a lap.
    pub pass_ease: f64,
    /// What a second a lap of pace adds to those odds.
    pub pass_bite: f64,
}

/// When teams pit: `1 / (1 + exp(-(base + gain x G + ...)))` a lap, where G is what the stop is
/// worth in clear air, in seconds. Fitted on the calls teams made in earlier races.
#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
pub struct Policy {
    /// The odds when the stop gains nothing.
    pub base: f64,
    /// Per second gained, up to [`crate::plan::GAIN_CAP_S`] either way.
    pub gain: f64,
    /// Under a safety car or virtual safety car.
    pub caution: f64,
    /// When a car within reach, ahead or behind, has just stopped.
    pub cover: f64,
    /// Per car the stop would drop it just behind.
    pub traffic: f64,
    /// Per race's length the tyres have done.
    pub age: f64,
    /// Per race's length already run.
    pub run: f64,
}

impl Default for Policy {
    /// Before any race has been read: pits when it pays, more surely the more it pays.
    fn default() -> Self {
        Self {
            base: -2.5,
            gain: 0.5,
            caution: 0.0,
            cover: 0.0,
            traffic: 0.0,
            age: 0.0,
            run: 0.0,
        }
    }
}

/// The season's rules, with the event's own.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Rules {
    /// Points for each place, from first.
    pub points: Vec<f64>,
    /// How many dry compounds a dry race asks for.
    pub compounds_needed: u32,
    /// How many sets of tyres the race asks for.
    pub sets_needed: u32,
    /// The most laps a set may do.
    pub max_laps_on_a_set: u32,
}

/// Everything believed before one race.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Params {
    /// The file's layout; [`SCHEMA`] is the one read here.
    pub schema: u32,
    /// The race these are for.
    pub race: String,
    /// The day of the last race they learnt from; empty when there was none.
    pub fitted_through: String,
    /// How many races they learnt from.
    pub fitted_on: u32,
    /// What moves a lap time.
    pub pace: Pace,
    /// How long tyres last.
    pub tyres: Tyres,
    /// What a stop costs.
    pub stop: Stop,
    /// Safety cars and red flags.
    pub cautions: Cautions,
    /// The other cars.
    pub field: Field,
    /// When teams pit.
    #[serde(default)]
    pub policy: Policy,
    /// The rules.
    pub rules: Rules,
}

impl Params {
    /// Refuses parameters that are not this race's, or that learnt from it or from a later one.
    ///
    /// # Errors
    ///
    /// Says which of those it is.
    pub fn check(&self, race: &Race) -> Result<(), String> {
        if self.schema != SCHEMA {
            let theirs = self.schema;
            return Err(format!(
                "parameters have layout {theirs}, this engine reads {SCHEMA}"
            ));
        }
        if self.race != race.id {
            return Err(format!("parameters are for {}, not {}", self.race, race.id));
        }
        if self.fitted_through >= race.date {
            return Err(format!(
                "parameters learnt from a race on {}: {} was run on {}, and would be judged with \
                 hindsight",
                self.fitted_through, race.id, race.date
            ));
        }
        Ok(())
    }
}
