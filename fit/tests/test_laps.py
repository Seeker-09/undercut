"""The clean laps picked here are the ones the engine picks (`crates/engine/src/seen.rs`)."""

import json
from pathlib import Path

from undercut_fit.laps import SLICKS, clean

FIXTURES = Path(__file__).parents[2] / "data" / "fixtures"


def test_both_halves_pick_the_same_clean_laps() -> None:
    """A made-up race with a mistake, a queue, stops, a wet tyre and two cautions in it."""
    race = json.loads((FIXTURES / "clean-laps.race.json").read_text())
    laps = clean(race)
    picked = [
        [int(car), int(lap), SLICKS[tyre], int(age), round(float(time_s) * 1000)]
        for car, lap, tyre, age, time_s in zip(
            laps.car, laps.number, laps.tyre, laps.age, laps.time_s, strict=True
        )
    ]
    assert picked == json.loads((FIXTURES / "clean-laps.json").read_text())
