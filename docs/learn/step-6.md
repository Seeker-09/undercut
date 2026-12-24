# Step 6: finding real mistakes

## The strategy idea

Look at any race for long enough and you will find a stop that "should" have been two laps earlier. Most
of those are noise. A mistake worth naming has three marks: the team could have known, it cost
something, and it is bigger than what you don't know.

**From the driver's seat: Melbourne 2026.** Step 4 left Ferrari with a coin toss on lap 12. But the second
chance, on lap 18, is the one to look at closely. The virtual safety car is called about **8 seconds** before Leclerc
reaches the pit entry, and 12 before Hamilton does. Miss that, and when they come round again race control has
shut the pit lane, because a stopped car is being moved. On television it looked like a whole lap of doing
nothing. From the pit wall it was eight seconds, and the radio call takes three of them.

Then there is lap 33, which nobody talks about. A third, very short virtual safety car. Gasly, Lindblad, Bearman
and Ocon are in the midfield on hard tyres and stay out.

*(This lesson was rewritten on 24 December 2026, after the engine's first answers turned out to be too sure. What it said
before, and why that was wrong, is the most useful part: see "How we fooled ourselves".)*

## Your prediction

Which of these did the engine call a missed chance: Leclerc on lap 12, Leclerc on lap 18, or the midfield on lap
33? And how much was it worth to each of them, in points?

<details><summary>The answer</summary>

**Lindblad on lap 33, and nobody else.** A stop for fresh mediums was worth about 0.9 points more to him than staying out,
range 0.5 to 1.2. Seventh when he stayed out, he finished eighth.

The others leaned the same way: Gasly 0.9 (0.1 to 1.7), Ocon 0.8 (0.1 to 1.6), Bearman 0.7 (−0.1 to 1.5), and Bortoleto, who
came in but took hards, 1.2 for mediums instead (−0.4 to 2.8). Look at Bortoleto and Lindblad: the bigger number is the one
that is **not** named. What counts is the size against the doubt, not the size.

**Leclerc on lap 18, no**: 0.2 points, range −0.3 to 0.8. **Lap 12, no**. Both too close to call.
</details>

Be fair to Lindblad too: the race was slowed 8 seconds before the pit entry. The report prints the notice beside each
gap. Teams do prepare for this ("if it comes now, box"), so a short notice is an explanation, not always an excuse.

## How the code does it

`crates/engine/src/gaps.rs`, in six moves:

1. **Ask few questions.** A window missed for eight laps is one mistake, not eight. So each stint gives one
   question (should you have stopped earlier?) and each stop one more (should you have made it?).
2. **Search, then measure again.** The best of 40 options looks better than it is, because luck helped it win.
   So the winner is measured afresh on futures the search never saw. *(It avoids the winner's curse.)*
3. **Raise the bar for many questions.** Ask 52 questions at "one in twenty by chance" and you expect two or three false
   alarms. Instead the bar tightens so that at most **one in ten of the gaps named** should be luck. *(The false
   discovery rate, controlled by the Benjamini-Hochberg rule.)* Gasly's 0.9 is about 1 in 40 by chance.
   On its own that sounds good. As the second best of 52 it needed 1 in 260, so it is out.
4. **Refuse to guess.** The largest "gap" that needed a guess was Verstappen's stop on lap 41: staying out looks 0.9 points
   better. But it needs his mediums to last 40 laps, longer than teams have run them, in 86% of the futures. So the engine
   says it can't tell. 30 calls went that way.
5. **Drop the tiny ones.** Anything under half a point is not named, however sure. An early version was *certain* that a second
   stop would have gained Antonelli, second, 0.2 points. Certain inside the model, that is, and no model of a race is good to a
   fifth of a point. (The bar was a tenth until that answer turned up. Moving it after seeing results is a thing to own up to.)
6. **Ask again.** A call that clears all five is played out three more times, on new futures, with the race's own laps believed
   half as much, as much, and twice as much. It must hold every time. Nobody knows exactly how far to trust those laps, so a
   finding that needs one exact setting is a finding about the setting. *(A sensitivity analysis.)*

## How we fooled ourselves

The first version of this page named **six** missed chances, Leclerc on lap 18 among them, "by a whisker". Two things were wrong.

- **A plan that outlived its reason.** To judge Leclerc, the engine compares "stop now" with "stop on lap 25, as he did". In the
  few futures where a red flag came first, everyone changes tyres for free, and he still came in on lap 25 because the plan said
  so. No team would. That made his real call look worse than it was, by less than a tenth of a point: enough to tip a whisker.
- **Error bars that were too small.** The engine counted every lap as fresh evidence about the tyres. It isn't: one lap of a
  stint shares its driver, its traffic and its track with the next. Sixteen laps tell you about as much as one independent look
  would. Step 3 has the check that shows it. With honest error bars, four more of the six went.

Every number was reproducible to the byte and every test was green. **Repeatable is not the same as right.** What was
missing was a test that could have said "you are too sure": take what the engine said mid-race, wait, and count how often the
truth fell inside its range. That test now runs with the backtest, and the page is not published if it fails.

## Why it was built this way

- **Compared with what?** Every gap is the team's own call against another call, on the same futures. Not against a
  perfect race.
- **What would the team have done next?** If a team stopped under green, it is judged as having planned that stop. If it
  stopped under a safety car it could not have known, it is judged as "waiting, ready to take a cheap stop". Otherwise
  we would credit it with a plan it never had.
- **Turned down: "the best strategy in hindsight".** Every fan has that one already.

**When every team "gets it wrong", suspect the engine.** At Suzuka our first version wanted half the field to stop a second
time behind the safety car. Nobody did. Twenty pit walls with better data agreeing with each other is evidence, and the likely
fault is ours. Part of it was the error bars above: it learnt from a handful of laps that the hards were wearing fast, and
believed it. With honest error bars it names
one car there instead: Leclerc, for eight points, the difference between fifth and second.
Still too good to be true. The likely reason: he passes the pits while the safety car is coming *in*, and the engine still gives him the
cheap stop a safety car brings. Of 2,631 stops we measured, not one was made at that moment, so that price is a guess. Until it is
settled, Suzuka stays unpublished. In Melbourne the teams split on lap 33
(four cars from that end of the field came in, the others did not), which is what a real decision looks like. That is why the page shows
Melbourne, and why the rest of the season waits for stage 2.

**What surprised us.** We went looking for Ferrari's blunder and found eight seconds. (Four, in our first version: the pit times
for this race were wrong at the source, see step 1.) And the pit lane closing on lap 19
was missing from the model until the check against news reports: the engine had offered Ferrari a stop that did not exist.
Always check a finding against people who were there.

## Questions an interviewer would ask

<details><summary>How do you avoid calling bad luck a mistake?</summary>

The clock stops three seconds before the pit entry and nothing after it is read, not even a safety car one second
later. What the engine does know is how often safety cars come at that track, as the team did.
</details>

<details><summary>You tested dozens of calls. How do you know your gaps aren't flukes?</summary>

Four guards. The best option is measured again on fresh simulations, so it cannot win by luck. I control the false
discovery rate at 10%, so asking 52 questions does not buy me five free findings. The error bars themselves are tested on laps
the engine had not seen. And a finding has to survive being asked again with the model trusting those laps half and twice as
much. I built the last two after publishing five findings that did not deserve it.
</details>

<details><summary>What can the gap finder not see?</summary>

Anything off the timing screen: damage, a sick engine, an order to hold position, a pit crew not ready. So a gap is a
question to ask the team, not a verdict on it. Chance is only the chance *inside the model*, too. If the model is wrong about
the tyres, it can be confidently wrong.
</details>

<details><summary>Tell me about a mistake you made.</summary>

I published six missed chances and could defend one. The engine treated consecutive laps as independent, so its ranges held
about 60% of the time instead of 90%. I had even tried the fix early on and dropped it, because the score I was watching,
finishing order, hardly moved. The lesson: check the thing your claim rests on, not the thing that is easy to score. The
correction is on the page, dated.
</details>

<details><summary>Was Ferrari right in Melbourne?</summary>

On lap 12, nobody could have told: the best guess leans a little to staying out, and the range covers both. On
lap 18 stopping leans better by a fifth of a point, with a range on both sides of zero, and they had eight seconds to see it. So
neither was a mistake anyone can prove. My first version said otherwise about lap 18, and I can tell you why it was wrong.
</details>
