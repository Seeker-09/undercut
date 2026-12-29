# Undercut: Claude Code context

> **Cloud session? `Seeker-09/dev-setup` must be attached** (`add_repo` if it is not): its
> `.claude/rules/global.md` loads by itself (attached mid-session, Read it). The owner's global
> rules load from there, not from this repo. The Rust baseline is `dev-setup/stacks/rust.md` and
> the field's practice and toolbox `dev-setup/stacks/motorsport-strategy.md`: read both before
> running anything.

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
   from the driver's seat, with a real race moment as the example (stage 1's are in
   `docs/learn/`).
2. **The owner calls it first.** Ask for their prediction ("softs lose about this much a lap
   here") and why, and write it into the step's entry in `docs/decision-log.md`. This is the one
   question a thread here asks before it builds; the rest of the step runs straight through.
3. **Build it test first**: the test seen failing, then passing.
4. **The owner reads the diff and explains it back** in `docs/notes/<step>.md` in their own words;
   Claude checks it for mistakes and says what was wrong, plainly.
5. **The decision log** (`docs/decision-log.md`) gets what was chosen, what was turned down, what
   surprised us, and how the prediction compared with the result.

**Stage 1 is built ahead of its lessons** (the owner, 2026-12-23: "just build right now, and then save
that stuff for the end", and "I need to know the ins and outs of this app, and it needs to be a
learning material for me"): steps 1 to 7 run without stopping at 1, 2 and 4, and each leaves a lesson
in `docs/learn/<step>.md` as it lands: the strategy idea with a real race, how the code does it, why
it was built so and what was turned down, then the questions an interviewer would ask with the
answers folded. A prediction is asked above the result it would spoil. The owner goes through them
after the build, and `docs/notes/` is still theirs to write. _The tell:_ a step on `main` with no
lesson. Stage 2 goes back to the loop unless the owner says otherwise.

**Threads here start only on the owner's word**, never automatically from a ready todo: each
step needs them present for steps 2 and 4.

## Rules

- **Decision time, not hindsight.** The engine judging a lap reads only what was known before
  that lap's last pit call. A test pins this for every input (no leakage).
- **Deterministic.** The same inputs and seed give the same bytes on Linux, Windows and macOS ARM;
  CI compares output hashes. Never use a hash map's iteration order, the wall clock or thread
  scheduling in a result.
- **Every factor earns its place in the backtest.** A lap-time factor is added only when the
  backtest's error falls with it; the report says by how much. The one exception is a factor that makes
  the engine's ranges true (`learning`): it is judged on how often they hold, printed in the same report.
- **A claim is published only with a check of what it rests on.** The page names a missed chance on the
  strength of a range, so the backtest prints how often such ranges hold on laps the engine had not seen, and
  `test_site.py` refuses the page if they fall short. A new kind of claim (the season page, the live ledger) ships
  with its own check of the number behind it, on data that number never used. _The tell:_ a finding whose only test is
  that it reproduces.
- **Every sentence that names, counts, ranks or clears something is pinned** by `test_site.py` to the data, the
  video's script included. _The tell:_ a sentence on the page or in `video/cut.mjs` no test would fail for.
- **Say "can't tell".** A gap inside the noise is reported as such, never as a finding.
- **Every number the AI race engineer says comes from an engine call**; the checker refuses
  anything else.
- **Data is for personal, non-commercial use** (OpenF1 and Jolpica terms): no team logos or F1
  trademarks in the repo or on the page; the name is "Undercut", never "F1 ...".
- **Season rules are data** (`data/rules/<season>.toml`, per-event overrides), never code paths.
- **The engine's maths is libm and ChaCha8, never std's float functions or `rand_distr`**:
  `crates/engine/clippy.toml` refuses std's `exp`, `ln`, `powf`, `sin`..., `mul_add`, hash maps, the
  clock and thread spawns. Distributions (normal, log-logistic pit times, beta) are written on libm
  with a test vector each. _The tell:_ the CI `same-everywhere` job naming a platform.
- **The committed probe hash changes only with its cause named**: `data/determinism/probe.sha256`
  is what every platform must print; a red `determinism` step means a change moved a float or the
  random stream. Find which, then rewrite the hash in a commit that says why.
- **Raw timing data never enters git** (F1's database rights; OpenF1 and Jolpica data are
  CC BY-NC-SA): pulls are cached under `data/cache/` (ignored); the repo holds hashes, fitted
  parameters and rules.
- **Fit on clean laps, on data from before the decision, and score with proper rules** (Brier or
  log score for events, CRPS for numbers): the field's practice, sourced in
  `dev-setup/stacks/motorsport-strategy.md` *Established practice*.

## Layout (grows as built)

- `crates/engine`: race state, the Monte Carlo, the gap finder (Rust, no I/O)
- `crates/cli`: the command line
- `fit/`: Python: `python -m undercut_fit pull|verify|quality|circuits|races|order|params|backtest|page|replay`
- `data/`: snapshot hashes, rules, each circuit's pit lane (`circuits.toml`), Pirelli's windows and the fitted parameters, never the raw downloads
  (cached outside git)
- `site/`: the public page (plain HTML, CSS, JavaScript). `site/data/` is the command line's output byte
  for byte, written by `undercut_fit page` and stamped with what it was made from (`stamp.py`); its prose is pinned to it by `fit/tests/test_site.py`. `.github/workflows/pages.yml` publishes it
- `video/cut.mjs`: cuts the two-minute video from the page
- `Dockerfile`: the one command that reproduces the page (`replay`). `.github/workflows/replay.yml` runs it
  every Tuesday, and its log says which: a source corrected its data (`pull --year <season> --refresh --accept`,
  then *When the engine or the parameters change*), the same data gave another answer (something the build
  stands on moved: find what before touching the page), the build broke, or a source gave nothing usable (run it again; if its shape changed, fix the reader)
- `docs/`: the design, the stage notes, the lessons (`learn/`), the reports (`reports/`, written by commands), the decision log and the owner's notes

## When the engine or the parameters change

The numbers downstream are stale until these run, in this order (about eight minutes on four cores):
`undercut_fit circuits`, `races` and `quality` (only if a pull or `race.py`, `lane.py`, `export.py`
changed), `undercut_fit params <seasons>` (only if the fitting changed), `undercut_fit backtest`, then
`undercut_fit page`, which writes and stamps everything in `site/data/`. Change nothing in the engine or `fit/` while
they run: they refuse to stamp a moving target. Both rebuild the race files first. `test_site.py` then names every sentence on the page that no longer
holds, and the README's numbers; the README's speed claim, the lessons (3 to 6) and the decision log quote the same numbers and no test reads them.

## The gate

```bash
cargo xtask check   # the gate: Rust format, clippy (pedantic, -D warnings), uv sync, ruff, mypy --strict,
                    # cargo test, pytest, the determinism probe in a release build vs the committed hash
cargo xtask quick   # the format, lint and type steps alone, for between edits
```

Its first run writes the pre-push hook (`.git/hooks/pre-push`, `exec cargo xtask check`; or
`cargo xtask hook`), so every push runs the gate; never push around it. CI
(`.github/workflows/ci.yml`) runs the gate on Linux and the probe on Linux x86-64, Windows x86-64
and macOS ARM, and fails unless all three print the committed hash. The Mac's is a run of its own
(`mac-probe.yml`), started again while GitHub has no Mac free (`.github/mac-probe.sh`), so ci can wait up to
five hours for one. Needs `cargo` (the toolchain `rust-toolchain.toml` names
installs itself) and `uv` on PATH. Python lives in `fit/` (a uv
project, Python 3.13, `fit/uv.lock`); run one test with `uv --directory fit run pytest -k <name>`.
