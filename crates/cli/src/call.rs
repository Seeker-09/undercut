//! `undercut call`: what each option at one pit wall decision is worth.

use core::fmt::Write as _;
use std::sync::atomic::{AtomicU64, Ordering};

use undercut_engine::decide::{BLOCKS, Decision, FUTURES, Verdict};
use undercut_engine::sim::Call;

use crate::{files, number, pairs};

/// The seed every call uses unless told another: the same question gives the same answer.
pub const SEED: u64 = 2027;

/// The share of an option's futures on tyres older than teams have run them that is worth a
/// warning.
const WORTH_SAYING: f64 = 0.10;

/// Answers the command.
pub fn run(args: &[String]) -> Result<String, String> {
    let (path, flags) = args.split_first().ok_or("`call` needs a race file")?;
    let (mut car, mut lap, mut params, mut futures, mut seed) = (None, None, None, FUTURES, SEED);
    for (flag, value) in pairs(flags)? {
        match flag {
            "--car" => car = Some(number(flag, value)?),
            "--lap" => lap = Some(number(flag, value)?),
            "--params" => params = Some(value),
            "--futures" => futures = number::<u32>(flag, value)?.div_ceil(64).max(2),
            "--seed" => seed = number(flag, value)?,
            _ => return Err(format!("unknown option `{flag}`")),
        }
    }
    let (car, lap) = car.zip(lap).ok_or("`call` needs --car and --lap")?;
    let race = files::race(path)?;
    let params = files::params(&race, params)?;
    let decision = match Decision::new(&race, &params, car, lap, seed) {
        Ok(decision) => decision,
        // An answer, not a failure: the model knows what it does not cover.
        Err(why) => return Ok(format!("can't tell: {why}")),
    };
    let calls = decision.options();
    let blocks = in_order(BLOCKS, |k| decision.block(k, futures, &calls));
    let verdicts = decision.verdicts(&calls, &blocks);
    let mut out = format!(
        "{} {}, car {car} at the end of lap {lap} of {}: {} futures of each option\n\n\
         option          finishes (9 in 10)   points   against staying out (9 in 10)",
        race.season,
        race.name,
        race.laps,
        BLOCKS * u64::from(futures)
    );
    for v in &verdicts {
        let _ = write!(out, "\n{}", row(v));
    }
    Ok(out)
}

fn row(v: &Verdict) -> String {
    let (low, high) = v.gained.range();
    let against = if v.call == Call::Stay {
        String::new()
    } else {
        format!("   {:+.2} ({low:+.2} to {high:+.2})", v.gained.mean)
    };
    let flag = if v.unseen >= WORTH_SAYING {
        format!(
            "\n                a guess in part: {:.0}% of these futures run a set longer than teams have",
            100.0 * v.unseen
        )
    } else {
        String::new()
    };
    format!(
        "{:<14}  P{:<4.1} (P{} to P{})     {:>6.2}{against}{flag}",
        name(v.call),
        v.place,
        v.places.0,
        v.places.1,
        v.points,
    )
}

/// An option in words.
pub fn name(call: Call) -> String {
    let tyre = |t: usize| ["soft", "medium", "hard"][t];
    match call {
        Call::Stay => "stay out".into(),
        Call::Usual => "as teams do".into(),
        Call::Pit(t) => format!("pit for {}", tyre(t)),
        Call::WaitUntil(lap, t) => format!("lap {lap}, {}", tyre(t)),
    }
}

/// Runs `job` for 0 to `count` on every core and returns the answers in order, so that how many
/// cores there are, and which finished first, cannot show in a result.
pub fn in_order<T: Send>(count: u64, job: impl Fn(u64) -> T + Sync) -> Vec<T> {
    let cores = std::thread::available_parallelism().map_or(1, usize::from);
    let next = AtomicU64::new(0);
    let mut done: Vec<(u64, T)> = std::thread::scope(|scope| {
        let workers: Vec<_> = (0..cores)
            .map(|_| {
                scope.spawn(|| {
                    let mut mine = Vec::new();
                    loop {
                        let k = next.fetch_add(1, Ordering::Relaxed);
                        if k >= count {
                            return mine;
                        }
                        mine.push((k, job(k)));
                    }
                })
            })
            .collect();
        workers
            .into_iter()
            .flat_map(|w| w.join().expect("a worker finishes"))
            .collect()
    });
    done.sort_by_key(|(k, _)| *k);
    done.into_iter().map(|(_, t)| t).collect()
}
