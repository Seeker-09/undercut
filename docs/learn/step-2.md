# Step 2: what the pit wall could see

## The strategy idea

The last moment to call a stop is not the finish line. It is a few seconds **before the pit entry**,
because the driver has to hear the message and still make the corner. Everything after that moment is
hindsight.

**From the driver's seat: Silverstone 2026, lap 48.** Leclerc leads Hamilton with five laps to go. The
safety car comes out. He reaches the pit entry 76 seconds later, so his wall has under a lap
to see it, weigh it and say "box". They do. He comes back out on fresh tyres with everyone queued
up, still in front, and wins. Had that crash happened a minute and a half later, he would have been past the entry,
with the whole field able to answer before he came round again.

So "what lap was it?" is the wrong question. The right one is "what was on the screen three seconds
before he had to turn in?"

## Your prediction

The race leader is on lap 30. A car near the back, a lap down, is about to pass the pit entry at the
end of *its* lap 29. Which cars' lap 30 times may its pit wall use? Say it aloud, then read on.

<details><summary>The answer</summary>

Any that have already crossed the line at that second, which the leader's may well have. "Same lap"
means nothing: time on the clock is the only thing that separates known from unknown. That is why
the code never compares lap numbers to decide what is known.
</details>

## How the code does it

- `crates/engine/src/state.rs`: `deadline(race, car, lap)` finds the moment. It is when the car
  reached the pit entry, less three seconds for the radio. `at(race, moment)` rebuilds the timing
  screen then: order, gaps, tyres and their age, who has stopped, new sets left, the flags.
- A car that stays out has no pit entry in the data, so its moment is worked out: the lane from the entry
  to the line, driven at racing speed, or 1.3 times slower while the race is slowed. (A car that stops takes about three times as
  long over the same stretch, at the speed limit. Mixing the two up moves the moment by up to 17 seconds at Monaco.)
- **The leakage test** (`a_state_never_reads_what_happened_later`): take a race, scramble everything
  after the moment, and rebuild. If one character of the answer changes, the code peeked. It does
  this on hundreds of made-up races on every run. `decide.rs` holds whole decisions to the same test.
- A car that breaks down is not "retired" the instant it stops. The wall only learns it when the car
  fails to come round, so the state waits 1.8 laps' time before calling it stopped (2.7 if the race was
  slowed or the lap began in the pits, and a red flag's wait doesn't count).

## Why it was built this way

Turned down: rebuilding the race lap by lap, which is simpler and quietly leaks (cars on the same lap
are up to a minute and a half apart). Also turned down: trusting ourselves to be careful. The rule
"never read the future" is easy to say and easy to break, so a test holds it.

**What surprised us.** That test caught a real slip while the engine was being built: a car that broke
down while a lap *ahead* of a slower one had its gap measured to a line crossing that had not
happened yet. No position changed, but the gap on the screen came from the future.

## Questions an interviewer would ask

<details><summary>What is data leakage, and how do you rule it out?</summary>

Using something in a prediction that you could not have known when making it. It makes a model look
brilliant in testing and fail in use. I rule it out in two places: the race state is rebuilt from
timestamps only, tested by scrambling the future; and the parameters for a race are fitted only on
races before it. The engine refuses a parameter file dated on or after the race.
</details>

<details><summary>Judging with hindsight would be more accurate. Why not?</summary>

It would answer a different question. If a safety car comes out two laps after a stop, the stop turned
out badly, but it was not a bad call. A team can improve its calls; it cannot improve its luck. So I
separate them.
</details>

<details><summary>What did the real team know that you don't?</summary>

A lot: tyre temperatures, fuel, damage, the driver's voice, their own simulations. So a gap I report is
"on public information, another call looked better". It is a good question to ask the team, not proof
they were wrong.
</details>
