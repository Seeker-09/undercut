//! The race state, printed.

use core::fmt::Write as _;

use undercut_engine::race::Race;
use undercut_engine::state::{self, CarNow, RaceState};

/// The race as the pit wall saw it when it could last call `car` in at the end of `lap`.
pub fn state(race: &Race, car: u32, lap: u32) -> Result<String, String> {
    let t = state::deadline(race, car, lap)
        .ok_or_else(|| format!("car {car} did not finish lap {lap} of {}", race.name))?;
    let now = state::at(race, t);
    let mut out = format!(
        "{} {}, lap {} of {}: the last moment to call car {car} in ({} after the start)\n",
        race.season,
        race.name,
        now.lap,
        now.laps,
        clock(t)
    );
    let _ = writeln!(
        out,
        "track {:?} since {}",
        now.status,
        clock(now.status_since_ms)
    );
    if let Some(w) = now.weather {
        let rain = if w.rain { ", raining" } else { "" };
        let _ = writeln!(out, "track {:.0} C, air {:.0} C{rain}", w.track_c, w.air_c);
    }
    let _ = writeln!(
        out,
        "\npos car  at line  tyre         age  stops  new sets left (S/M/H)"
    );
    for c in &now.cars {
        let _ = writeln!(out, "{}", row(&now, c, car));
    }
    Ok(out.trim_end().to_string())
}

fn row(now: &RaceState, c: &CarNow, asked: u32) -> String {
    let leader = &now.cars[0];
    let gap = match (c.gap_ms, leader.laps_done - c.laps_done) {
        _ if c.stopped => "out".into(),
        (_, down) if down > 1 => format!("+{} laps", down - 1),
        (Some(ms), _) => format!("{:+.3}", seconds(ms)),
        (None, _) => "-".into(),
    };
    let sets: Vec<String> = c.new_sets.values().map(u32::to_string).collect();
    let mark = if c.number == asked { "<" } else { "" };
    let pit = if c.in_pit { " in the pits" } else { "" };
    let line = format!(
        "{:>3} {:<4} {gap:<8} {:<12} {:>3}  {:<5}  {} {mark}{pit}",
        c.position,
        c.number,
        format!("{:?}", c.tyre),
        c.tyre_age,
        c.stops.len(),
        sets.join("/"),
    );
    line.trim_end().to_string()
}

/// Every car's position each time it crossed the line: `lap car position`, one a line.
pub fn positions(race: &Race) -> String {
    let mut out = String::new();
    for car in &race.cars {
        for lap in &car.laps {
            if let Some(now) = state::at(race, lap.end_ms).car(car.number) {
                let _ = writeln!(out, "{} {} {}", lap.n, car.number, now.position);
            }
        }
    }
    out.trim_end().to_string()
}

#[allow(clippy::cast_precision_loss)] // a race is under 2^53 ms
fn seconds(ms: i64) -> f64 {
    ms as f64 / 1000.0
}

fn clock(ms: i64) -> String {
    let s = ms.max(0) / 1000;
    format!("{}:{:02}:{:02}", s / 3600, s / 60 % 60, s % 60)
}
