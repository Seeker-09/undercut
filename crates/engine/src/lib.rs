//! Undercut's race strategy engine: race state, the Monte Carlo over race futures and the gap
//! finder. Pure computation, no I/O: the same inputs and seed give the same bytes on every
//! platform (`CLAUDE.md` *Deterministic*), which the determinism probe ([`probe`]) proves.

pub mod chance;
pub mod decide;
pub mod gaps;
pub mod pace;
pub mod params;
pub mod plan;
pub mod probe;
pub mod race;
pub mod sample;
pub mod seen;
pub mod sim;
pub mod state;
