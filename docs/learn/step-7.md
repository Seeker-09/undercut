# Step 7: telling it

## The strategy idea

A strategist who is right and cannot say so in one breath on the radio is no use. The driver gets
"box, box, for hards". The team principal gets one sentence and how sure you are. The debrief gets
the workings. Same answer, three lengths.

**From the driver's seat: Melbourne 2026, on the radio.** Hamilton, second, asks his wall why they did not stop
at least one of the two cars. It is the best question anyone asked all day: with two cars you can split, and be right with
one of them. A pit wall needs an answer ready, not a spreadsheet.

## Your prediction

Say it aloud before you read on: what is Undercut, in one sentence, to somebody who runs a strategy group and
has thirty seconds?

<details><summary>One good answer</summary>

"It replays a real pit call using only what the team knew at that moment, plays the rest of the race thousands of times
for each option, and tells you which was better, by how much, or that it can't tell."

The last four words are the ones a strategist will like.
</details>

## How it is built

- `site/` is the page: three plain files and the data. The engine prints its answers once (`undercut explore`, `undercut
  gaps`); the page only draws them. No number is worked out in the browser.
- **Every number in the page's sentences is tested.** `fit/tests/test_site.py` recomputes each one from the data and fails
  if the prose says otherwise. It also checks the story: that Leclerc did lead, that no Ferrari call is named.
  A page is also stamped with the engine and parameters it came from: change either and the tests fail until the page is made again.
- **One command proves it** (`replay.py`, `Dockerfile`): pull the race again, check each table's fingerprint, play every
  call again, compare byte for byte.
- `video/cut.mjs` cuts the two-minute video from the page itself, so the two can't disagree. `node video/cut.mjs --script`
  prints what to say and when.

## Why it was built this way

- **The finding is the headline**, not the engine. People care about Ferrari first and Monte Carlo second.
- **What it gets wrong is on the page.** Level with Pirelli on first stops, no answer in the wet, and a dated note on the five findings it took back. A
  strategist will find the weak spots in five minutes; better that you show them.
- **Positions, not lap times, on the chart.** The timing data has its own licence and owners. The page shows what we worked out.
- **Turned down: a web framework, a chart library, a server.** Three files need nothing to run and nothing to update.

## Questions an interviewer would ask

<details><summary>What was the hardest part?</summary>

Being honest about doubt. The simulator worked long before its error bars did. The 2026 rules changed every car at once,
and a model that treats fifty old races as fifty independent facts becomes far too sure of itself. I found it by checking how
often reality fell inside the model's own error bars. Then I found the same mistake inside the race, where neighbouring laps repeat
each other, after I had published on it (step 6).
</details>

<details><summary>What would you do with a team's data?</summary>

Replace my guesses with measurements: tyre temperatures and wear from the car, fuel load, the real pit crew times, and which
cars have a problem. The engine would not change. Its inputs would.
</details>

<details><summary>What did you use AI for?</summary>

Tell the truth: Claude wrote the code, and I chose what to build and learnt how each part works. Then show it, by explaining
any part they point at. That is what these pages are for.
</details>

<details><summary>What is next?</summary>

The whole 2026 season, then live calls from the 2027 opener: published before they play out, and scored in public. A
backtest can always be doubted. A forecast with a time on it can't.
</details>
