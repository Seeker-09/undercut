"""Stops, cautions and passes measured on races whose answers are known."""

from typing import Any

import numpy as np
import pytest
from test_pace import made_up_race

from undercut_fit import events


def test_a_stop_costs_what_the_race_was_built_with() -> None:
    losses = [s.loss_s for s in events.stops(made_up_race())]
    assert len(losses) == 12
    # 4 s into the pits and 18 s out of them; the tyres either side move it by under a second.
    assert np.median(losses) == pytest.approx(22, abs=1.2)


def test_a_circuits_loss_leans_on_its_own_races_once_it_has_some() -> None:
    races: list[dict[str, Any]] = [made_up_race(seed=i) | {"circuit": f"c{i}"} for i in range(1, 7)]
    for car in races[0]["cars"]:
        for lap in car["laps"]:
            if lap.get("out"):
                lap["time_ms"] += 6_000
    here, _ = events.pit_loss(races, "c1")
    new, _ = events.pit_loss(races, "new")
    assert here.mean > new.mean + 3
    assert here.sd < new.sd


def test_the_track_at_the_pit_entry_names_the_stop() -> None:
    race = made_up_race()
    entry = next(lap["end_ms"] for lap in race["cars"][0]["laps"] if lap.get("in"))
    race["track"] += [
        {"t_ms": entry - 10_000, "status": "vsc"},
        {"t_ms": entry + 10_000, "status": "green"},
    ]
    assert [s.status for s in events.stops(race)].count("vsc") >= 1


def test_no_cautions_seen_is_rare_not_never() -> None:
    odds = events.caution_odds([made_up_race(seed=i) for i in range(1, 5)], "Test", "sc")
    assert 0 < odds.per_lap < 0.01


def test_a_circuit_with_more_cautions_is_given_better_odds_of_one() -> None:
    races: list[dict[str, Any]] = [
        made_up_race(seed=i) | {"circuit": f"c{i % 2}"} for i in range(1, 9)
    ]
    for race in races[::2]:
        race["track"] += [
            {"t_ms": 2_000_000, "status": "sc"},
            {"t_ms": 2_400_000, "status": "green"},
        ]
    often, seldom = (events.caution_odds(races, c, "sc") for c in ("c1", "c0"))
    assert often.per_lap > 1.3 * seldom.per_lap
    assert often.laps == pytest.approx(4, abs=1)


def test_the_odds_of_a_pass_come_back_and_grow_with_the_advantage() -> None:
    rng = np.random.default_rng(3)

    def lap(ease: float) -> tuple[float, bool]:
        advantage = float(rng.normal(0, 0.7))
        return advantage, bool(rng.random() < 1 / (1 + np.exp(-(ease + 1.5 * advantage))))

    seen = [("easy", [lap(-1.0) for _ in range(3000)]), ("hard", [lap(-3.0) for _ in range(3000)])]
    easy, hard = (events.passing(seen, c) for c in ("easy", "hard"))
    assert easy.bite == pytest.approx(1.5, abs=0.15)
    assert easy.ease == pytest.approx(-1.0, abs=0.2)
    assert hard.ease == pytest.approx(-3.0, abs=0.3)
