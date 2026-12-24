# Step 5: is a forecast any good?

## The strategy idea

A good call can lose and a bad call can win. One race proves nothing about a strategist, and one race
proves nothing about an engine. You judge both the same way: over many calls, by the odds they gave,
against somebody simpler.

**From the driver's seat: the whole 2026 season.** Before every race Pirelli publishes a window of laps
for the first stop. Teams have Pirelli's data and far more. So how often do cars actually make their
first stop inside that window?

## Your prediction

Two numbers, before you open this. What share of first stops in 2026 fell inside Pirelli's window? And
who guessed the first stop better, Pirelli before the race, or Undercut after watching 15% of it?

<details><summary>The answer</summary>

**34%.** Two stops in three fall outside. Safety cars, undercuts and traffic move them.

And Undercut does **not** beat Pirelli: its middle guess is 7.4 laps out, the middle of Pirelli's window
6.3. The gap between them could be chance (−2.5 to +0.1 laps), so the fair words are "no better". That is
in the report because leaving it out would be lying by silence.
</details>

## How the code does it

`fit/src/undercut_fit/backtest.py` foretells every 2026 race at five moments (15% to 75% run):

1. **Hold the race out.** The parameters used for Silverstone were fitted only on races before
   Silverstone. The engine refuses parameters that have seen the race it is judging.
2. **Score the odds, not the pick.** The engine gives each car a chance of each finishing place. The
   score is how far those odds sit from the place it took: being sure and wrong costs most, and hedging
   everything costs too. *(The continuous ranked probability score, CRPS, for places; the Brier score for
   yes-or-no questions.)*
3. **Compare with simple guesses.** "Nothing changes from here", and "cars move as cars in this position
   moved in past races". The second is hard to beat: this sport is mostly settled by the order.
4. **Is the win real?** Redraw the 20 races with repeats a few thousand times and look at how the gain
   moves. *(A bootstrap.)* Whole races are redrawn, not cars, because cars in one race share its luck.

| | places out (lower is better) |
|---|---|
| Undercut | 1.52 |
| moves as in past races | 1.63 |
| the order holds | 2.18 |

The gain over past races is 0.11 places, somewhere from 0.05 to 0.17. Small, and real.

**What each part earns.** Take one part out, run it all again, and see how much worse it gets:

| without | worse by, in places | does its range clear zero? |
|---|---|---|
| what the race so far shows of pace | 0.074 | yes |
| breakdowns | 0.045 | no |
| tyre wear | 0.038 | yes |
| how hard passing is | 0.024 | yes |
| teams' habits | 0.013 | no |
| safety cars | −0.002 | no |

*(An ablation study.)* The three that don't clear zero stay for a stated reason: they hardly move where cars are expected to
finish, but they decide what a stop costs, or whether a car is there at the end, and twenty races are few.

**One part makes this table worse, and stays.** Counting each lap for a share of itself (step 3) costs 0.020 places, a
range that just reaches zero. If finishing order were the only test we would throw it out, and we once did. But it is what makes the
engine's *ranges* true: they hold 92% of the time with it and 58% without. **Score the thing you claim.** This table scores where
cars finish; a missed chance rests on a range.

## Why it was built this way

- **When it says 70%, does it happen 70% of the time?** *(Calibration.)* Mostly. Cars given a 15% chance of
  points got them 15% of the time. The hopeless ones still come in too often, 5% of the time when it said 2%, probably because it
  knows nothing of the chaos it has not modelled. And it is a little kind to the middle: told 54%, 45% scored.
- **Turned down: scoring the finishing order it thinks most likely.** That throws away how sure it was, and a
  forecast that is never unsure is no use to a pit wall.

**What surprised us.** At first the engine waited about ten laps too long to stop. Its teams were hoping for a
cheap stop under a safety car, and the code had made safety cars look far too likely: it took the share of
laps spent *under* one as a fresh chance *each* lap. One wrong probability, and every simulated team
gambled. The backtest found it, because first stops came out late at almost every track.

The first version of the table above was wrong too. To take out "what the race so far shows", we told the engine that
laps are wildly noisy, so it would not learn from them. It then *simulated* wildly noisy laps as well, and the test
measured both. Now it is told to learn nothing and nothing else changes. Taking one thing out means one thing.

## Questions an interviewer would ask

<details><summary>How do you know your model is not overfitted?</summary>

Every race is scored with parameters fitted on earlier races only, so it never sees what it is tested on. I
did try variants on the same 20 races, though, and picking the best of several on one season is a mild form of
the same mistake. The clean test is live calls in 2027, published before they play out.
</details>

<details><summary>Why is beating "the order holds" not impressive?</summary>

Because anyone can. By half distance most cars finish near where they are. The baseline worth beating knows how
much cars usually move from each position at each stage. The engine beats that by 0.11 of a place.
</details>

<details><summary>What is a proper scoring rule?</summary>

One you cannot game: your best expected score comes from saying the odds you truly believe. "How often was the
top pick right" is not proper, for it rewards pretending to be certain.
</details>

<details><summary>Where is it weakest?</summary>

First stops (no better than Pirelli), the longest shots, and tyres past 40 laps, where hardly any data exists. The
leftover table also shows whole races where every car ran quicker than expected, such as Madrid by 0.4 of a
second a lap. That points at something the model does not have, track temperature being the first suspect.
</details>
