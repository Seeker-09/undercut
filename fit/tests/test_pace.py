"""The pace fit recovers what a made-up race was built from, and pools races sensibly."""

from typing import Any

import numpy as np
import pytest

from undercut_fit import laps, pace

TRUE = {"trend": 0.05, "soft": -0.5, "hard": 0.3, "SOFT": 0.12, "MEDIUM": 0.07, "HARD": 0.03}


def made_up_race(
    seed: int = 1, race_laps: int = 57, base: float = 90.0, **true: float
) -> dict[str, Any]:
    """Twelve cars, a minute's racing apart, each on a one- or two-stop with its own pace."""
    t = TRUE | true
    rng = np.random.default_rng(seed)
    cars = []
    for number in range(1, 13):
        first, second = [("MEDIUM", "HARD"), ("SOFT", "HARD"), ("HARD", "MEDIUM")][number % 3]
        stop = int(rng.integers(12, 30))
        clock, rows = number * 5000.0, []
        for n in range(1, race_laps + 1):
            tyre = first if n <= stop else second
            age = n - 1 if n <= stop else n - stop - 1
            scale = 57 / race_laps
            time = 90 + 0.1 * number + t["trend"] * (race_laps / 2 - n) * scale
            time += {"SOFT": t["soft"], "HARD": t["hard"]}.get(tyre, 0.0) + t[tyre] * age * scale
            time = (time + rng.normal(0, 0.2)) * base / 90
            row: dict[str, Any] = {"n": n, "tyre": tyre, "age": age}
            if n == stop:
                row["in"] = True
                time += 4
            if n == stop + 1:
                row["out"] = True
                time += 18
            clock += time * 1000
            if n == stop:
                row |= {"entry_ms": round(clock) - 4_000, "exit_ms": round(clock) + 18_000}
            if n == stop + 1:
                row["new_tyres"] = True
            rows.append(row | {"end_ms": round(clock), "time_ms": round(time * 1000)})
        cars.append({"number": number, "grid": number, "laps": rows})
    return {
        "id": f"2026-{seed:02d}",
        "circuit": "Test",
        "season": 2026,
        "laps": race_laps,
        "cars": cars,
        "track": [{"t_ms": 0, "status": "green"}],
    }


@pytest.mark.parametrize(("race_laps", "base"), [(57, 90.0), (78, 75.0), (44, 106.0)])
def test_a_made_up_races_effects_come_back(race_laps: int, base: float) -> None:
    fit = pace.fit_race(made_up_race(race_laps=race_laps, base=base))
    assert fit is not None
    expected = [TRUE[k] for k in ("trend", "soft", "hard", "SOFT", "MEDIUM", "HARD")]
    # The base lap is the race's median, not 90 s of the maker's, so a hair of scale is allowed.
    assert fit.effects == pytest.approx(expected, abs=0.09)
    assert fit.effects[[0, 4, 5]] == pytest.approx([0.05, 0.07, 0.03], abs=0.012)
    assert fit.cars[12] - fit.cars[1] == pytest.approx(1.1, abs=0.15)


def test_leaving_the_trend_out_would_hide_the_wear() -> None:
    race = made_up_race()
    clean = laps.clean(race)
    x, y, cars = pace.design(clean, 57)
    without = np.delete(x, len(cars), axis=1)
    wear_medium = np.linalg.lstsq(without, y, rcond=None)[0][len(cars) + 3]
    assert wear_medium < 0.04, "the trap this model exists to avoid: 0.07 looks like half of it"


def test_laps_behind_a_safety_car_and_in_traffic_are_left_out() -> None:
    race = made_up_race()
    everything = len(laps.clean(race))
    race["track"] += [{"t_ms": 900_000, "status": "sc"}, {"t_ms": 1_200_000, "status": "green"}]
    assert len(laps.clean(race)) < everything - 12 * 3
    close = made_up_race()
    for lap, ahead in zip(close["cars"][1]["laps"], close["cars"][0]["laps"], strict=True):
        lap["end_ms"] = ahead["end_ms"] + 800
    assert 2 not in laps.clean(close).car


def test_a_wet_race_is_not_fitted() -> None:
    race = made_up_race()
    for car in race["cars"]:
        for lap in car["laps"]:
            lap["tyre"] = "INTERMEDIATE"
    assert pace.fit_race(race) is None


def fit_of(value: float, circuit: str, season: int = 2026, sd: float = 0.005) -> pace.RaceFit:
    effects = np.full(len(pace.EFFECTS), value)
    return pace.RaceFit("r", circuit, season, effects, np.full(len(effects), sd), 0.3, 0.1, {})


def test_a_new_circuit_gets_the_average_and_a_range_as_wide_as_races_differ() -> None:
    fits = [fit_of(v, f"c{i}") for i, v in enumerate([0.02, 0.04, 0.06, 0.08, 0.10])]
    belief = pace.pool(fits, "new", 2026)["wear_hard"]
    assert belief.mean == pytest.approx(0.06, abs=0.001)
    assert belief.sd == pytest.approx(0.035, abs=0.008)


def test_a_circuit_leans_on_its_own_past_when_circuits_differ() -> None:
    fits = [fit_of(v, c) for c, v in zip("aabbccdd", [2, 2, 5, 5, 8, 8, 11, 11], strict=True)]
    fits = [fit_of(float(f.effects[0]) / 100, f.circuit) for f in fits]
    here, elsewhere = (pace.pool(fits, c, 2026)["trend"] for c in ("a", "new"))
    assert here.mean < 0.045 < elsewhere.mean
    assert here.sd < elsewhere.sd


def test_a_race_under_the_old_rules_counts_for_less() -> None:
    fits = [fit_of(0.10, f"o{i}", season=2025) for i in range(5)]
    fits += [fit_of(0.05, f"n{i}") for i in range(5)]
    assert pace.pool(fits, "new", 2026)["wear_soft"].mean < 0.07


def test_an_effect_a_race_never_showed_is_left_out_of_the_pool() -> None:
    fits = [fit_of(0.05, f"c{i}") for i in range(4)] + [fit_of(9.0, "c9", sd=14.0)]
    assert pace.pool(fits, "new", 2026)["soft"].mean == pytest.approx(0.05)


def test_a_hundred_old_races_leave_the_new_rules_in_doubt() -> None:
    """The rules moved every old race by the same step, so more of them cannot shrink it."""
    values = np.random.default_rng(3).normal(0.06, 0.005, 100)
    old = [fit_of(float(v), f"o{i}", season=2024) for i, v in enumerate(values)]
    step = pace.OLD_RULES_SD["wear"]
    assert pace.pool(old, "new", 2026)["wear_hard"].sd > 0.9 * step
    assert pace.pool(old, "new", 2025)["wear_hard"].sd < 0.2 * step
    # A few races under the new rules settle what a hundred old ones could not.
    later = pace.pool(old + [fit_of(0.02, f"n{i}") for i in range(6)], "new", 2026)["wear_hard"]
    assert later.mean == pytest.approx(0.02, abs=0.005)
    assert later.sd < 0.3 * step


def test_how_compounds_wear_together_is_measured() -> None:
    def fits(hard: list[float]) -> list[pace.RaceFit]:
        out = []
        for i, wear in enumerate(hard):
            fit = fit_of(0.05, f"c{i}")
            fit.effects[pace.EFFECTS.index("wear_medium")] = 0.01 * i
            fit.effects[pace.EFFECTS.index("wear_hard")] = wear
            out.append(fit)
        return out

    together = [0.005 * i for i in range(12)]
    assert pace.wears_alike(fits(together)) == pytest.approx(0.9)
    assert pace.wears_alike(fits(together[::-1])) == 0.0
    assert pace.wears_alike(fits(together[:5])) == 0.0
