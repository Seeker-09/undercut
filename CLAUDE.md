# Undercut: Claude Code context

> **Cloud session? `Seeker-09/dev-setup` must be attached** (`add_repo` if it is not): its
> `.claude/rules/global.md` loads by itself (attached mid-session, Read it). The owner's global
> rules load from there, not from this repo. The Rust baseline is `dev-setup/stacks/rust.md`:
> read it before running anything.

## What this is

A race strategy engine for Formula 1, built as a public portfolio project for a race strategy or
race support software job. It replays every race since 2023, works out the best pit and tyre call
each team could have made **from what it knew on that lap** (no hindsight), flags where real calls
left points on the table, and from the 2027 season opener makes its own calls live, timestamped
before they play out and scored all season in a public ledger. The design is `docs/design.md`;
each stage has a note in `docs/design/`.

## How a step runs here (the owner's call, 2026-12-19: direct-and-explain)

This is a **learning project**: the owner is learning F1 strategy by building it, and must be able
to defend every piece in an interview. So every build step, whatever the global rules say about
running end to end, runs this loop:

1. **The strategy lesson first.** Before building, post the strategy idea the step teaches, told
   from the driver's seat, with a real race moment as the example (the table in
   `docs/design.md` *Learning F1 strategy*).
2. **The owner calls it first.** Ask for their prediction ("softs lose about this much a lap
   here") and why, and write it into the step's entry in `docs/decision-log.md`. This is the one
   question a thread here asks before it builds; the rest of the step runs straight through.
3. **Build it test first**: the test seen failing, then passing.
4. **The owner reads the diff and explains it back** in `docs/notes/<step>.md` in their own words;
   Claude checks it for mistakes and says what was wrong, plainly.
5. **The decision log** (`docs/decision-log.md`) gets what was chosen, what was turned down, what
   surprised us, and how the prediction compared with the result.

**Threads here start only on the owner's word**, never automatically from a ready todo: each
step needs them present for steps 2 and 4.

## Rules

- **Decision time, not hindsight.** The engine judging a lap reads only what was known before
  that lap's last pit call. A test pins this for every input (no leakage).
- **Deterministic.** The same inputs and seed give the same bytes on Linux, Windows and macOS ARM;
  CI compares output hashes. Never use a hash map's iteration order, the wall clock or thread
  scheduling in a result.
- **Every factor earns its place in the backtest.** A lap-time factor is added only when the
  backtest's error falls with it; the report says by how much.
- **Say "can't tell".** A gap inside the noise is reported as such, never as a finding.
- **Every number the AI race engineer says comes from an engine call**; the checker refuses
  anything else.
- **Data is for personal, non-commercial use** (OpenF1, FastF1 terms): no team logos or F1
  trademarks in the repo or on the page; the name is "Undercut", never "F1 ...".
- **Season rules are data** (`data/rules/<season>.toml`, per-event overrides), never code paths.

## Layout (grows as built)

- `crates/engine`: race state, the Monte Carlo, the gap finder (Rust, no I/O)
- `crates/cli`: the command line
- `fit/`: Python fitting (FastF1, OpenF1) writing one shared parameter file
- `data/`: snapshot hashes and rules, never the raw downloads (cached outside git)
- `docs/`: the design, the stage notes, the decision log and the owner's notes

## The gate

Set up in RC1's first build step: `cargo fmt --check`, `cargo clippy -D warnings`, `cargo test`,
the Python tests, and the determinism hash check, run by a pre-push hook.
