# Step 1: getting the data, and not believing it

## The strategy idea

Every strategy claim rests on two small facts: which lap a car stopped on, and which tyres it left
with. Get one of them wrong and the story flips.

**From the driver's seat: Spa 2024.** Everyone plans two stops. Russell comes in on lap 10 for hards
like the rest. Then, while the others stop again (Hamilton on lap 26, Leclerc on 25, Piastri on 30),
Russell tells the wall the tyres feel fine and stays out. He runs 34 laps on one set and crosses the
line first. Hours later he is disqualified: the car is under the minimum weight.

Now look at that as data. If your source files Russell's stop one lap late, his tyres are one lap
younger on every lap you learn wear from. If it drops the stop, your model thinks mediums last 44
laps. And if you read only the official result, the win is not there: the best strategy of the day
belongs to a car with no position.

## Your prediction

We pulled 93 races from two public sources. In how many was *nothing* wrong with the timing data?
Write a number down before you open [the report](../reports/data-quality.md).

## What we found

<details><summary>The answer</summary>

26 of 93. The most common faults: 585 laps where a tyre change was filed one lap off its stop, 226
stops missing from the pit table, and 75 tyre changes with no stop at all (mostly under red flags,
when everyone may change tyres while parked). One race, Miami 2025, is left out: nobody's first lap
has a start time.

The sneakiest were 34 stops whose *time of day* was wrong, 18 of them in the race the page is about.
Melbourne 2026's table has Antonelli drive into the pit lane 20 seconds after he crossed the line that
comes after it.
</details>

## How the code does it

- `fit/src/undercut_fit/pull.py` fetches each table once and keeps it in a cache outside git.
  **OpenF1** has the detail: laps, stops, tyres, race control messages. **Jolpica** has the official
  results and lap charts, as a second opinion.
- `snapshot.py` gives every table a **hash**, a fingerprint of its contents, and git keeps the
  hashes. The sources correct races after the fact. `verify` says so when a table no longer matches,
  and names tables that were fetched but never recorded.
- `race.py` rebuilds each car's race from the raw tables, and repairs only what two independent
  facts agree on. `quality.py` writes down every fault and what was done about it.
- `lane.py` catches the wrong stop times with geometry. At any circuit one side of the pit lane always
  takes the same time: from the entry to the line where the garages are after the line, from the line to
  the exit where they are before it (Melbourne, Monaco, Montreal). It measures that once per circuit and
  season (`data/circuits.toml`), and moves any stop that doesn't fit.

## Why it was built this way

Turned down:
- **FastF1**, the library nearly everyone uses. It reads Formula 1's own archive, which has needed a
  paid login since October 2026. A project anyone can clone cannot depend on that.
- **Car telemetry** (speed and throttle, 3.7 times a second) and car positions on track. They are
  huge, and nothing in this stage uses them. They come back when a factor needs them.
- **Committing the timing data.** It is not ours to publish. The hashes prove which data we used
  without handing it out.

**What surprised us.** Our first version took the middle value of each race's own pit times, which is
sturdy against a few bad rows. In Melbourne 2026 most rows were bad, so the middle value was bad too: it
put the pit entry 9 seconds before the line where the truth is about 16. Nothing looked broken. A review
found it by comparing the race with the same track two years earlier.

And two 2026 races, Suzuka and Singapore, were silently missing from everything:
the download had been interrupted after saving the files and before recording them, and every later
step simply skipped them. Nothing failed. The fix was a check, not a rerun: `verify` now fails when
it finds data nobody recorded.

## Questions an interviewer would ask

<details><summary>How do you know your data is right?</summary>

I don't trust it, I check it against something independent. The lap times should add up to the line
crossings, tyre changes should sit on stops, and the running order I rebuild should match the
official lap chart. It does for 99.8% of over 100,000 positions, and the rest are listed.
</details>

<details><summary>What do you do with a bad row?</summary>

Repair it only when two other facts agree on the answer, such as the laps on both sides pinning the
moment a car crossed the line, or the pit lane being as long this year as it was last year. Otherwise leave it out, and count it either way. A silent fix is worse
than a gap, because nobody can question it later.
</details>

<details><summary>Why hash the data?</summary>

So that a result can always be tied to the exact data behind it. If OpenF1 corrects a race next month
and a verdict changes, I can say it was the data, not the model.
</details>
