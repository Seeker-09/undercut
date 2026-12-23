"""What moves a lap time: fuel and track, tyre compound and tyre wear, race by race, then pooled.

One race gives a least-squares fit of `car + trend x laps to go + compound + wear x tyre age`. The
trend is fuel burning off and the track gaining grip: both run with the lap number, so a race
cannot tell them apart, and leaving either out would hide the wear (the classic trap). Wear is told
from the trend only because cars run tyres of different ages on the same lap.

Races are then pooled: a circuit's own past races count for as much as the data says they should,
and a circuit with none gets the average, with a range to match.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from undercut_fit.laps import (
    REFERENCE_LAP_S,
    REFERENCE_LAPS,
    SLICKS,
    Floats,
    Laps,
    RaceFile,
    clean,
    was_wet,
)

EFFECTS = ("trend", "soft", "hard", "wear_soft", "wear_medium", "wear_hard")
"""What the pooled model holds, in order; compounds are measured against the medium."""

MIN_LAPS = 150
"""Fewer clean laps than this (a wet race, mostly) and a race says nothing worth pooling."""

USELESS_SD = 0.5
"""An effect known no better than this in a race was not run there (no softs, say)."""

WEAR_KNOWN_SD = 0.03
"""A race that knows its wear no better than this says nothing about how compounds go together."""

OLD_RULES_SD = {"trend": 0.015, "soft": 0.2, "hard": 0.2, "wear": 0.02}
"""How far the 2026 rules may have moved each effect, all at once: other cars, other tyres
(seconds on a 90 s lap). About three times what an ordinary winter did between 2023 and 2025."""


@dataclass(frozen=True)
class RaceFit:
    """One race's effects and how well it knew them."""

    race: str
    circuit: str
    season: int
    effects: Floats
    sd: Floats
    noise_s: float
    stint_s: float
    cars: dict[int, float]
    """Each car's pace on mediums at mid-race, in seconds on a 90 s lap."""


@dataclass(frozen=True)
class Belief:
    """A mean and how unsure it is."""

    mean: float
    sd: float


def design(laps: Laps, race_laps: int) -> tuple[Floats, Floats, list[int]]:
    """Lay out the regression: one column per car, then `EFFECTS`; times on a 90 s lap."""
    cars = sorted({int(c) for c in laps.car})
    scale = REFERENCE_LAPS / race_laps
    x = np.zeros((len(laps), len(cars) + len(EFFECTS)))
    x[np.arange(len(laps)), np.searchsorted(cars, laps.car)] = 1
    first = len(cars)
    x[:, first] = (race_laps / 2 - laps.number) * scale
    x[:, first + 1] = laps.tyre == SLICKS.index("SOFT")
    x[:, first + 2] = laps.tyre == SLICKS.index("HARD")
    for k in range(len(SLICKS)):
        x[:, first + 3 + k] = np.where(laps.tyre == k, laps.age * scale, 0.0)
    return x, laps.time_s * REFERENCE_LAP_S / laps.base_s, cars


def fit_race(race: RaceFile) -> RaceFit | None:
    """Fit one race; None when it was wet or had too few clean laps."""
    if was_wet(race):
        return None
    laps = clean(race)
    if len(laps) < MIN_LAPS:
        return None
    x, y, cars = design(laps, race["laps"])
    # A whisper of a prior, so an effect the race never showed comes out unknown, not infinite.
    normal = x.T @ x + np.diag([1e-6] * len(cars) + [1e-3] * len(EFFECTS))
    solution = np.linalg.solve(normal, x.T @ y)
    left = y - x @ solution
    spread = float(1.4826 * np.median(np.abs(left)))
    # Laps of one stint rise and fall together, so they are worth fewer than their number.
    stint_sd, share = _stint_spread(laps, left)
    sd = np.sqrt(np.diag(np.linalg.inv(normal))) * spread * share
    first = len(cars)
    return RaceFit(
        race["id"],
        race["circuit"],
        race["season"],
        solution[first:],
        sd[first:],
        spread,
        stint_sd,
        dict(zip(cars, map(float, solution[:first]), strict=True)),
    )


def _stint_spread(laps: Laps, left: Floats) -> tuple[float, float]:
    """How far whole stints sit off the fit, and how much that widens every error bar."""
    # A stint is a run of laps on one car with one set: lap number less tyre age stays the same.
    keys = np.stack([laps.car, laps.tyre, laps.number - laps.age], axis=1)
    _, stint = np.unique(keys, axis=0, return_inverse=True)
    stint = stint.reshape(-1)
    count = np.bincount(stint)
    mean = np.bincount(stint, weights=left) / count
    big = count >= 5  # noqa: PLR2004 (a stint of a lap or two is all noise)
    if big.sum() < 3:  # noqa: PLR2004
        return 0.0, 1.0
    within = float(np.mean((left - mean[stint])[big[stint]] ** 2))
    between = max(0.0, float(np.var(mean[big])) - within * float(np.mean(1 / count[big])))
    inside = between / (between + within)
    return float(np.sqrt(between)), float(np.sqrt(1 + (np.mean(count[big]) - 1) * inside))


def pool(fits: Sequence[RaceFit], circuit: str, season: int) -> dict[str, Belief]:
    """Believe about a race at `circuit` what the earlier races say, its own past ones the most."""
    return {
        name: _pool_one(fits, i, circuit, season, OLD_RULES_SD[name.split("_")[0]])
        for i, name in enumerate(EFFECTS)
    }


def wears_alike(fits: Sequence[RaceFit]) -> float:
    """How far a track that is hard on mediums is hard on hards too: 0 not at all, 1 wholly."""
    medium, hard = EFFECTS.index("wear_medium"), EFFECTS.index("wear_hard")
    both = [f for f in fits if max(f.sd[medium], f.sd[hard]) < WEAR_KNOWN_SD]
    if len(both) < 10:  # noqa: PLR2004
        return 0.0
    seen = np.corrcoef([f.effects[medium] for f in both], [f.effects[hard] for f in both])
    return float(np.clip(seen[0, 1], 0.0, 0.9))


def _pool_one(
    fits: Sequence[RaceFit], i: int, circuit: str, season: int, old_rules: float
) -> Belief:
    known = [f for f in fits if f.sd[i] < USELESS_SD]
    if len(known) < 3:  # noqa: PLR2004
        return Belief(0.0, USELESS_SD)
    y = np.array([f.effects[i] for f in known])
    var = np.array([f.sd[i] ** 2 for f in known])
    ours = np.array([(f.season >= 2026) == (season >= 2026) for f in known])  # noqa: PLR2004
    between = _between(y, var, ours)
    weight = 1 / (var + between)
    # The rules reset moved every race before it by the same unknown step. So a hundred of them
    # pin down the old cars, and still leave the whole step in doubt for the new ones.
    means, sures = [], []
    off = np.zeros(len(y))
    for era, step in ((ours, 0.0), (~ours, old_rules)):
        if era.any():
            mean = float(np.sum((weight * y)[era]) / np.sum(weight[era]))
            means.append(mean)
            sures.append(1 / (1 / float(np.sum(weight[era])) + step**2))
            off[era] = y[era] - mean
    mean = float(np.dot(means, sures) / np.sum(sures))
    known_to = 1 / float(np.sum(sures))
    here = np.array([f.circuit == circuit for f in known])
    alike = _alike([f.circuit for f in known], off, between)
    if not here.any() or alike == 0.0:
        return Belief(mean, float(np.sqrt(between + known_to)))
    # The circuit's own races share a part of their distance from the average: shrink it.
    n = int(here.sum())
    cov = between * (alike + (1 - alike) * np.eye(n)) + np.diag(var[here])
    gain = np.linalg.solve(cov, np.full(n, between * alike))
    return Belief(
        mean + float(gain @ off[here]),
        float(np.sqrt(between - between * alike * gain.sum() + known_to)),
    )


def _between(y: Floats, var: Floats, ours: NDArray[np.bool_]) -> float:
    """How much races under one set of rules truly differ, beyond their own error (Paule-Mandel)."""
    eras = [era for era in (ours, ~ours) if era.any()]
    low, high = 0.0, float(np.var(y)) * 4 + 1e-9

    def excess(between: float) -> float:
        weight = 1 / (var + between)
        spread = 0.0
        for era in eras:
            mean = np.sum((weight * y)[era]) / np.sum(weight[era])
            spread += float(np.sum((weight * (y - mean) ** 2)[era]))
        return spread - (len(y) - len(eras))

    if excess(0.0) <= 0:
        return 0.0
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if excess(middle) > 0 else (low, middle)
    return (low + high) / 2


def _alike(circuits: list[str], off: Floats, between: float) -> float:
    """How much of races' differences belongs to the circuit: 0 none, 1 all."""
    products = [
        off[a] * off[b]
        for a in range(len(circuits))
        for b in range(a)
        if circuits[a] == circuits[b]
    ]
    if len(products) < 3 or between <= 0:  # noqa: PLR2004
        return 0.0
    # A handful of pairs is weak evidence: pulled towards none by five pairs' worth of nothing.
    share = float(np.sum(products)) / between / (len(products) + 5)
    return min(max(share, 0.0), 0.95)
