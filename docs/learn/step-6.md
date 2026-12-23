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

## Your prediction

Which of these did the engine call a missed chance: Leclerc on lap 12, Leclerc on lap 18, or the midfield on lap
33? And how much was it worth to each of them, in points?

<details><summary>The answer</summary>

**Lap 33, clearly**. A stop for fresh mediums was worth about a point each to Gasly, Lindblad and Bearman. (Ocon's best
chance came out two laps earlier, and too unsure to name.) Bortoleto did come in, but took hards: mediums would have
been worth about 1.3 more. A point is a lot in the
midfield, where ninth and eleventh are the difference between scoring and not.

**Leclerc on lap 18, only just**: 0.7 points better than the stop he made later, range 0.2 to 1.2. The next section says
what "only just" means. **Lap 12, no**: too close to call.
</details>

Be fair to them too. Lindblad had 8 seconds, Bearman 10, Gasly 22. The report prints the notice beside each
gap. Teams do prepare for this ("if it comes now, box"), so a short notice is an explanation, not always an excuse.

## How the code does it

`crates/engine/src/gaps.rs`, in five moves:

1. **Ask few questions.** A window missed for eight laps is one mistake, not eight. So each stint gives one
   question (should you have stopped earlier?) and each stop one more (should you have made it?).
2. **Search, then measure again.** The best of 40 options looks better than it is, because luck helped it win.
   So the winner is measured afresh on futures the search never saw. *(It avoids the winner's curse.)*
3. **Raise the bar for many questions.** Ask 44 questions at "one in twenty by chance" and you expect two false
   alarms. Instead the bar tightens so that at most **one in ten of the gaps named** should be luck. *(The false
   discovery rate, controlled by the Benjamini-Hochberg rule.)* Lap 18 is about 1 in 70 by chance, and
   as the eighth best of 44 it needed 1 in 55, so it is in, by a whisker. Before a small bug was fixed (step 4) it was out by
   a whisker. When a finding hangs on a detail like that, say so.
4. **Refuse to guess.** The largest "gap" in this race was Verstappen's stop on lap 41: staying out looks 1.8 points
   better. But it needs his mediums to last 40 laps, longer than teams have run them, in 86% of the futures. So the engine
   says it can't tell. 38 calls went that way.
5. **Drop the tiny ones.** Anything under half a point is not named, however sure. The engine was *certain* that a second
   stop would have gained Antonelli, second, 0.2 points. Certain inside the model, that is, and no model of a race is good to a
   fifth of a point. (The bar was a tenth until that answer turned up. Moving it after seeing results is a thing to own up to.)

## Why it was built this way

- **Compared with what?** Every gap is the team's own call against another call, on the same futures. Not against a
  perfect race.
- **What would the team have done next?** If a team stopped under green, it is judged as having planned that stop. If it
  stopped under a safety car it could not have known, it is judged as "waiting, ready to take a cheap stop". Otherwise
  we would credit it with a plan it never had.
- **Turned down: "the best strategy in hindsight".** Every fan has that one already.

**When every team "gets it wrong", suspect the engine.** At Suzuka it wants half the field to stop a second time behind
the safety car. Nobody did. Twenty pit walls with better data agreeing with each other is evidence, and the likely
fault is ours: it learnt from a handful of laps that the hards were wearing fast. In Melbourne the teams split on lap 33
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

Two guards. The best option is measured again on fresh simulations, so it cannot win by luck. Then I control the false
discovery rate at 10%: of six gaps named, I expect at most about half of one to be chance.
</details>

<details><summary>What can the gap finder not see?</summary>

Anything off the timing screen: damage, a sick engine, an order to hold position, a pit crew not ready. So a gap is a
question to ask the team, not a verdict on it. Chance is only the chance *inside the model*, too. If the model is wrong about
the tyres, it can be confidently wrong.
</details>

<details><summary>Was Ferrari right in Melbourne?</summary>

On lap 12, nobody could have told: the best guess leans to staying out by most of a point, and the range covers both. On
lap 18 stopping was better, my evidence says, but only just, and they had eight seconds to see it. I would not call that a
blunder.
</details>
