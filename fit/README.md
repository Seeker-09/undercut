# undercut-fit

The Python half of Undercut: pulls public timing data (FastF1, OpenF1), checks and hashes each
snapshot, fits the model and writes the one parameter file the Rust engine reads. Run from the
repo root with `cargo xtask check`, or here with `uv run pytest`.
