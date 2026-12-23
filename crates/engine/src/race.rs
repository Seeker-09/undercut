//! A race as the timing screens recorded it: the file `fit/` writes for each race, read here.
//!
//! Times are whole milliseconds from the first car's lap 1 start. What only the end of the race
//! told is in [`Race::result`], which nothing that judges a lap may read.

use std::collections::BTreeMap;

use serde::Deserialize;

/// The layout of the race file this engine reads.
pub const SCHEMA: u32 = 3;

/// A tyre compound, by the name painted on it for the weekend.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash, Deserialize)]
#[serde(rename_all = "UPPERCASE")]
pub enum Tyre {
    /// The weekend's softest dry tyre.
    Soft,
    /// The middle dry tyre.
    Medium,
    /// The hardest dry tyre.
    Hard,
    /// The green tyre, for a damp track.
    Intermediate,
    /// The blue tyre, for standing water.
    Wet,
    /// The source never said.
    #[serde(other)]
    Unknown,
}

impl Tyre {
    /// The three dry compounds, softest first.
    pub const SLICKS: [Self; 3] = [Self::Soft, Self::Medium, Self::Hard];

    /// Whether this is a dry tyre.
    #[must_use]
    pub fn is_slick(self) -> bool {
        Self::SLICKS.contains(&self)
    }
}

/// The track's state.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Status {
    /// Racing.
    Green,
    /// Behind the safety car.
    Sc,
    /// Behind the safety car, which has said it comes in this lap.
    ScEnding,
    /// Under a virtual safety car.
    Vsc,
    /// Stopped.
    Red,
}

/// When the track changed state, and to what.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
pub struct TrackChange {
    /// When it changed.
    pub t_ms: i64,
    /// What it changed to.
    pub status: Status,
}

/// A spell in which race control had the pit lane's entry closed.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
pub struct Closure {
    /// When it closed.
    pub from_ms: i64,
    /// When it opened again; `None` where it never did.
    pub to_ms: Option<i64>,
}

/// One weather reading.
#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
pub struct Weather {
    /// When it was read.
    pub t_ms: i64,
    /// The track's temperature in Celsius.
    pub track_c: f64,
    /// The air's temperature in Celsius.
    pub air_c: f64,
    /// Whether rain was falling.
    pub rain: bool,
}

/// One lap, as run.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
pub struct Lap {
    /// The lap's number, from 1.
    pub n: u32,
    /// When the car crossed the line to end it.
    pub end_ms: i64,
    /// How long it took; `None` where neither source timed it.
    pub time_ms: Option<i64>,
    /// The tyres it was run on.
    pub tyre: Tyre,
    /// How many laps those tyres had done before it.
    pub age: u32,
    /// Whether the car pitted at the end of it.
    #[serde(default, rename = "in")]
    pub pit_in: bool,
    /// Whether the car started it from the pit lane.
    #[serde(default, rename = "out")]
    pub pit_out: bool,
    /// Whether it was the first lap on another set.
    #[serde(default)]
    pub new_tyres: bool,
    /// When the car entered the pit lane, on a lap it pitted at the end of.
    #[serde(default)]
    pub entry_ms: Option<i64>,
    /// When it left the pit lane again.
    #[serde(default)]
    pub exit_ms: Option<i64>,
}

/// One car's race.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Car {
    /// The car's number.
    pub number: u32,
    /// The driver's three letters.
    pub code: String,
    /// The team.
    pub team: String,
    /// Where it started.
    pub grid: u32,
    /// The unused sets of each dry compound it had on the grid.
    pub new_sets: BTreeMap<Tyre, u32>,
    /// Its laps, in order.
    pub laps: Vec<Lap>,
}

/// How a car's race ended.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Finish {
    /// The car's number.
    pub number: u32,
    /// Where it was classified.
    pub position: u32,
    /// The points it scored.
    pub points: f64,
    /// The laps it completed.
    pub laps: u32,
    /// How it finished, in the officials' word.
    pub status: String,
}

/// One race.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Race {
    /// The file's layout; [`SCHEMA`] is the one read here.
    pub schema: u32,
    /// The race's short name: season and round.
    pub id: String,
    /// The season.
    pub season: u32,
    /// The race's place in the season.
    pub round: u32,
    /// The race's name.
    pub name: String,
    /// The circuit's name.
    pub circuit: String,
    /// The day it was run.
    pub date: String,
    /// Its length in laps.
    pub laps: u32,
    /// The time from the pit lane's entry to the timing line for a car that stays out, at racing
    /// speed.
    pub entry_to_line_ms: i64,
    /// The hash of every table the file was built from.
    pub inputs: BTreeMap<String, String>,
    /// The cars.
    pub cars: Vec<Car>,
    /// The track's state through the race, in order.
    pub track: Vec<TrackChange>,
    /// When the pit lane's entry was closed, in order.
    pub pit_closed: Vec<Closure>,
    /// The weather through the race, in order.
    pub weather: Vec<Weather>,
    /// How it ended: hindsight, for scoring only.
    pub result: Vec<Finish>,
}
