# What the sources got wrong

Written by `uv --directory fit run python -m undercut_fit quality` from the cached pull;
not edited by hand. OpenF1 is the main source, Jolpica's official lists the second
opinion.

93 races, 26 with nothing wrong.

## By fault

| Fault | Times | Races | What is done |
|---|---|---|---|
| lap with no time | 51 | 28 | timed from the next lap's start |
| lap with no start | 37 | 27 | started at the end of the lap before |
| tyre change with no stop | 75 | 18 | new tyres with no out-lap (a red flag, mostly); taken as filed |
| stint moved a lap | 585 | 13 | tyre change filed a lap off; moved to the out-lap |
| stop with no tyre change | 46 | 13 | a drive-through, or a change nobody filed; tyres carried on |
| pit clock off the line | 34 | 10 | pit row timed late or early; moved to where that lane always is |
| stop missing from the pit table | 226 | 8 | stop kept from the out-lap flag, its pit lane time unknown |
| line crossing misfiled | 26 | 7 | the laps on both sides agree on another moment; put there |
| lap time against the clock | 35 | 6 | lap time does not fit the line crossings; the crossings win |
| pit row with no stop | 14 | 6 | pit lane time with no out-lap near it; ignored |
| lap time the sources disagree on | 45 | 5 | OpenF1's is used |
| official stop OpenF1 lacks | 4 | 4 | not used: the race is built from OpenF1 |
| missing lap | 15 | 2 | filled from the lines either side; two in a row are left out |
| compound unknown | 1 | 1 | car kept, those laps are not fitted |
| lap 1 of no car has a start | 1 | 1 | race left out |
| stop on the wrong lap | 10 | 1 | stop filed under a lap run at another time; placed by its clock |

## By race

| Season | Circuit | Round | Faults |
|---|---|---|---|
| 2023 | Jeddah | 2 | 24 stop missing from the pit table |
| 2023 | Melbourne | 3 | 2 lap with no start, 2 lap with no time, 57 stint moved a lap, 65 stop missing from the pit table |
| 2023 | Sakhir | 1 | 50 stop missing from the pit table |
| 2023 | Baku | 4 | 2 lap with no start, 2 lap with no time, 23 stop missing from the pit table |
| 2023 | Miami | 5 | 20 stop missing from the pit table |
| 2023 | Monte Carlo | 6 | 37 stint moved a lap, 37 stop missing from the pit table |
| 2023 | Catalunya | 7 | 2 lap with no start, 2 lap with no time |
| 2023 | Montreal | 8 | 32 stint moved a lap, 1 stop with no tyre change, 1 tyre change with no stop |
| 2023 | Spielberg | 9 | 2 lap with no start, 2 lap with no time |
| 2023 | Silverstone | 10 | none |
| 2023 | Hungaroring | 11 | none |
| 2023 | Spa-Francorchamps | 12 | 1 lap with no start, 1 lap with no time |
| 2023 | Zandvoort | 13 | 1 lap with no start, 1 lap with no time |
| 2023 | Monza | 14 | 11 lap time against the clock, 25 lap time the sources disagree on, 7 missing lap |
| 2023 | Singapore | 15 | 1 lap with no start, 1 lap with no time |
| 2023 | Suzuka | 16 | 1 lap with no start, 1 lap with no time |
| 2023 | Mexico City | 19 | 1 lap time against the clock, 1 lap with no start, 1 lap with no time |
| 2023 | Las Vegas | 21 | none |
| 2023 | Yas Marina Circuit | 22 | none |
| 2023 | Interlagos | 20 | 2 lap time against the clock |
| 2023 | Austin | 18 | 4 lap with no start, 4 lap with no time |
| 2023 | Lusail | 17 | 1 lap with no start, 1 lap with no time |
| 2024 | Sakhir | 1 | none |
| 2024 | Jeddah | 2 | none |
| 2024 | Melbourne | 3 | 1 lap with no start, 1 lap with no time, 36 stint moved a lap |
| 2024 | Suzuka | 4 | 19 lap time against the clock, 2 lap time the sources disagree on, 1 lap with no time, 1 line crossing misfiled |
| 2024 | Miami | 6 | none |
| 2024 | Imola | 7 | 1 lap with no start, 1 lap with no time |
| 2024 | Monte Carlo | 8 | 16 lap with no time, 23 stint moved a lap |
| 2024 | Montreal | 9 | 3 line crossing misfiled, 41 stint moved a lap |
| 2024 | Catalunya | 10 | 1 lap with no start, 1 lap with no time |
| 2024 | Spielberg | 11 | 1 lap with no start, 1 lap with no time |
| 2024 | Silverstone | 12 | 1 lap with no start, 1 lap with no time |
| 2024 | Hungaroring | 13 | 1 lap with no start, 1 lap with no time |
| 2024 | Spa-Francorchamps | 14 | 4 tyre change with no stop |
| 2024 | Zandvoort | 15 | 1 lap with no start, 1 lap with no time |
| 2024 | Monza | 16 | none |
| 2024 | Baku | 17 | 2 lap with no start, 2 lap with no time |
| 2024 | Singapore | 18 | none |
| 2024 | Austin | 19 | 1 lap with no start, 1 lap with no time |
| 2024 | Mexico City | 20 | 1 lap with no start, 1 lap with no time |
| 2024 | Interlagos | 21 | 1 lap with no start, 1 lap with no time, 1 official stop OpenF1 lacks, 1 pit row with no stop, 1 tyre change with no stop |
| 2024 | Las Vegas | 22 | 1 lap with no start, 1 lap with no time |
| 2024 | Lusail | 23 | 4 pit clock off the line |
| 2024 | Yas Marina Circuit | 24 | none |
| 2024 | Shanghai | 5 | 1 lap with no start, 1 lap with no time |
| 2025 | Melbourne | 1 | 80 stint moved a lap, 2 stop with no tyre change, 6 tyre change with no stop |
| 2025 | Yas Marina Circuit | 24 | none |
| 2025 | Lusail | 23 | none |
| 2025 | Las Vegas | 22 | 1 tyre change with no stop |
| 2025 | Interlagos | 21 | 1 pit clock off the line |
| 2025 | Mexico City | 20 | 1 pit clock off the line |
| 2025 | Austin | 19 | none |
| 2025 | Singapore | 18 | none |
| 2025 | Baku | 17 | none |
| 2025 | Monza | 16 | none |
| 2025 | Zandvoort | 15 | 5 line crossing misfiled, 1 official stop OpenF1 lacks, 1 pit row with no stop, 1 tyre change with no stop |
| 2025 | Hungaroring | 14 | none |
| 2025 | Spa-Francorchamps | 13 | 6 stop with no tyre change, 20 tyre change with no stop |
| 2025 | Silverstone | 12 | 7 line crossing misfiled, 1 pit clock off the line |
| 2025 | Spielberg | 11 | none |
| 2025 | Montreal | 10 | 82 stint moved a lap |
| 2025 | Catalunya | 9 | 2 pit clock off the line, 1 pit row with no stop, 1 stop missing from the pit table |
| 2025 | Monte Carlo | 8 | 39 stint moved a lap, 1 stop with no tyre change |
| 2025 | Imola | 7 | none |
| 2025 | Shanghai | 2 | none |
| 2025 | Suzuka | 3 | 1 pit clock off the line |
| 2025 | Sakhir | 4 | 1 lap time against the clock, 1 lap time the sources disagree on, 3 line crossing misfiled |
| 2025 | Jeddah | 5 | none |
| 2025 | Miami | 6 | 1 lap 1 of no car has a start |
| 2026 | Melbourne | 1 | 2 lap with no start, 18 pit clock off the line, 32 stint moved a lap, 6 stop missing from the pit table, 10 stop on the wrong lap |
| 2026 | Shanghai | 2 | 2 lap with no start |
| 2026 | Suzuka | 3 | 4 line crossing misfiled |
| 2026 | Miami | 4 | none |
| 2026 | Montreal | 5 | 34 stint moved a lap |
| 2026 | Monte Carlo | 6 | 86 stint moved a lap |
| 2026 | Catalunya | 7 | 1 stop with no tyre change, 1 tyre change with no stop |
| 2026 | Spielberg | 8 | none |
| 2026 | Silverstone | 9 | 1 pit clock off the line |
| 2026 | Spa-Francorchamps | 10 | 1 tyre change with no stop |
| 2026 | Hungaroring | 11 | 1 stop with no tyre change, 1 tyre change with no stop |
| 2026 | Zandvoort | 12 | 1 lap time against the clock, 3 lap time the sources disagree on, 1 lap with no time, 1 official stop OpenF1 lacks, 1 pit row with no stop, 1 tyre change with no stop |
| 2026 | Monza | 13 | none |
| 2026 | Madring | 14 | none |
| 2026 | Baku | 15 | none |
| 2026 | Singapore | 17 | 3 stop with no tyre change, 3 tyre change with no stop |
| 2026 | Austin | 18 | 1 stop with no tyre change, 1 tyre change with no stop |
| 2026 | Mexico City | 19 | 1 compound unknown, 4 pit clock off the line, 9 pit row with no stop, 2 stop with no tyre change, 2 tyre change with no stop |
| 2026 | Interlagos | 20 | 3 line crossing misfiled, 1 pit clock off the line, 1 stop with no tyre change, 1 tyre change with no stop |
| 2026 | Las Vegas | 21 | 1 lap with no start, 1 lap with no time, 1 official stop OpenF1 lacks, 1 pit row with no stop, 1 stop with no tyre change, 2 tyre change with no stop |
| 2026 | Lusail | 22 | 14 lap time the sources disagree on, 8 missing lap |
| 2026 | Yas Marina Circuit | 23 | 1 stop with no tyre change, 1 tyre change with no stop |
| 2026 | Kuala Lumpur | 16 | 6 stint moved a lap, 25 stop with no tyre change, 27 tyre change with no stop |
