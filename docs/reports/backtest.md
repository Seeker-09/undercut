# Backtest: the 2026 season, held out

Written by `uv --directory fit run python -m undercut_fit backtest`; numbers in
`backtest.json`. Every race is foretold with parameters fitted only on races run before
it. 20 races could be scored, at up to five moments each.

## Does it beat simpler guesses?

Places out, scored as odds (CRPS, lower is better). *Past races* guesses that a car
moves as cars that ran there moved in earlier races; *order holds* that nothing changes.
The last column is places saved against past races, and where nine in ten redraws of the
races put it: a range clear of zero is a real gain.

| race run | cars | engine | past races | order holds | saved |
|---|---|---|---|---|---|
| 15% | 336 | 1.92 | 1.93 | 2.63 | +0.01 (-0.08 to +0.10) |
| 30% | 407 | 1.74 | 1.90 | 2.64 | +0.16 (+0.05 to +0.27) |
| 45% | 399 | 1.54 | 1.68 | 2.25 | +0.14 (+0.06 to +0.21) |
| 60% | 392 | 1.33 | 1.48 | 1.95 | +0.15 (+0.07 to +0.24) |
| 75% | 374 | 1.09 | 1.17 | 1.46 | +0.08 (-0.01 to +0.16) |
| all | 1908 | 1.52 | 1.63 | 2.18 | +0.11 (+0.05 to +0.17) |

Yes or no questions (Brier score, lower is better), against past races; for stops,
against always giving the season's average odds.

| the car | engine | simple guess |
|---|---|---|
| finishes in the points | 0.110 | 0.112 |
| finishes on the podium | 0.051 | 0.064 |
| stops within 8 laps | 0.185 | 0.208 |

## Against Pirelli's plan

A car's first stop, over 286 first stops made after 15% of the race: the
engine's middle guess was 7.4 laps out, the middle of
Pirelli's window 6.3. Saved:
-1.1 (-2.5 to +0.1) laps. Teams stopped inside the window
34% of the time.

## When it says 70%, does it happen 70% of the time?

In the points:

| cars | said | happened |
|---|---|---|
| 570 | 2% | 5% |
| 92 | 15% | 15% |
| 86 | 25% | 28% |
| 74 | 35% | 34% |
| 81 | 44% | 37% |
| 87 | 54% | 45% |
| 80 | 65% | 59% |
| 87 | 76% | 80% |
| 237 | 87% | 86% |
| 514 | 94% | 93% |

Stops within 8 laps:

| cars | said | happened |
|---|---|---|
| 513 | 6% | 11% |
| 347 | 14% | 20% |
| 287 | 25% | 31% |
| 307 | 35% | 39% |
| 224 | 45% | 44% |
| 207 | 54% | 57% |
| 13 | 63% | 38% |
| 3 | 77% | 0% |
| 2 | 87% | 100% |
| 5 | 95% | 100% |

## Does a nine in ten range hold nine times in ten?

What it said of the tyres at 30%, 45% and 60% of a race (a set 15 laps old against a new
one of the other kind, mediums and hards), against what the laps after that moment say on
their own. No lap is on both sides, and the range allows for the later laps' own doubt.
73 dry races since 2023 could tell, 347 ranges, each by
parameters fitted on earlier races only. The gate refuses the page if this falls clearly
short of nine in ten.

| season | races | held |
|---|---|---|
| 2023 | 18 | 86% |
| 2024 | 20 | 95% |
| 2025 | 19 | 96% |
| 2026 | 16 | 88% |
| all | 73 | 92% (88% to 95%) |
| all, had every lap counted in full | 73 | 58% (52% to 64%) |

Races where more than half the ranges missed: Miami Grand Prix 2023, Singapore Grand Prix 2023, Miami Grand Prix 2026, Monaco Grand Prix 2026.

Without that allowance, the later laps' own rough answer fell inside the engine's range
75% of the time. Were both exactly as sure as they say, it
would be 71%.

## What each factor earns

Places lost when one factor is taken out of the engine.

| without | worse by |
|---|---|
| how hard passing is | +0.024 (+0.003 to +0.045) |
| what the race so far shows of pace | +0.074 (+0.050 to +0.099) |
| counting its own laps for less than one each | -0.020 (-0.042 to +0.003) |
| teams' habits (stop when clear air says so) | +0.013 (-0.011 to +0.039) |
| tyre wear | +0.038 (+0.012 to +0.064) |
| breakdowns | +0.045 (-0.015 to +0.105) |
| safety cars and red flags | -0.002 (-0.006 to +0.003) |

One whose range reaches zero has not shown here that it belongs: finishing order is a
blunt test of what a stop is worth. Why each of those is kept:

- counting its own laps for less than one each: it makes the ranges above true.
- teams' habits (stop when clear air says so): they decide who answers a stop.
- breakdowns: they decide how often a car is there at the end, and twenty races hold few.
- safety cars and red flags: they decide what a stop costs: a third less behind one.

## What is left over

Clean laps in the 15 after each forecast, against what the engine expected of that car on
the tyres it really had, in seconds on a 90 s lap. A group that sits well off zero points
at a factor the model lacks.

| circuit | laps | slower than expected | typical miss |
|---|---|---|---|
| Las Vegas | 348 | +0.05 | 0.50 |
| Yas Marina Circuit | 993 | -0.24 | 0.43 |
| Baku | 667 | -0.23 | 0.35 |
| Miami | 834 | +0.39 | 0.37 |
| Monte Carlo | 833 | +0.14 | 0.70 |
| Monza | 800 | -0.27 | 0.52 |
| Austin | 1161 | -0.13 | 0.35 |
| Lusail | 1152 | -0.12 | 0.47 |
| Mexico City | 806 | +0.14 | 0.38 |
| Suzuka | 739 | -0.29 | 0.60 |
| Madring | 1092 | -0.40 | 0.67 |
| Shanghai | 816 | -0.19 | 0.42 |
| Catalunya | 972 | -0.30 | 0.68 |
| Melbourne | 809 | +0.17 | 0.58 |
| Singapore | 1110 | -0.08 | 0.47 |
| Spielberg | 986 | -0.00 | 0.47 |
| Zandvoort | 935 | -0.09 | 0.68 |
| Hungaroring | 1118 | -0.17 | 0.53 |
| Silverstone | 973 | -0.03 | 0.44 |
| Spa-Francorchamps | 728 | +0.03 | 0.36 |

| compound | laps | slower than expected | typical miss |
|---|---|---|---|
| hard | 9179 | -0.11 | 0.47 |
| soft | 3630 | -0.06 | 0.50 |
| medium | 5063 | -0.08 | 0.50 |

| laps ahead | laps | slower than expected | typical miss |
|---|---|---|---|
| 1 to 5 | 5989 | -0.03 | 0.41 |
| 6 to 10 | 6194 | -0.11 | 0.50 |
| 11 to 15 | 5689 | -0.14 | 0.56 |

| tyre age | laps | slower than expected | typical miss |
|---|---|---|---|
| 0 to 9 | 4942 | -0.05 | 0.52 |
| 10 to 19 | 7248 | -0.05 | 0.46 |
| 20 to 29 | 3997 | -0.15 | 0.49 |
| 30 to 39 | 1214 | -0.02 | 0.44 |
| 40 or more | 471 | -0.85 | 0.77 |

| set | laps | slower than expected | typical miss |
|---|---|---|---|
| one fitted later | 3991 | -0.08 | 0.55 |
| the one on the car | 13881 | -0.10 | 0.47 |

| race run | laps | slower than expected | typical miss |
|---|---|---|---|
| 15% | 3140 | -0.23 | 0.60 |
| 30% | 3886 | -0.16 | 0.55 |
| 45% | 3807 | +0.08 | 0.44 |
| 60% | 3773 | -0.11 | 0.46 |
| 75% | 3266 | -0.07 | 0.40 |

## Where it said it could not tell

- Miami Grand Prix: too few clean laps have been run to know anyone's pace (at 15%)
- Canadian Grand Prix: the track is or has been wet: this model only knows dry tyres (at 15%, 30%, 45%, 60%, 75%)
- Belgian Grand Prix: too few clean laps have been run to know anyone's pace (at 15%)
- Italian Grand Prix: too few clean laps have been run to know anyone's pace (at 15%)
- Bahrain Grand Prix in Malaysia: the track is or has been wet: this model only knows dry tyres (at 15%, 30%, 45%, 60%, 75%)
- Brazilian Grand Prix: the track is or has been wet: this model only knows dry tyres (at 15%, 30%, 45%, 60%, 75%)
- Las Vegas Grand Prix: too few clean laps have been run to know anyone's pace (at 15%)
