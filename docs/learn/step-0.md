# Step 0: how a call is judged, and why the answer must never wobble

## The strategy idea

A pit wall has one lap to answer one question: in now, or stay out? Nobody can work that out on
paper, because the answer depends on things nobody knows yet: will there be a safety car, will the
car behind answer, will the wheel gun jam. So strategists **play the rest of the race out**, over
and over, once for each option, and count which option ends best on average. This is a *Monte Carlo
simulation*: many random futures, one average.

**From the driver's seat: Abu Dhabi 2021.** Hamilton leads by over ten seconds with a few laps left,
on old hard tyres. A crash brings out the safety car. If Mercedes calls him in and Red Bull leaves
Verstappen out, Hamilton gives away the lead of the race and the title. If he stays out and
Verstappen pits, Verstappen restarts right behind him on fresh softs. Mercedes left him out. He lost
on the last lap. Was that a bad *call* or bad *luck*? You can only say by going back to that moment,
knowing only what was known, and playing out both options. That is all Undercut does.

## Your prediction

How many futures does a call need before its answer stops moving? A hundred? Ten thousand? A
million? Write your number and why in `docs/notes/step-0.md`, then look at
[step 4](step-4.md#how-many-futures-are-enough), where it is measured.

## How the code does it

- `crates/engine/src/probe.rs` is the **determinism probe**. It runs the engine's arithmetic a
  hundred thousand times, judges one call of a made-up race, and hashes every byte of the answers.
- The hash is committed in `data/determinism/probe.sha256`. On every push GitHub's machines (Linux,
  Windows and a Mac with an ARM chip) each run it and must print the same 64 characters.
- `crates/engine/clippy.toml` bans what makes two machines disagree: the standard library's `exp`,
  `ln` and `sin` (each system ships its own), hash maps (random order), the clock, and threads.
- `cargo xtask check` is the *gate*: format, lints, tests in both languages and the probe. A push
  that fails it does not leave the machine.

## Why it was built this way

If the same question gave 0.4 points today and 0.6 tomorrow, nobody could tell a changed model from
a changed mind. With exact replay, any difference has a cause you can find.

Turned down: the standard library's maths (differs by system), Rust's default random generator
(may change between versions), and saying "close enough" with a tolerance (a tolerance hides bugs).

## Questions an interviewer would ask

<details><summary>Computers are deterministic. Why would two of them give different answers?</summary>

Four usual reasons. Functions like `exp` are approximations, and each operating system's library
rounds the last digit its own way. A compiler may fuse `a * b + c` into one step that rounds once
instead of twice. Adding numbers in a different order rounds differently, which is what happens when
threads finish in a different order. And hash maps deliberately shuffle their order each run. One
last-digit difference early in a race flips one overtake, and then the whole future is another one.
</details>

<details><summary>It is random and always the same. How can both be true?</summary>

The random numbers come from a generator (ChaCha8) that turns a starting number, the *seed*, into a
long stream that looks random but is fixed by the seed. Same seed, same stream, same futures. Another
seed gives another sample, which is how to check that an answer does not hang on lucky numbers.
</details>

<details><summary>Why Rust for the engine and Python for the fitting?</summary>

A call plays about 40,000 races (10,000 for each of four options) and must be back in a second or
two, so the engine needs a fast compiled language. Rust also has strict checks and no hidden pauses.
The fitting runs once per race, where Python's numerical libraries matter more than speed. One plain
text file per race passes between them, so each half can be tested alone.
</details>
