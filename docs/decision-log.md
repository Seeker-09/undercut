# Decision log

One entry per build step: the strategy idea it taught, the owner's prediction and why, what was
chosen and turned down, what surprised us, and how the prediction compared with the result.

## Step 0: the toolbox, the gate and the determinism check (2026-12-20)

**The strategy idea.** A pit wall's call ("box" or "stay out") comes from running the rest of the
race thousands of times for each option and counting which ends with the most points. To judge a
call afterwards (Abu Dhabi 2021: Mercedes kept Hamilton out under the late safety car, Red Bull
pitted Verstappen for softs) the simulation is replayed with exactly what the team knew, so it must
give the same answer every time, on every machine; otherwise a bad call, bad luck and a flaky tool
look alike.

**The owner's prediction.** Asked 2026-12-20: how many simulated futures a live call needs before
its answer stops changing. _Awaiting the owner's answer; measured in step 4._ For comparison later:
the academic baseline is 10,000 races per simulation, judged by convergence across batches
(Heilmeier et al. 2020); teams quote billions per weekend across every scenario (Red Bull, 2024).

**Chosen.**
- The gate is a Rust `xtask` (`cargo xtask check`), the same on Linux, Windows and macOS, that also
  writes the pre-push hook; Python is a uv project in `fit/` with pytest, ruff and mypy `--strict`.
- Determinism is proven by a probe: a seeded ChaCha8 stream through the maths the engine is built
  from (normal draws, exp, log, pow, a running sum), hashed with SHA-256. Its hash is committed;
  CI compares it on Linux x86-64, Windows x86-64 and macOS ARM, and the gate compares a release
  build with it, so optimisation can't change a byte either.
- The engine may not call std's float functions, `mul_add`, hash maps, the clock or threads
  (`crates/engine/clippy.toml`): each is a way two machines or two runs disagree.
- Python's first code is the snapshot hash (step 1 hashes every pull, since the sources correct data
  after a race).

**Turned down.**
- `rand_distr` and `StdRng`: not portable across platforms or releases. rand_pcg and rand_xoshiro:
  ChaCha8 has streams, one per source of chance, which comparing options on the same draws needs.
- clap for the command line: one command so far; hand-parsed until the commands grow.
- PyMC, lifelines, proptest, criterion now: picked in the toolbox survey, added with the step that
  first uses them, so the gate does not install what nothing runs.

**What surprised us.** Release and debug builds print the same hash (Linux, 2026-12-20): Rust never fuses `a * b + c`
on its own, so only an explicit `mul_add` could split them, and the engine refuses it.

**Prediction vs result.** Measured in step 4 (the table in `docs/learn/step-4.md`); the prediction is still
the owner's to make before opening it.

Steps 1 to 7 were built straight through (2026-12-23) on the owner's word, so their predictions are asked in
`docs/learn/step-N.md`, above each answer, and are written here as the owner makes them.

## Step 1: every race since 2023 (2026-12-23)

**Chosen.** OpenF1 for timing, Jolpica for the official results and as a check on it. Every table is hashed;
what the sources got wrong is repaired by rule and listed in `docs/reports/data-quality.md`.

**Turned down.** FastF1, the survey's pick: F1's own archive, which it reads, has needed an F1 TV login since
October 2026. Car telemetry and positions: large, and nothing in the small model reads them. Miami 2025, which
has no lap 1 start times.

**What surprised us.** Only 26 of 93 races had nothing wrong. 226 stops are missing from the pit table. In the
race the page is about, 18 stops were timed at the wrong moment, by up to a minute, and each race's own middle
value hid it. The review found it; every circuit's pit lane is now measured across seasons and each stop
checked against it.

## Step 2: the race at any moment (2026-12-23)

**Chosen.** Everything is asked by the clock, never by lap number: the last moment to call a stop is three
seconds before the pit entry. Tests rewrite the future of made-up races and check that nothing moves.

**What surprised us.** A property test found the state reading a line crossing from the future, for a car that
broke down a lap ahead of the leader. The review found the same moment set wrong for cars that stay out: they
pass the pit entry at racing speed, not at the pit lane's limit.

## Step 3: the small model (2026-12-23)

**Chosen.** One regression over clean laps (trend, compound, wear), pooled across tracks; stop costs, cautions,
breakdowns, passing and teams' stopping habits measured apart. All races before the 2026 rules share one unknown
step, and the three tyres share part of their doubt about wear.

**Turned down.** A neural network (too few races, no reasons given). A car drifting faster or slower through a
race (0.001 places better, so out). Counting laps in the race itself for less (no clear gain): **wrong, and
corrected on 2026-12-24, below**.

**What surprised us.** With old races treated as independent, real wear on the hards landed 4.5 error bars away.

## Step 4: the engine (2026-12-23)

**Chosen.** Closed-loop futures with every team deciding; one set of luck shared by all options; 64 blocks, each
drawing its own version of what is unknown, so doubt and luck are told apart; 10,240 futures of each option.

**Turned down.** Fixed rivals (an undercut would always work). A 3D or physical car model (stage 4).

**What surprised us.** Three wrong answers that looked confident, each found by asking about a race we knew: the
field bunched up the instant a safety car came out; teams waited ten laps for cautions that rarely come; and a
car stopping behind the safety car came out in front of the queue.

## Step 5: the backtest (2026-12-23)

**Chosen.** Each 2026 race foretold with parameters from the races before it, scored as odds (CRPS and Brier),
against simple guesses and Pirelli's window, with ranges from redrawing whole races.

**What surprised us.** The engine is no better than Pirelli's published window at foretelling first stops, and
teams stop inside that window only a third of the time.

## Step 6: the gap finder (2026-12-23)

**Chosen.** One question a stint and one a stop; the best option measured again on fresh futures; the false
discovery rate held at 10%; nothing named that rests on tyres lasting longer than teams have run them, or that is
worth under half a point (a tenth at first; raised when the engine was certain of a gap of 0.2); how long the team had to decide printed beside each.

**Turned down.** Naming Verstappen's lap 41 stop, the largest number in the race: it needs 40-lap mediums.

**What surprised us.** The race we picked for Ferrari's blunder seemed to show eight seconds of one, on
lap 18, and only just, with clearer missed chances in the midfield on lap 33. (**Corrected on 2026-12-24,
below**: only Lindblad's stands.) And a check against news reports showed the pit lane had been closed on lap 19, which the
engine had not known.

## Step 7: showing it (2026-12-23)

**Chosen.** A static page with no build step and no dependencies, headlined by the finding; its prose tested
against its data; one Docker command that reproduces it byte for byte; a video cut from the page by a script.

**Turned down.** A web framework and a chart library: three files need neither. Lap times on the chart: positions
tell the story without republishing timing data.

## Correction: five of the six missed chances were not findings (2026-12-24)

The page named six missed chances in Melbourne, Leclerc's lap 18 among them. An audit asked whether they held, and
five did not. One stands: Lindblad staying out on lap 33.

**What was wrong.**
- *A plan that outlived its reason.* In futures where a red flag gave everyone new tyres, a car told to stop on lap 25
  "as it did" stopped again anyway. That made the real call look worse, by less than a tenth of a point, which was
  enough to carry lap 18 over the line. A planned stop is now dropped once the tyres have changed.
- *Error bars too small.* Every lap in a race counted as independent evidence about its tyres. Neighbouring laps share a
  driver, traffic and a track. The nine in ten ranges behind every finding held 58% of the time.

**Chosen.**
- Each of a race's own laps counts for a share of itself (`learning`, 0.06 for 2025 and 2026), chosen by log score on
  earlier races only. The ranges now hold 92% of the time over 73 races, 88% in 2026.
- They are checked against the laps run *after* the belief, never against the whole race: the first version of the check
  did that, marked the belief partly against itself, and looked 4 points better than it was.
- A gap is named only if it also holds when asked three more times, on other futures, with the race's laps believed half as
  much, as much and twice as much.

**What stops it happening again.** The backtest prints how often the ranges hold, and the gate refuses the page if they
clearly fall short of nine in ten. The page and the backtest are stamped with the engine, parameters and data code they came
from, and the gate refuses either once those change. Every sentence that names, counts or clears a call is tested
against the data, the video's script included.

**The exception to "every factor earns its place in the backtest".** The share makes the forecast of finishing places 0.020
places *worse* (−0.003 to 0.042). It stays, because what it earns is true ranges, and a missed chance rests on a range.
Dropping it in step 3 for "no clear gain" was scoring the wrong thing.

**Turned down.** Raising the half point bar instead: that hides the fault in one race and leaves it in the next. Giving
laps a correlation in time (an AR(1) error): closer to the truth, but one more thing to fit for each car, and one share
already makes the ranges true.

**What surprised us.** Everything was reproducible to the byte and every test passed. Nothing in the project asked "how often are you
wrong when you say you are sure?" about the one number the headline rested on.
