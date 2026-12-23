# Stage 1: one race, proven and showable

Plan for: release RC1 of milestone "Portfolio" (steps 0-7 and "Review and investigate RC1").
Decided by: the brainstorm https://claude.ai/artifact/DW9xQRTDWP7UTQMjJ9MAry (archived in dev-setup
`archive/artifacts/f1-portfolio-project-a-race-strategy-gap-finder--DW9xQRTDWP7UTQMjJ9MAry/`),
`docs/design.md` for the whole.

## Done means

One 2026 race with a famous strategy fight, on a deliberately small model (fuel, tyre wear with a
cliff, pit loss, safety car odds; hidden-factor estimators off), shows its gaps on a hosted page
and in a two-minute video. A recruiter gets it in two minutes; a reviewer clones and runs it with
one Docker command. Proven by: the backtest's error report on held-out races, the determinism hash
matching on Linux, Windows and macOS ARM, and a no-leakage test.

## Approach, in build order

Every step runs the learning loop in `CLAUDE.md` (lesson, the owner's prediction, test first, the
owner explains it back, decision log).

0. **The field's toolbox and practice** (built 2026-12-20) (`/new-stack` for motorsport strategy modelling): survey
   the tools (FastF1, OpenF1, TUM race-simulation, Monte Carlo and survival-model libraries in Rust
   and Python), pin the best, write the field's practice with sources, set up the repo's gate
   (fmt, clippy, tests, Python tests, pre-push hook) and CI with the three-OS hash check.
1. **Pull every race since 2023** (OpenF1 historical, free, 30 requests a minute, plus Jolpica's
   official results; FastF1 was the plan, but F1's own archive has needed an F1 TV login since October
   2026: pull once, cache outside git). Each pull gets a snapshot hash plus schema and data-quality checks,
   because both sources correct data after the fact. Practice, sprint and qualifying included.
2. **Race state at any lap**, each decision taken at the last moment the team could still call the
   stop before pit entry. After 1.
3. **The small model**: fuel, tyre wear with a cliff, pit loss per track, safety car odds per
   track. No data from the race being judged; tracks with few races borrow from similar ones. One
   parameter file shared with the engine. After 1.
4. **The Rust engine**: closed-loop futures (the team keeps deciding, e.g. pits if a safety car
   comes), rivals react, options compared on the same random draws, a time budget per decision
   benchmarked in CI, determinism by output hashes on Linux, Windows and macOS ARM. Property tests:
   positions are always a reordering of the field; no lap beats what physics allows. After 2 and 3.
5. **The backtest**, with its leftover-error report (a pattern in the error points at a missing
   factor). After 4.
6. **The gap finder**: a missed window counts once as one decision episode, false gaps from chance
   are controlled and counted, verdicts in expected points. After 4 and 5.
7. **Showable**: a hosted page and a two-minute video of one race's gaps, a README whose first lines
   sell it, a one-command Docker run. After 6.

Then **Review and investigate RC1** (a fresh thread): review what was built, investigate how it
could go further, re-read Stage 2's plan and write `docs/design/stage-2.md`.

## Decisions

- Rust engine, direct-and-explain, live mode, public from day one (the owner, 2026-12-19: "your
  picks are good").
- The smallest first version is one 2026 race on a small model; every further factor is added only
  when the backtest shows it improves predictions (plan, 2026-12-19).
- 2026 is the main fitting data; older seasons are a weighted prior for rule-stable things (the
  owner, 2026-12-19).

## Risks

- **Data corrections after the fact** shift results: caught by snapshot hashes (step 1).
- **Leakage** makes the backtest look better than it is: the no-leakage test (step 3).
- **Wear fitted only from tyres that survived** (long stints come from cars whose tyres held):
  wear against push level, stint length as a survival model, a flag on what-ifs longer than any
  stint seen.
- **The small model is too small to find real gaps**: the leftover-error report says so plainly,
  and the page says "can't tell" rather than invent one.
- **Time**: Crew Idle stays the owner's main build lane; Stage 2 is the stage with a deadline.

## Out of scope

Live mode, the rules for older eras, the hidden-factor estimators, the AI race engineer and the
pit wall screen: Stages 2 and 3.
