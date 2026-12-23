//! The determinism probe: one pit wall call on a made-up race, judged on thousands of futures by
//! the whole engine, after a fixed run of the arithmetic the engine is built from (the seeded
//! random stream, uniform and normal draws, `libm`'s exp, log, pow, sqrt and cos, and a running
//! sum in a fixed order), written out as bytes and hashed. CI runs it on Linux, Windows and macOS
//! ARM and compares the hashes with `data/determinism/probe.sha256`: one hash everywhere means a
//! replayed call gives the same answer on any machine.

/// The seed CI runs the probe with.
pub const SEED: u64 = 2027;

/// How many draws CI's probe makes: enough that a one-ulp difference in any maths function
/// would almost surely show.
pub const DRAWS: usize = 100_000;

use core::fmt::Write as _;
use rand_chacha::ChaCha8Rng;
use rand_chacha::rand_core::{Rng, SeedableRng};

use sha2::{Digest, Sha256};

use crate::decide::Decision;
use crate::sample;

/// The probe's output: for each draw, its normal draw, wear factor and running sum, as
/// little-endian `f64` bytes.
#[must_use]
pub fn bytes(seed: u64, draws: usize) -> Vec<u8> {
    let mut rng = ChaCha8Rng::seed_from_u64(seed);
    let mut out = Vec::with_capacity(draws * 3 * 8);
    let mut running = 0.0_f64;
    for _ in 0..draws {
        let (u1, u2) = (unit(&mut rng), unit(&mut rng));
        // Box-Muller: one standard normal draw, the shape of lap-to-lap noise.
        let z = libm::sqrt(-2.0 * libm::log(u1)) * libm::cos(core::f64::consts::TAU * u2);
        // A wear-like factor: exponential and power growth, the shape of a tyre's lap time loss.
        let wear = libm::exp(0.05 * z) * libm::pow(1.0 + u2, 1.5);
        // Summed in draw order, never in parallel, so rounding happens in the same order.
        running += z * wear;
        out.extend_from_slice(&z.to_le_bytes());
        out.extend_from_slice(&wear.to_le_bytes());
        out.extend_from_slice(&running.to_le_bytes());
    }
    out
}

/// What the engine says one car of [`sample::race`] should do on lap 20, as the bytes of every
/// number in the answer.
///
/// # Panics
///
/// If the made-up race stops being one the engine can judge.
#[must_use]
pub fn call(seed: u64) -> Vec<u8> {
    let params = sample::params();
    let race = sample::race(seed);
    let decision = Decision::new(&race, &params, 8, 20, seed).expect("the made-up race is dry");
    let calls = decision.options();
    let blocks: Vec<_> = (0..16).map(|k| decision.block(k, 40, &calls)).collect();
    decision
        .verdicts(&calls, &blocks)
        .iter()
        .flat_map(|v| [v.place, v.points, v.gained.mean, v.gained.sd])
        .flat_map(f64::to_le_bytes)
        .collect()
}

/// The SHA-256 of [`bytes`] and then [`call`], as lowercase hex.
#[must_use]
pub fn hash(seed: u64, draws: usize) -> String {
    let mut all = Sha256::new();
    all.update(bytes(seed, draws));
    all.update(call(seed));
    all.finalize()
        .iter()
        .fold(String::with_capacity(64), |mut hex, b| {
            let _ = write!(hex, "{b:02x}");
            hex
        })
}

/// A uniform draw in (0, 1]: the top 53 bits of the stream, so `log` never sees zero.
#[allow(clippy::cast_precision_loss)] // 53 bits fit an f64 exactly
fn unit(rng: &mut ChaCha8Rng) -> f64 {
    ((rng.next_u64() >> 11) + 1) as f64 / (1_u64 << 53) as f64
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The committed hash every platform must produce.
    const GOLDEN: &str = include_str!("../../../data/determinism/probe.sha256");

    #[test]
    fn the_same_seed_gives_the_same_bytes() {
        assert_eq!(bytes(7, 1_000), bytes(7, 1_000));
    }

    #[test]
    fn another_seed_gives_other_bytes() {
        assert_ne!(bytes(7, 1_000), bytes(8, 1_000));
    }

    #[test]
    fn the_call_has_a_number_for_every_part_of_every_option() {
        let out = call(SEED);
        assert_eq!(out.len(), 4 * 4 * 8);
        assert_ne!(out, call(SEED + 1));
        let (numbers, _) = out.as_chunks::<8>();
        let gained: Vec<f64> = numbers.iter().map(|b| f64::from_le_bytes(*b)).collect();
        assert!(gained[4 * 3 + 2].abs() > 1e-3, "{gained:?}");
    }

    #[test]
    fn each_draw_writes_three_numbers() {
        assert_eq!(bytes(7, 10).len(), 10 * 3 * 8);
    }

    #[test]
    fn every_number_is_finite() {
        let out = bytes(SEED, DRAWS);
        let (numbers, rest) = out.as_chunks::<8>();
        assert_eq!(rest, &[] as &[u8]);
        for chunk in numbers {
            let x = f64::from_le_bytes(*chunk);
            assert!(x.is_finite(), "{x}");
        }
    }

    #[test]
    fn the_hash_is_sha256_of_the_bytes_in_hex() {
        let h = hash(7, 10);
        assert_eq!(h.len(), 64, "{h}");
        assert!(
            h.bytes()
                .all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase()),
            "{h}"
        );
        assert_ne!(hash(7, 10), hash(8, 10));
    }

    #[test]
    fn the_probe_matches_the_committed_hash() {
        assert_eq!(
            hash(SEED, DRAWS),
            GOLDEN.trim(),
            "data/determinism/probe.sha256"
        );
    }
}
