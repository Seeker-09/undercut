# Step 4: playing the race out

## The strategy idea

A stop is a trade: about 21 seconds in the pit lane now, for faster laps later. What makes it hard is
everyone else.

- **Undercut**: stop *before* the car ahead. Your fresh tyres are a second or two a lap quicker, and
  when it stops a lap or two later you are through.
- **Cover**: the car ahead sees you stop and stops next lap, so you gain nothing.
- **Traffic**: come out behind a slow car and your fresh tyres are wasted staring at its rear wing.
- **A cheap stop**: under a safety car or virtual safety car everyone is slow, so the same time in the
  pit lane costs about a third less of the race.

**From the driver's seat: Melbourne 2026, lap 12.** Leclerc, Russell, Hamilton and Antonelli are
running within three seconds, all on 11-lap-old mediums. A virtual safety car comes out on lap 11.
Mercedes brings **both** cars in on lap 12, Antonelli waiting behind Russell in the box. Ferrari
leaves both cars out. Ferrari now leads by twelve seconds, but still owes a stop, and there are 46
laps to go. Stop now for two thirds of the price and follow Mercedes home? Or stay out, and hope the
next caution is yours?

Another virtual safety car came on lap 18. Ferrari stayed out again. Both cars then stopped at full
price, on laps 25 and 28, and finished third and fourth, 15 seconds back. Television and the
press wanted to know why.

## Your prediction

You are Leclerc's strategist at the end of lap 12, knowing only what is written in the first half of
that story. What is stopping for hards worth, in championship points, compared with staying out? A
win is 25 points, second 18, third 15. Give a number and a range you would bet on.

<details><summary>What the engine says</summary>

Stopping for hards comes out **level** with staying out, with a range from 3.5 points worse to 3.4
better. (The page says a tenth less, because it plays a quarter as many futures. The verdict is the same.) The range crosses
zero, so the answer is: **can't tell**. Mediums look 0.8 worse (they would wear out again) and softs 1.3 worse, but neither is
sure.

So nobody can fairly say that Ferrari threw the race away on lap 12. And look how wide that range is: after eleven
laps, nobody on the pit wall knew what these tyres would do. One warning the engine prints with it:
in half of the futures where Leclerc stays out, his mediums run longer than teams have run them, so part of
"stay out" is a guess. What happened on lap 18 is step 6.
</details>

## How the code does it

One **future** is the rest of the race, played lap by lap for every car (`sim.rs`):

1. Each car's lap time comes from its pace, its fuel, its tyres and a little random noise.
2. A car that catches another either passes, with odds that depend on how much faster it is and on the
   track, or sits behind it and loses time.
3. Safety cars, breakdowns and slow stops arrive at the rates measured in step 3. Behind a safety car
   the field closes up; under a virtual one the gaps stay.
4. **Every team keeps deciding.** Each lap, each rival weighs its own stop, and does what real teams have
   done in that position. If you stop, the car behind may cover you. *(A closed-loop simulation.)*

Three ideas make the answer worth having:

- **Learn as the race goes** (`pace.rs`). Before the start we have a belief about each car and tyre. Every
  clean lap sharpens it. *(Bayesian updating.)* What is still unsure stays unsure: every block of
  futures draws its own version of the truth, so the doubt shows up in the answer.
- **When does a stop pay?** (`plan.rs`) Work backwards from the flag: on the last lap stopping is never
  worth it; one lap earlier compare the two choices; and so on back to now. *(Dynamic programming.)* Every
  simulated team weighs its stop with this table.
- **Same luck for every option** (`Luck` in `sim.rs`). Future number 500 has the same safety car, the same slow
  stop and the same noise whether you pit or stay out. The two are compared like twins, so the
  difference is the call and not the dice. *(Common random numbers.)*

## How many futures are enough?

Your step 0 prediction, measured. The call above was asked 16 times at each size, with different random
seeds:

| futures of each option | how far the answer moves between runs (one standard deviation) |
|---|---|
| 128 | 0.58 points |
| 640 | 0.33 |
| 2,560 (what the page uses) | 0.32 |
| 10,240 (what a call uses) | 0.26 |
| 40,960 | 0.26 |

Past 640 there is little left to win. Two things are left, and neither is dice.

The range the engine gives for that call is about **7 points wide**. That is what nobody
knows yet: how fast these cars and tyres really are. More futures cannot shrink it. Only more laps can.

And the wobble stops falling at about a quarter of a point because every call draws only 64 versions of the truth,
however many futures it plays in each. When little is known, those 64 differ a lot, and so does their average. Playing more
*versions* would steady it; playing more futures of the same ones does not. It is small beside the range, so no verdict
turns on it, but it is why you should read "0.1 worse" as "level".

## Why it was built this way

Turned down:
- **Simulating only our car against fixed rivals.** Simpler, and wrong exactly where strategy lives: an
  undercut always works if nobody answers.
- **Assuming rivals are perfect.** They aren't. The habits are fitted to what teams did, so rivals sometimes
  stop too late, as in life.
- **Judging the best stop in seconds.** Points are what teams race for. Losing three seconds in clear air costs
  nothing; losing half a second in front of a rival costs a place.

**What surprised us.** The first version said Leclerc's winning stop at Silverstone (step 2) was a
6.5-point mistake. The model was wrong, not Ferrari: it had the field bunched up behind the safety car
the instant it came out, so stopping threw away the lead. In truth the safety car takes most of a lap to
pick up the leader, which is just when he stopped. With that lap modelled, his stop comes out level with
staying out.

The same place bit twice. Asked about Silverstone two laps from the end, the engine wanted Antonelli, ninth in
the queue, to stop, and said he would *win* by it. A car alone behind the queue may drive faster than the
queue crawls, so a stopper came out of the pits in front of everyone. Now a car that stops can't come out ahead
of one that was in front and drove on. An answer too good to be true is a bug report.

## Questions an interviewer would ask

<details><summary>Walk me through one decision.</summary>

Take the race at the last moment the team could call the stop. Learn each car's pace and the tyre wear from
the laps so far. Then for each of four options (stay out, or stop for softs, mediums or hards) play 10,240
futures to the flag, with rivals reacting. All options share the same luck, future by future. Average the
points, and report the difference from staying out with a range that holds nine times in ten.
</details>

<details><summary>What are common random numbers, and why use them?</summary>

Giving every option the same random events. Finishing positions swing by ten places on luck, while a good call is
worth half a point. Compare separate samples and the luck drowns the call. Compare pairs that share their luck
and most of it cancels, so far fewer futures give the same precision.
</details>

<details><summary>Where does the uncertainty in your answer come from?</summary>

Two places, and I keep them apart. Luck (will there be a safety car) averages out with more futures. Ignorance (how
quick is this car really) does not. I play futures in 64 blocks; each block draws one version of the unknown
facts. How much blocks disagree, beyond their own luck, is the ignorance, and that is what the range shows.
</details>

<details><summary>What does the simulation get wrong?</summary>

It knows nothing of battery use, tyre temperature, damage or team orders. Two cars from one team never wait for each
other in the pits. Wet races are refused outright. And lapped cars never get in the way.
</details>

<details><summary>How do you test a simulation when there is no right answer?</summary>

Two ways. Rules that must always hold, checked on hundreds of random races: positions are a reordering of the field, no
lap is faster than the car can go, every finisher has used two compounds. And a made-up race where I know the
truth, to check the engine recovers the wear I built in. Then the backtest compares it with real races.
</details>
