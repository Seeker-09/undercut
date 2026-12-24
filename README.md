# Undercut

**A Formula 1 strategy engine that asks of any pit call: was it wrong, given what the team knew on
that lap? [See it judge Ferrari's most argued-over call of 2026.](https://seeker-09.github.io/undercut/)**

On lap 12 in Melbourne, Leclerc led, a virtual safety car made pit stops cheap, Mercedes stopped and
Ferrari did not. Undercut rebuilds the race as it stood three seconds before the pit entry, plays the
rest of it out thousands of times for every option, and answers: **too close to call**.

It says "can't tell" when it can't tell. In that race it judged 52 calls and named one that did cost
points: Lindblad staying out on lap 33. (Its first version named six. Its error bars were too small; the
[decision log](docs/decision-log.md) says how that was found and what now stops it.)

```bash
docker run --rm $(docker build -q https://github.com/Seeker-09/undercut.git)
```

That one command pulls the race's public timing data, checks its hashes, plays every call out again
and compares the result with the page, byte for byte. (Without Docker: *Run it*, below.)

## Why it might interest you

- **No hindsight.** A call is judged only on what was known before it. Property tests rewrite the
  future of made-up races and check that no answer moves.
- **It is scored.** Parameters for each race are fitted only on races before it, and the
  [backtest](docs/reports/backtest.md) foretells 20 races of 2026: 0.11 places a car better than a
  simple guess from past races (90% range 0.05 to 0.17). It also prints where the engine is no better:
  Pirelli's published window is as good at foretelling the first stop.
- **Its error bars are tested too.** Its nine in ten ranges on tyres, checked against what later
  laps said in 73 races (and allowing for their own doubt), held 92% of the time. The page is not
  published if that falls short.
- **Rivals answer.** Every car in a simulated future makes its own pit calls, safety cars come out at
  each track's own rate, and all options meet the same luck, so their difference is the call's.
- **Fast enough for a pit wall.** 40,960 race futures for one call, in under two seconds on four cores.
- **The same bytes everywhere.** The same inputs and seed give the same answer on Linux, Windows and
  macOS ARM; CI compares the hashes.

## How it fits together

| part | what it does |
|---|---|
| [`crates/engine`](crates/engine) | the race state, what a race so far says of pace, the simulator, the decision and the gap finder. Rust, no I/O, no dependency on the platform's maths |
| [`crates/cli`](crates/cli) | the command line: `call`, `gaps`, `explore`, `forecast`, `beliefs`, `speed` |
| [`fit/`](fit) | Python: pulls and checks the data, fits the parameters, runs the backtest |
| [`data/`](data) | hashes of every table used, season rules and fitted parameters; never the raw data |
| [`site/`](site) | the page, plain HTML, CSS and JavaScript, reading what the engine printed |
| [`docs/`](docs) | the [design](docs/design.md), [how each step works and why](docs/learn/README.md), the [decision log](docs/decision-log.md) |

## Run it

Needs Rust (`rustup`; the pinned toolchain installs itself) and [uv](https://docs.astral.sh/uv/).

```bash
uv --directory fit run python -m undercut_fit replay    # pull Melbourne 2026 and reproduce the page
cargo run --release -p undercut-cli -- call data/cache/races/2026-01.json --car 16 --lap 12
cargo run --release -p undercut-cli -- gaps data/cache/races/2026-01.json
cargo xtask check                                       # every check, as CI and the pre-push hook run it
```

## What it leaves out

Wet races (it declines), team orders, damage, and what engineers know that timing data does not show.
Next: the whole 2026 season, then live calls from the 2027 opener, published before they play out.

## Data and trademarks

Built on public timing data from [OpenF1](https://openf1.org) and
[Jolpica](https://github.com/jolpica/jolpica-f1) (both CC BY-NC-SA 4.0), for personal, non-commercial
use; the raw data is not in this repository, and `site/data/` and `data/params/`, worked out from it,
carry the same licence. Unofficial; not associated with
Formula 1 or any team.

## License

The code is dual-licensed under MIT or Apache-2.0, at your option.
