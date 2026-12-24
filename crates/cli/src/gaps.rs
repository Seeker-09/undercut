//! `undercut gaps`: every call in a race that was worse than another, by more than chance.

use core::fmt::Write as _;

use serde_json::{Value, json};
use undercut_engine::decide::FUTURES;
use undercut_engine::gaps::{self, AGAIN, Did, FALSE_SHARE, Measured, Question, SMALLEST};
use undercut_engine::race::Race;
use undercut_engine::sim::Call;
use undercut_engine::state;

use crate::call::{SEED, in_order, name};
use crate::files;

/// Answers the command: a report to read, or with `--json` everything found.
pub fn run(args: &[String]) -> Result<String, String> {
    let (as_json, path) = match args {
        [path] => (false, path),
        [flag, path] | [path, flag] if flag == "--json" => (true, path),
        _ => return Err("`gaps` takes one race file".into()),
    };
    let race = files::race(path)?;
    let params = files::params(&race, None)?;
    params.check(&race)?;
    let questions = gaps::questions(&race);
    let count = u64::try_from(questions.len()).map_err(|e| e.to_string())?;
    let answers = in_order(count, |k| {
        let question = &questions[usize::try_from(k).ok()?];
        let better = gaps::look(&race, &params, question, SEED)?;
        gaps::measure(&race, &params, question, better, SEED + 1, FUTURES)
    });
    let asked: Vec<(&Question, Measured)> = questions
        .iter()
        .zip(answers)
        .filter_map(|(q, a)| Some((q, a?)))
        .collect();
    let measured: Vec<&Measured> = asked.iter().map(|(_, m)| m).collect();
    let cleared = gaps::named(&measured);
    let again: Vec<Vec<Measured>> = in_order(u64::try_from(asked.len()).unwrap_or(0), |k| {
        let k = usize::try_from(k).unwrap_or(0);
        let (question, first) = &asked[k];
        if !cleared[k] {
            return Vec::new();
        }
        gaps::again(&race, &params, question, first.better, SEED + 2, FUTURES)
    });
    let named: Vec<bool> = again
        .iter()
        .map(|tries| tries.len() == AGAIN.len() && tries.iter().all(Measured::holds))
        .collect();
    let judged = measured.iter().filter(|m| !m.is_a_guess()).count();
    let unknown = questions.len() - judged;
    if as_json {
        let all: Vec<Value> = asked
            .iter()
            .zip(named.iter().zip(&again))
            .map(|((q, m), (&gap, again))| as_value(&race, q, m, gap, again))
            .collect();
        return Ok(json!({
            "race": race.id, "name": race.name, "season": race.season, "laps": race.laps,
            "false_share": FALSE_SHARE, "smallest": SMALLEST, "judged": judged, "cannot_tell": unknown,
            "questions": all,
        })
        .to_string());
    }
    let mut found: Vec<&(&Question, Measured)> = asked
        .iter()
        .zip(&named)
        .filter_map(|(a, &gap)| gap.then_some(a))
        .collect();
    found.sort_by(|a, b| b.1.gained().mean.total_cmp(&a.1.gained().mean));
    let mut out = format!(
        "{} {}: {} gaps in {} calls judged ({unknown} more it can't tell about)\n",
        race.season,
        race.name,
        found.len(),
        judged,
    );
    #[allow(clippy::cast_precision_loss)] // a race has under two hundred
    let by_chance = found.len() as f64 * FALSE_SHARE;
    let _ = writeln!(out, "of those, up to {by_chance:.1} may be chance\n");
    let dropped = cleared.iter().filter(|&&c| c).count() - found.len();
    if dropped > 0 {
        let _ = writeln!(
            out,
            "{dropped} more cleared the bar once and not when asked again: not named\n"
        );
    }
    for (question, measured) in found {
        let _ = writeln!(out, "{}", in_words(&race, question, measured));
    }
    Ok(out.trim_end().to_string())
}

fn code(race: &Race, number: u32) -> &str {
    let car = race.cars.iter().find(|c| c.number == number);
    car.map_or("?", |c| c.code.as_str())
}

/// A gap in a sentence.
pub fn in_words(race: &Race, question: &Question, m: &Measured) -> String {
    let who = format!("Car {} ({})", question.car, code(race, question.car));
    let tyre = |t: usize| ["softs", "mediums", "hards"][t];
    let did = match question.did {
        Did::StoppedLater(lap, t) => format!("pitted on lap {lap} for {}", tyre(t)),
        Did::Waited => format!("stayed out on lap {}", m.better.lap),
        Did::Stopped(t) => format!("pitted on lap {} for {}", m.better.lap, tyre(t)),
    };
    let better = match m.better.call {
        Call::Pit(t) if matches!(question.did, Did::Stopped(_)) => tyre(t).to_string(),
        Call::Pit(t) => format!("lap {} for {}", m.better.lap, tyre(t)),
        _ => "staying out".into(),
    };
    let gained = m.gained();
    let (low, high) = gained.range();
    let notice = notice_s(race, question.car, m.better.lap).map_or(String::new(), |s| {
        format!("; the race was slowed {s:.0} s before the pit entry")
    });
    format!(
        "{who} {did}; {better} would have been worth about {:.1} points more (90% range {low:.1} to {high:.1}){notice}",
        gained.mean
    )
}

/// How many seconds before the pit entry the race was slowed; `None` on a green track.
#[allow(clippy::cast_precision_loss)] // a race is under 2^31 ms
pub fn notice_s(race: &Race, car: u32, lap: u32) -> Option<f64> {
    state::notice_ms(race, car, lap).map(|ms| ms as f64 / 1000.0)
}

fn as_value(
    race: &Race,
    question: &Question,
    m: &Measured,
    gap: bool,
    again: &[Measured],
) -> Value {
    let gained = m.gained();
    let (low, high) = gained.range();
    let side = |i: usize| {
        let v = &m.verdicts[i];
        json!({"call": name(v.call), "unseen": v.unseen, "place": v.place, "places": [v.places.0, v.places.1], "points": v.points})
    };
    // Empty where the first asking named nothing: there was nothing to ask again.
    let again: Vec<Value> = AGAIN
        .iter()
        .zip(again)
        .map(|(times, m)| {
            let (low, high) = m.gained().range();
            json!({"laps_believed": times, "points": m.gained().mean, "range": [low, high], "holds": m.holds()})
        })
        .collect();
    json!({
        "again": again,
        "car": question.car, "code": code(race, question.car), "lap": m.better.lap, "gap": gap,
        "guess": m.is_a_guess(), "notice_s": notice_s(race, question.car, m.better.lap),
        "points": gained.mean, "range": [low, high], "chance": m.chance,
        "did": side(0), "better": side(1), "words": in_words(race, question, m),
    })
}
