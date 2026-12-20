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

**Prediction vs result.** Step 4 measures how the answer settles as futures grow.
