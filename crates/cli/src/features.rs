//! `undercut features`: every stop every team could have made, as its pit wall saw it, with what
//! it did.

use core::fmt::Write as _;

use undercut_engine::decide::Decision;

use crate::call::{SEED, in_order};
use crate::files;

/// Answers the command, one line a call: race, car, lap, gain, caution, cover, traffic,
/// age, run, stopped. `--params-dir DIR` first reads other parameters than the committed ones,
/// which is how the fit has teams' habits weighed before there is a finished file.
pub fn run(args: &[String]) -> Result<String, String> {
    let (folder, paths) = files::params_dir(args);
    let count = u64::try_from(paths.len()).map_err(|e| e.to_string())?;
    let each = in_order(count, |k| {
        paths
            .get(usize::try_from(k).unwrap_or(usize::MAX))
            .map_or(Ok(String::new()), |path| one(path, folder))
    });
    Ok(each.into_iter().collect::<Result<Vec<_>, _>>()?.concat())
}

fn one(path: &str, folder: Option<&str>) -> Result<String, String> {
    let race = files::race(path)?;
    let params = files::params_in(&race, folder)?;
    let mut out = String::new();
    for car in &race.cars {
        for lap in &car.laps {
            let Ok(decision) = Decision::new(&race, &params, car.number, lap.n, SEED) else {
                continue;
            };
            let w = decision.weigh();
            let _ = writeln!(
                out,
                "{} {} {} {:.3} {} {} {} {:.3} {:.3} {}",
                race.id,
                car.number,
                lap.n,
                w.gain,
                u8::from(w.caution),
                u8::from(w.cover),
                w.traffic,
                w.age,
                w.run,
                u8::from(lap.pit_in)
            );
        }
    }
    Ok(out)
}
