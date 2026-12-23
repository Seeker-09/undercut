//! `undercut speed`: how long a pit wall would wait for an answer on this machine.

use std::time::Instant;

use undercut_engine::decide::{BLOCKS, Decision, FUTURES};
use undercut_engine::sample;

use crate::call::{SEED, in_order};
use crate::{number, pairs};

/// Tries, of which the quickest counts: a busy machine only ever makes one slower.
const TRIES: u32 = 5;

/// Answers the command.
pub fn run(args: &[String]) -> Result<String, String> {
    let (mut within, mut futures) = (None, FUTURES);
    for (flag, value) in pairs(args)? {
        match flag {
            "--within" => within = Some(number::<u128>(flag, value)?),
            "--futures" => futures = number::<u32>(flag, value)?.div_ceil(64).max(2),
            _ => return Err(format!("unknown option `{flag}`")),
        }
    }
    let (race, params) = (sample::race(SEED), sample::params());
    let mut quickest = u128::MAX;
    for _ in 0..TRIES {
        let started = Instant::now();
        let decision = Decision::new(&race, &params, 8, 12, SEED)?;
        let calls = decision.options();
        let blocks = in_order(BLOCKS, |k| decision.block(k, futures, &calls));
        let options = decision.verdicts(&calls, &blocks).len();
        debug_assert_eq!(options, 4);
        quickest = quickest.min(started.elapsed().as_millis());
    }
    let cores = std::thread::available_parallelism().map_or(1, usize::from);
    let said = format!(
        "{} futures of 4 options, 45 laps to run: {quickest} ms on {cores} cores",
        BLOCKS * u64::from(futures)
    );
    match within {
        Some(limit) if quickest > limit => Err(format!("{said}, over the {limit} ms allowed")),
        _ => Ok(said),
    }
}
