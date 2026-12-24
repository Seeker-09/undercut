# Step 3: what moves a lap time

## The strategy idea

A car gets **faster** all race because it burns fuel: it starts with up to 70 kg, and every kilo costs
a few hundredths of a second a lap. It gets **slower** because its tyres wear. Watch only the
stopwatch and the two hide each other.

**From the driver's seat: Silverstone 2026.** Leclerc starts on mediums. Lap 2 takes 93.9 seconds.
Lap 25, on the same tyres, takes 94.0. Twenty-three laps of high-speed corners and he has lost a
tenth. Magic tyres?

## Your prediction

Were those mediums wearing at all? If so, how much slower did each lap of age make them? Write a
number in tenths of a second before you open this.

<details><summary>The answer</summary>

About six hundredths of a second a lap, so by lap 25 they cost him about **1.3 seconds** a
lap against a new set. Over the same laps, burning fuel and a cleaner track gave back about 1.1
seconds. The stopwatch showed only the difference. That is why he gained at once from stopping: on
fresh hards he lapped in 93.0.
</details>

## How the code does it

`fit/src/undercut_fit/pace.py` takes every *clean* lap (green flag, no traffic within 1.2 seconds, not
into or out of the pits) and finds the numbers that best explain all of them at once:

    lap time = the car + trend x laps to go + the compound + wear x tyre age

The trick is that cars run tyres of **different ages on the same lap**. Two cars on lap 30 have burnt
the same fuel, but one has 5-lap-old tyres and the other 25. Their difference is wear. *(This is a
linear regression.)*

- **Borrowing between tracks** (`pool`): a track's own past races count for as much as the data says
  tracks truly differ. A new track, like Madrid in 2026, starts from the average with wide error bars.
  *(Partial pooling.)*
- **The 2026 rules moved everything at once.** New cars and tyres did not shift each track a little on its
  own; they shifted all of them together, by an amount nobody knew. So all races before 2026 share *one*
  unknown step. Fifty old races agreeing with each other then prove little about 2026, and the first new
  races count for a lot.
- **Wear goes together.** If the mediums wear fast today, the hards probably do too. The three share part
  of their doubt, so laps on one tyre teach something about the others.
- **Wear has a cliff.** Past the age that all but 1 stint in 40 has stayed under, each further lap
  costs more than the last. We rarely see tyres that old, so it is a stated guess, and the engine says
  when an answer leans on it.
- `events.py` measures the rest: what a stop costs at each track, how often stops go wrong, safety car
  odds and lengths, breakdowns, how hard passing is.
- `policy.py` learns **when teams really stop**: for each lap of every past race, how much a stop was
  worth, whether the race was slowed, whether a rival had just stopped, whether it meant traffic, and
  whether they came in. *(A logistic regression.)*
- `params.py` writes one file per race in `data/params/`, using **only races before that date**.

## Why it was built this way

**How we caught it being too sure.** Every fitted number comes with an error bar, and an error bar can be
checked: real values should land about one bar away on average. With old races treated as independent,
wear on the hards landed **4.5** bars away. The model was certain, and wrong. With one shared step it lands
1.2 away.

**How we missed it being too sure a second time.** That check was about what the engine believes *before* a race. Nobody
checked what it believes *during* one. The engine learnt from every lap in full, as if each were a fresh look at the tyres.
It isn't. A driver saving his tyres saves them for ten laps running; a car in a dirty stretch stays in it. So thirty laps are
closer to two looks than to thirty. *(The laps are correlated: the effective sample size is far smaller than the count.)*

The test: stop the race at 30%, 45% and 60%, write down what the engine says old mediums cost against new hards, with its nine in
ten range, then see what the laps **after** that moment say. (They are few
and rough as well, so the test allows for their doubt too.) With every lap counted in full the range held **58%** of the time. Now
each lap counts for a small share of itself, about one part in sixteen, and it holds **92%**. The share is fitted on earlier races only,
like everything else, and the backtest prints this check. *(Coverage of a prediction interval.)*

Turned down:
- **A neural network.** With under a hundred races it would memorise them, and nobody could say why it
  wanted a stop on lap 19. Here every number means something you can argue with.
- **Separating fuel from track grip.** Both move with the lap number, so a race's timing cannot tell
  them apart. We call the sum "trend" rather than pretend.
- **A car getting relatively faster or slower through the race.** It looked real. In the backtest it
  improved the score by a thousandth of a place, so it is out.
- **Checking a belief against the whole race.** Our first version of that test did, and looked fine at 90% with a larger share.
  But the whole race contains the early laps too, so the belief was partly marked against itself. Against later laps
  only, the same engine held 86%.

**The weak spot, said plainly.** Teams take tyres off *before* they fail, so we mostly see tyres that
were still good. Wear learnt from survivors looks kinder than it is.

## Questions an interviewer would ask

<details><summary>How do you separate fuel burn from tyre wear?</summary>

Within one stint you can't: both change by one step a lap. Across cars you can, because on the same lap
they carry the same fuel but tyres of different ages. The regression does that comparison for every pair
of cars at once. Leave fuel out and the wear comes out near zero.
</details>

<details><summary>What do you do at a track you have never seen?</summary>

Start from the average of all tracks, with error bars as wide as tracks truly differ. The engine draws
from that range, so its answers are less sure there. Then the race itself teaches it: every clean lap
updates the belief (Bayesian updating), each for a small share of itself, because neighbouring laps repeat each other.
</details>

<details><summary>Why trust data from before the 2026 rules?</summary>

Mostly for what the rules did not change: what a stop costs is mostly pit lane length. For pace and wear, all
the old races share one unknown step to 2026, so however many there are, they cannot make me sure. As 2026
races arrive, they settle that step.
</details>

<details><summary>How do you know a factor belongs in the model?</summary>

I take it out and rerun the backtest. If the predictions do not get worse, it has not earned its place.
The table is in the backtest report, including the factors that have not shown it by finishing order.
</details>

<details><summary>How do you know your error bars are right?</summary>

I check them on laps they have not seen. Part way through each of 73 dry races the engine gives a nine in ten range for what old
tyres cost. Then I look at what the later laps say, allowing for how rough that is. It held 92% of the time, and 88% in the 2026 races. Before I
corrected it, it held 58%, and I had already published findings on it.
</details>
