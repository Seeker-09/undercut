# Undercut: design

A race strategy engine for Formula 1 on public data. It replays every race since 2023, works out
the best pit and tyre call each team could have made from what it knew on that lap, reports where
a real call was worse than the best option by more than the engine's margin of error (a **gap**),
and from the 2027 season opener makes its own calls live, timestamped and scored in public. It is
the owner's portfolio for a race strategy or race support software job, and how they learn F1
strategy. Decided by the brainstorm "F1 portfolio project: a race strategy gap finder"
(https://claude.ai/artifact/DW9xQRTDWP7UTQMjJ9MAry, archived in dev-setup
`archive/artifacts/f1-portfolio-project-a-race-strategy-gap-finder--DW9xQRTDWP7UTQMjJ9MAry/`),
after three review rounds, all four questions answered 2026-12-19.

## Goals

- **Finds gaps, not pictures.** Every output is a checkable claim: what should have happened, how
  sure, and what the difference cost in points.
- **Decision time, not hindsight.** Only what was known on that lap; a later safety car makes a
  call unlucky, not wrong. Each track's safety car odds, known before the race, do count.
- **Says "can't tell"** when a gap is inside the noise.
- **A public, scored track record** from the 2027 opener: forecasts that always get an answer (pit
  windows, whether an undercut works, the finishing order), proper scoring rules, compared with
  baselines including Pirelli's pre-race strategy, each call third-party timestamped
  (OpenTimestamps) and stamped with model version, data hash, engine commit and seed.
- **Five things that make it the owner's** (vs RaceWatch, the TUM race-simulation, PITWALL):
  agent-first (every question is a command; the AI engineer quotes only the engine), exact replay
  of any call, the public ledger, the hidden-factor toggle that shows when a verdict rests on a
  guess, and adapting to the 2027 rule reset in public.
- **Teaches the owner strategy**: each step opens with its strategy idea from the driver's seat.
- **Quick, evenly so, thrifty and hard to stop.** The moments someone waits on, each at its largest
  size and on its slowest machine; the numbers come in Stage 2, with a command that prints each:
  - the page's first visit, and a tap on it: every race it will hold, on a mid-range phone on slow 4G;
  - a live call: a whole race still to run and a full grid, on four small shared cores;
  - a lap's data arriving to its forecast on the page, through a whole race, the slowest lap included.
- **Loses no forecast on race day**: the feed stops, sends a lap twice or late, the service restarts in
  mid race, the ledger's timestamp server does not answer. Each is broken on purpose before the opener,
  and what was not forecast in time is shown as missed, never filled in afterwards.

## Architecture

| Part | Built in |
|---|---|
| Engine: race state, Monte Carlo, gap finder (`crates/engine`) | Rust, deterministic, no I/O |
| Data pull and model fitting (`fit/`) | Python: OpenF1, checked against Jolpica's official results |
| One shared parameter file | written by `fit/`, read by the engine, tested on both sides |
| Python bindings (Stage 3) | PyO3 |
| Live service (Stage 2) | Rust, reads OpenF1 live (sponsor tier, EUR 9.90/month, ~3 s delay) |
| Pit wall screen (Stage 3) | TypeScript web page |
| AI race engineer (Stage 3) | Claude with the engine as its tools, plus a number checker |

Everything that makes a claim goes through the one engine, so the gap finder, the AI engineer and
the live calls never disagree.

**The engine's method:** closed-loop futures (the team keeps deciding inside each simulated future,
e.g. pits under a safety car), fitted rival responses (cover, split, stay out), options compared on
common random numbers, a missed window counted once as one decision episode, false-discovery
control across hundreds of decisions, no leakage (models fitted only on data before the decision),
hierarchical pooling so tracks with few races borrow from similar ones, verdicts in expected points
(team and championship; some by the chance of beating a named rival or scoring at all).

**What moves a lap time** (each a separate effect; a factor goes in only when the backtest improves):
fuel load, track evolution, tyre wear with a cliff and stint length as a survival model, track and
air temperature, car and driver base pace (practice long runs), traffic and dirty air, blue flags,
pit lane loss and pit box position, safety car / virtual safety car / red flag (odds per track, live
race-control signals), weather and rain-forecast limits, retirements, lap-to-lap noise, the
two-compound rule and tyre sets left (published list), penalties, starts and lap 1, overtake mode
(2026+), team orders and split strategies, pit crew stop spread, double stacking, driver skill,
sprint weekends.

**Hidden factors** (each an estimator with an on/off switch; a filter updated every lap, each
future starting from a sampled hidden state): battery energy state and each driver's harvesting
signature (2026+), fuel saving, tyre temperature, damage, setup. The signal is measured before an
estimator is trusted (car data is 3.7 Hz); estimators are scored against team radio clips, knowing
the broadcast picks which clips air (Gemini transcribes, Claude checks; clips never republished).

**Season rules are data**: `data/rules/<season>.toml` with per-event overrides (Qatar 2026's
27-lap tyre cap; Miami 2026's 350/250 kW deployment zones; Monaco's dropped two-stop), the older
eras (DRS before 2026, the fastest-lap point in 2023-24), and 2027: more thermal degradation, a C6
and six dry compounds, two intermediates; 58:42 power split (ICE 420 kW, MGU-K 300 kW, harvest
375 kW, fuel flow +5%); less downforce; 290 km races (Monaco 260); a hard stop time; a switch for
pit lane closure under a virtual safety car. 2026 is the main fitting data for 2027; older seasons
are a weighted prior only for rule-stable things (pit loss, safety car odds).

## Stages (milestone "Portfolio")

| Release | Stage | Design note |
|---|---|---|
| RC1 | One race, proven and showable (steps 0-7) | `docs/design/stage-1.md` |
| RC2 | Live by the 2027 season opener (steps 8-11) | written at RC1's review |
| RC3 | Depth and the AI race engineer (steps 12-16) | written at RC2's review |
| RC4 | The owner's own lap simulation (steps 17-19) | written at RC3's review |

Every stage ends with a fresh "Review and investigate" thread: it reviews what was built,
investigates how it could go further, and re-reads the next stage's plan before it starts.

## Key decisions

- Rust engine; direct-and-explain; live mode; public from day one (the owner, 2026-12-19:
  "your picks are good"). Decision in the `undercut` todo project.
- A standalone public repo, not a folder in forge (forge is private).
- Working name "Undercut" (PITWALL is taken).
- Dual MIT / Apache-2.0 license (builder's call).

## Out of scope

- A full vehicle-dynamics or driver-in-the-loop sim (O5): team secrets make it guesswork.
- The 2026 energy gap finder (O3) waits for Stage 3's verdict on whether speed traces carry the signal.
- Anything commercial, team logos or F1 trademarks.

## Design notes

- `docs/design/stage-1.md`: RC1, one race, proven and showable
