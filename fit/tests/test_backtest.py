"""Scoring forecasts: what the scores mean, and what is left out when there is nothing to score."""

import numpy as np
import pytest

from undercut_fit import backtest, export, redraw, stamp
from undercut_fit.laps import Floats, RaceFile


def odds(*shares: float) -> Floats:
    return np.array(shares, dtype=float)


def car(finished: int, places: Floats, soon: float = 0.0) -> backtest.Car:
    return backtest.Car("2026-01", 15, places, places, 1, finished, soon, stopped_soon=False)


def test_a_sure_forecast_scores_how_many_places_it_was_out() -> None:
    sure = odds(1, 0, 0, 0)
    assert car(1, sure).crps(sure) == pytest.approx(0)
    assert car(3, sure).crps(sure) == pytest.approx(2)


def test_a_doubtful_miss_costs_less_than_a_sure_one() -> None:
    sure, unsure = odds(1, 0, 0), odds(0.5, 0, 0.5)
    assert car(3, unsure).crps(unsure) < car(3, sure).crps(sure)


def test_the_simple_guess_moves_a_car_as_cars_near_it_moved() -> None:
    seen = [(1, 0), (2, 1), (15, -9)]
    share = backtest.from_past(seen, place=2, field=20)
    assert share[1] == pytest.approx(0.5, abs=0.01)
    assert share[2] == pytest.approx(0.5, abs=0.01)


def test_a_range_comes_from_drawing_races_not_cars() -> None:
    # A hundred cars in two races that disagree are two opinions, not a hundred.
    races = ["a"] * 50 + ["b"] * 50
    found = redraw.spread(races, [0.0] * 50 + [1.0] * 50)
    assert (found["mean"], found["low"], found["high"]) == (0.5, 0.0, 1.0)


def a_race(season: int) -> RaceFile:
    laps = [{"n": n, "in": n == 20} for n in range(1, 58)]
    return {"id": f"{season}-01", "season": season, "cars": [{"number": 1, "laps": laps}]}


def a_forecast(season: int) -> backtest.Forecast:
    stop = [0] * 58
    stop[24] = 10
    cars = [{"number": 1, "next_stop": stop}]
    return {"race": f"{season}-01", "moment": 15, "lap": 9, "cars": cars}


def test_first_stops_are_set_against_pirellis_window() -> None:
    found = backtest.against_pirelli(2026, [a_forecast(2026)], [a_race(2026)])
    assert found is not None
    # Its 2026 plan for round 1 is a stop between laps 20 and 26.
    assert (found["engine_laps_out"], found["pirelli_laps_out"]) == (4, 3)


def test_a_season_with_no_pirelli_plans_is_not_set_against_them() -> None:
    assert backtest.against_pirelli(2025, [a_forecast(2025)], [a_race(2025)]) is None


def test_a_factor_that_shows_nothing_says_why_it_stays() -> None:
    unshown, shown = {"mean": 0.0, "low": 0.0, "high": 0.1}, {"mean": 0.1, "low": 0.01, "high": 0.2}
    found = {"breakdowns": unshown, "tyre wear": shown, "the moon": unshown}
    lines = backtest._kept(found)  # noqa: SLF001
    assert [line.split(":")[0] for line in lines] == ["- breakdowns", "- the moon"]
    assert backtest.NO_REASON in lines[1]


def test_a_backtest_of_a_moving_target_is_not_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    stamps = iter(["before", "after", "same", "same"])
    monkeypatch.setattr(stamp, "backtest", lambda _: next(stamps))
    monkeypatch.setattr(export, "write_races", lambda *_: None)
    monkeypatch.setattr(backtest, "_run", lambda season: {"season": season})
    with pytest.raises(SystemExit, match="changed while it ran"):
        backtest.run(2026)
    assert backtest.run(2026) == {"made_from": "same", "season": 2026}
