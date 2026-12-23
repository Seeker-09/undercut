//! Seeded chance. Every random number comes from one `ChaCha8` stream per future, drawn in a fixed
//! order before any car moves, so two options are judged on the very same luck.

use rand_chacha::ChaCha8Rng;
use rand_chacha::rand_core::{Rng, SeedableRng};

/// A stream of draws.
#[derive(Debug, Clone)]
pub struct Chance {
    rng: ChaCha8Rng,
    spare: Option<f64>,
}

impl Chance {
    /// Opens stream number `stream` of `seed`; streams of one seed never overlap.
    #[must_use]
    pub fn new(seed: u64, stream: u64) -> Self {
        let mut rng = ChaCha8Rng::seed_from_u64(seed);
        rng.set_stream(stream);
        Self { rng, spare: None }
    }

    /// A uniform draw in (0, 1]: the top 53 bits, so a logarithm never sees zero.
    #[allow(clippy::cast_precision_loss)] // 53 bits fit an f64 exactly
    pub fn unit(&mut self) -> f64 {
        ((self.rng.next_u64() >> 11) + 1) as f64 / (1_u64 << 53) as f64
    }

    /// A draw from the standard normal, by Box and Muller's method: two at a time, one kept.
    pub fn normal(&mut self) -> f64 {
        if let Some(z) = self.spare.take() {
            return z;
        }
        let radius = (-2.0 * libm::log(self.unit())).sqrt();
        let (sin, cos) = libm::sincos(core::f64::consts::TAU * self.unit());
        self.spare = Some(radius * sin);
        radius * cos
    }

    /// A wait with this mean, when the thing waited for is as likely at any moment.
    pub fn wait(&mut self, mean: f64) -> f64 {
        -mean * libm::log(self.unit())
    }
}

/// `1 / (1 + exp(-x))`.
#[must_use]
pub fn logistic(x: f64) -> f64 {
    1.0 / (1.0 + libm::exp(-x))
}

/// Whether a thing with log-odds `x` happens on the uniform draw `u`. Sure things skip the
/// exponential, which nearly every lap of every car is.
#[must_use]
pub fn happens(u: f64, x: f64) -> bool {
    if x < -12.0 {
        return false;
    }
    u <= logistic(x)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_stream_repeats_and_another_differs() {
        let draw = |seed, stream| {
            let mut c = Chance::new(seed, stream);
            [c.unit(), c.normal(), c.normal(), c.wait(3.0)]
        };
        assert_eq!(draw(1, 2).map(f64::to_bits), draw(1, 2).map(f64::to_bits));
        assert_ne!(draw(1, 2).map(f64::to_bits), draw(1, 3).map(f64::to_bits));
        assert_ne!(draw(1, 2).map(f64::to_bits), draw(2, 2).map(f64::to_bits));
    }

    #[test]
    fn draws_have_the_shape_they_claim() {
        let mut c = Chance::new(9, 0);
        let n = 200_000;
        let normals: Vec<f64> = (0..n).map(|_| c.normal()).collect();
        let mean = normals.iter().sum::<f64>() / f64::from(n);
        let square = normals.iter().map(|z| z * z).sum::<f64>() / f64::from(n);
        assert!(
            mean.abs() < 0.01 && (square - 1.0).abs() < 0.015,
            "{mean} {square}"
        );
        let waits = (0..n).map(|_| c.wait(4.0)).sum::<f64>() / f64::from(n);
        assert!((waits - 4.0).abs() < 0.05, "{waits}");
    }

    #[test]
    fn odds_are_odds() {
        let mut c = Chance::new(3, 0);
        let hits = (0..100_000).filter(|_| happens(c.unit(), -1.0)).count();
        assert!((26_400..27_400).contains(&hits), "{hits}: one in 3.72");
        assert!(!happens(1e-9, -12.1));
        assert!(happens(1.0, 40.0));
    }
}
