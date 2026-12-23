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
| 15% | 336 | 1.88 | 1.93 | 2.63 | +0.05 (-0.05 to +0.16) |
| 30% | 407 | 1.72 | 1.90 | 2.64 | +0.18 (+0.06 to +0.30) |
| 45% | 399 | 1.52 | 1.68 | 2.25 | +0.17 (+0.09 to +0.24) |
| 60% | 392 | 1.32 | 1.48 | 1.95 | +0.17 (+0.10 to +0.23) |
| 75% | 374 | 1.08 | 1.17 | 1.46 | +0.09 (-0.00 to +0.17) |
| all | 1908 | 1.50 | 1.63 | 2.18 | +0.13 (+0.07 to +0.20) |

Yes or no questions (Brier score, lower is better), against past races; for stops,
against always giving the season's average odds.

| the car | engine | simple guess |
|---|---|---|
| finishes in the points | 0.108 | 0.112 |
| finishes on the podium | 0.052 | 0.064 |
| stops within 8 laps | 0.182 | 0.208 |

## Against Pirelli's plan

A car's first stop, over 286 first stops made after 15% of the race: the
engine's middle guess was 7.5 laps out, the middle of
Pirelli's window 6.3. Saved:
-1.1 (-2.5 to +0.1) laps. Teams stopped inside the window
34% of the time.

## When it says 70%, does it happen 70% of the time?

In the points:

| cars | said | happened |
|---|---|---|
| 621 | 1% | 4% |
| 74 | 14% | 26% |
| 80 | 25% | 31% |
| 64 | 35% | 38% |
| 62 | 45% | 34% |
| 65 | 55% | 37% |
| 56 | 66% | 66% |
| 84 | 75% | 71% |
| 236 | 87% | 83% |
| 566 | 94% | 93% |

Stops within 8 laps:

| cars | said | happened |
|---|---|---|
| 475 | 6% | 10% |
| 371 | 14% | 21% |
| 312 | 25% | 28% |
| 322 | 35% | 37% |
| 199 | 45% | 46% |
| 196 | 54% | 61% |
| 23 | 63% | 57% |
| 3 | 78% | 0% |
| 2 | 88% | 100% |
| 5 | 95% | 100% |

## What each factor earns

Places lost when one factor is taken out of the engine. One whose range reaches zero has
not shown here that it belongs. Finishing order is a blunt test of safety cars and
passing: both hardly move the order everyone is expected in, yet they decide what a stop
is worth (a third cheaper behind the safety car, or stuck in traffic after it).

| without | worse by |
|---|---|
| how hard passing is | +0.015 (-0.008 to +0.039) |
| what the race so far shows of pace | +0.095 (+0.052 to +0.139) |
| teams' habits (stop when clear air says so) | +0.043 (+0.019 to +0.068) |
| tyre wear | +0.036 (+0.012 to +0.058) |
| breakdowns | +0.088 (+0.027 to +0.151) |
| safety cars and red flags | +0.002 (-0.002 to +0.007) |

## What is left over

Clean laps in the 15 after each forecast, against what the engine expected of that car on
the tyres it really had, in seconds on a 90 s lap. A group that sits well off zero points
at a factor the model lacks.

| circuit | laps | slower than expected | typical miss |
|---|---|---|---|
| Las Vegas | 348 | +0.25 | 0.39 |
| Yas Marina Circuit | 993 | -0.36 | 0.40 |
| Baku | 667 | -0.05 | 0.29 |
| Miami | 834 | +0.11 | 0.36 |
| Monte Carlo | 833 | +0.01 | 0.75 |
| Monza | 800 | -0.18 | 0.41 |
| Austin | 1161 | -0.17 | 0.41 |
| Lusail | 1152 | -0.09 | 0.46 |
| Mexico City | 806 | +0.06 | 0.40 |
| Suzuka | 739 | -0.18 | 0.44 |
| Madring | 1092 | -0.20 | 0.63 |
| Shanghai | 816 | +0.00 | 0.27 |
| Catalunya | 972 | -0.47 | 0.65 |
| Melbourne | 809 | +0.19 | 0.48 |
| Singapore | 1110 | -0.03 | 0.41 |
| Spielberg | 986 | +0.04 | 0.51 |
| Zandvoort | 935 | -0.43 | 0.78 |
| Hungaroring | 1118 | -0.09 | 0.49 |
| Silverstone | 973 | -0.15 | 0.38 |
| Spa-Francorchamps | 728 | +0.10 | 0.30 |

| compound | laps | slower than expected | typical miss |
|---|---|---|---|
| hard | 9179 | -0.11 | 0.46 |
| soft | 3630 | -0.17 | 0.47 |
| medium | 5063 | -0.03 | 0.42 |

| laps ahead | laps | slower than expected | typical miss |
|---|---|---|---|
| 1 to 5 | 5989 | -0.05 | 0.36 |
| 6 to 10 | 6194 | -0.12 | 0.47 |
| 11 to 15 | 5689 | -0.15 | 0.54 |

| tyre age | laps | slower than expected | typical miss |
|---|---|---|---|
| 0 to 9 | 4942 | -0.08 | 0.51 |
| 10 to 19 | 7248 | -0.08 | 0.41 |
| 20 to 29 | 3997 | -0.11 | 0.44 |
| 30 to 39 | 1214 | +0.01 | 0.41 |
| 40 or more | 471 | -0.92 | 0.83 |

| set | laps | slower than expected | typical miss |
|---|---|---|---|
| one fitted later | 3991 | -0.13 | 0.57 |
| the one on the car | 13881 | -0.09 | 0.41 |

| race run | laps | slower than expected | typical miss |
|---|---|---|---|
| 15% | 3140 | -0.24 | 0.48 |
| 30% | 3886 | -0.11 | 0.49 |
| 45% | 3807 | +0.09 | 0.44 |
| 60% | 3773 | -0.17 | 0.44 |
| 75% | 3266 | -0.11 | 0.41 |

## Where it said it could not tell

- Miami Grand Prix: too few clean laps have been run to know anyone's pace (at 15%)
- Canadian Grand Prix: the track is or has been wet: this model only knows dry tyres (at 15%, 30%, 45%, 60%, 75%)
- Belgian Grand Prix: too few clean laps have been run to know anyone's pace (at 15%)
- Italian Grand Prix: too few clean laps have been run to know anyone's pace (at 15%)
- Bahrain Grand Prix in Malaysia: the track is or has been wet: this model only knows dry tyres (at 15%, 30%, 45%, 60%, 75%)
- Brazilian Grand Prix: the track is or has been wet: this model only knows dry tyres (at 15%, 30%, 45%, 60%, 75%)
- Las Vegas Grand Prix: too few clean laps have been run to know anyone's pace (at 15%)
