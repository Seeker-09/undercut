# undercut-fit

The Python half of Undercut: pulls public timing data (OpenF1, with Jolpica's
official results as the second opinion), checks and hashes each snapshot, fits the model, writes the
one parameter file a race the Rust engine reads, and scores the engine (the backtest). Run from the
repo root with `cargo xtask check`, or here with `uv run pytest`.
