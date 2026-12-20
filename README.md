# Undercut

**A race strategy engine that replays every Formula 1 pit call since 2023, finds the better calls
teams missed, and makes its own calls live, scored in public.**

Not a dashboard. For each pit and tyre decision, Undercut re-runs the rest of the race thousands of
times for every option the team had at that moment (pit now, pit in two laps, another tyre, stay
out), using only what was known on that lap. Where the real call was worse than the best option by
more than the engine's margin of error, it reports a gap: what it cost in points, and how sure it is.
When it can't tell, it says so.

From the 2027 season opener it makes forecasts live during races (pit windows, whether an undercut
works, the finishing order), timestamped before the outcome and published, misses included.

> Status: being built. Stage 1 (one race, proven and showable) is under way.

## What's inside

- A deterministic Rust simulation engine: the same inputs and seed give the same answer on any
  machine, so any call replays exactly.
- Python model fitting on public timing data (FastF1, OpenF1).
- A backtest that scores the engine against real races, and a gap finder built on it.

## Run it

Needs Rust (`rustup`; the pinned toolchain installs itself) and [uv](https://docs.astral.sh/uv/).

```bash
cargo xtask check                          # every check, as CI and the pre-push hook run it
cargo run -q -p undercut-cli -- determinism  # the determinism probe's hash
```

CI runs the probe on Linux, Windows and macOS ARM and fails unless all three print the hash in
`data/determinism/probe.sha256`: the same inputs and seed give the same answer on any machine.

## Data and trademarks

Built on public timing data for personal, non-commercial use. Unofficial; not associated with
Formula 1 or any team.

## License

Dual-licensed under MIT or Apache-2.0, at your option.
