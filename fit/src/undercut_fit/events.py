"""What happens to a race besides pace: stops, safety cars, retirements and overtakes."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from undercut_fit.laps import (
    REFERENCE_LAPS,
    Floats,
    RaceFile,
    cautions,
    gaps_ahead,
    is_green,
    is_racing,
)
from undercut_fit.pace import EFFECTS, Belief, RaceFit

WAIT_MS = 120_000
"""Longer in the pit lane than this is a red flag or a garage, not a stop."""

USUAL_LOSS = Belief(22.0, 3.0)
"""Where a circuit's pit loss starts from: 19 to 27 s covers nearly every track."""

CLOSE_S = 1.5
"""Within this at the line, the car behind might pass on the next lap."""


@dataclass(frozen=True)
class Stop:
    """One stop: what it cost against staying out, and what the track was doing."""

    loss_s: float
    status: str


def stops(race: RaceFile) -> list[Stop]:
    """Measure each stop: its in-lap and out-lap against what the cars that stayed out lapped at."""
    laps: dict[int, dict[int, dict[str, Any]]] = {}
    for car in race["cars"]:
        for lap in car["laps"]:
            laps.setdefault(lap["n"], {})[car["number"]] = lap
    usual = {}
    for number, field in laps.items():
        times = [
            lap["time_ms"]
            for lap in field.values()
            if lap["time_ms"] and not lap.get("in") and not lap.get("out")
        ]
        # With fewer than four left out there, the ones out there are the odd ones.
        if len(times) >= 4:  # noqa: PLR2004
            usual[number] = float(np.median(times))
    slow = cautions(race)
    found = []
    for car in race["cars"]:
        mine = {lap["n"]: lap for lap in car["laps"]}
        for number, into in mine.items():
            out = mine.get(number + 1)
            if not into.get("in") or out is None or into.get("entry_ms") is None:
                continue
            if not {number, number + 1} <= usual.keys() or not into["time_ms"]:
                continue
            if into["exit_ms"] - into["entry_ms"] > WAIT_MS or not out["time_ms"]:
                continue
            before = [
                mine[n]["time_ms"] - usual[n]
                for n in range(number - 4, number)
                if n in mine and n in usual and mine[n]["time_ms"] and not mine[n].get("out")
            ]
            offset = 2 * float(np.median(before)) if before else 0.0
            loss = into["time_ms"] + out["time_ms"] - usual[number] - usual[number + 1] - offset
            status = next((s for a, b, s in slow if a <= into["entry_ms"] < b), "green")
            found.append(Stop(loss / 1000, status))
    return found


def pit_loss(races: Sequence[RaceFile], circuit: str) -> tuple[Belief, float]:
    """Say what a green stop costs at a circuit, and how far one stop is from the next."""
    by_race = []
    spread = []
    for race in races:
        green = np.array([s.loss_s for s in stops(race) if s.status == "green"])
        if len(green) < 5:  # noqa: PLR2004
            continue
        # A slow stop is a stop gone wrong, not what a team plans on: hence the median.
        middle = float(np.median(green))
        near = 1.4826 * float(np.median(np.abs(green - middle)))
        spread.append(near)
        by_race.append((race["circuit"], middle, near / np.sqrt(len(green))))
    usual = USUAL_LOSS
    if len(by_race) >= 5:  # noqa: PLR2004
        everywhere = np.array([m for _, m, _ in by_race])
        usual = Belief(float(np.median(everywhere)), max(1.5, float(np.std(everywhere))))
    weight, total = 1 / usual.sd**2, usual.mean / usual.sd**2
    for name, middle, error in by_race:
        if name == circuit:
            # One circuit's loss moves by about a second from year to year (speed limit, layout).
            part = 1 / (error**2 + 1.0)
            weight, total = weight + part, total + part * middle
    sd = float(np.median(spread)) if spread else 1.5
    return Belief(float(total / weight), float(np.sqrt(1 / weight))), sd


def slow_stops(races: Sequence[RaceFile]) -> tuple[float, float]:
    """How often a stop goes wrong (over 5 s lost beyond the race's usual), and by how much."""
    over: list[float] = []
    count = 0
    for race in races:
        green = np.array([s.loss_s for s in stops(race) if s.status == "green"])
        if len(green) >= 5:  # noqa: PLR2004
            beyond = green - np.median(green)
            # Over 30 s lost is damage or a penalty served, which the retirements stand for.
            count += len(green)
            over += [float(b) for b in beyond if 5 < b < 30]  # noqa: PLR2004
    if not over:
        return 0.05, 10.0
    return len(over) / count, float(np.mean(over))


def caution_discount(races: Sequence[RaceFile], status: str, start: float) -> float:
    """Price a stop under a caution as a share of a green one at the same race."""
    shares = []
    for race in races:
        all_stops = stops(race)
        green = [s.loss_s for s in all_stops if s.status == "green"]
        slowed = [s.loss_s for s in all_stops if s.status == status]
        if len(green) >= 5 and slowed:  # noqa: PLR2004
            shares += [loss / float(np.median(green)) for loss in slowed]
    # Double-stacked and unlucky stops sit far out: a median, leaning on ten stops at `start`.
    inside = [s for s in shares if 0.2 < s < 1.5]  # noqa: PLR2004
    return float(np.median(inside + [start] * 10))


@dataclass(frozen=True)
class Cautions:
    """How often the race is slowed, for how long and how much."""

    per_lap: float
    laps: float
    """How long one lasts, counted in laps at racing speed."""
    laps_sd: float
    lap_factor: float


_PRIOR_RACES = 6.0
"""A circuit's own caution count is weighed against the average of all circuits as if the average
had been seen there in this many races."""


def caution_odds(races: Sequence[RaceFile], circuit: str, status: str) -> Cautions:
    """Odds of a safety car, virtual safety car or red flag starting on any one racing lap."""
    seen = {True: [0.0, 0.0], False: [0.0, 0.0]}
    lengths: list[float] = []
    factors: list[float] = []
    for race in races:
        leader = _leader_laps(race)
        usual = float(np.median([t for _, t in leader.values()]))
        # Lap 1 cautions come from the start, which the engine never has to foresee.
        later = [(a, b) for a, b in _periods(race, status) if a > leader[min(leader)][0]]
        here = seen[race["circuit"] == circuit]
        here[0] += len(later)
        here[1] += race["laps"]
        flag = max(end for end, _ in leader.values())
        for a, b in later:
            inside = [t for end, t in leader.values() if a < end - t / 2 < b]
            factors += [t / usual for t in inside]
            if b < flag:  # one the race ended behind says only how long it had lasted by then
                lengths.append((b - a) / usual)
    events = seen[True][0] + seen[False][0]
    exposure = seen[True][1] + seen[False][1]
    average = (events + 0.5) / (exposure + 50)
    weight = _PRIOR_RACES * REFERENCE_LAPS
    rate = (seen[True][0] + average * weight) / (seen[True][1] + weight)
    enough = len(lengths) >= 5  # noqa: PLR2004
    return Cautions(
        rate,
        float(np.mean(lengths)) if enough else 4.0,
        float(np.std(lengths)) if enough else 2.0,
        float(np.median(factors)) if factors else 1.4,
    )


def _periods(race: RaceFile, status: str) -> list[tuple[int, int]]:
    """List when the race was slowed this way; a safety car on its way in is still out."""
    found: list[tuple[int, int]] = []
    for a, b, seen in cautions(race):
        if seen.removesuffix("_ending") != status:
            continue
        if found and a - found[-1][1] < 1_000:  # noqa: PLR2004
            found[-1] = (found[-1][0], b)
        else:
            found.append((a, b))
    return found


def _leader_laps(race: RaceFile) -> dict[int, tuple[int, int]]:
    """Take the first car over the line each lap: when, and the lap's length."""
    ends: dict[int, int] = {}
    for car in race["cars"]:
        for lap in car["laps"]:
            ends[lap["n"]] = min(lap["end_ms"], ends.get(lap["n"], 2**62))
    return {
        n: (ends[n], ends[n] - (ends.get(n - 1, 0)))
        for n in sorted(ends)
        if n == 1 or n - 1 in ends
    }


def retirement_odds(races: Sequence[RaceFile]) -> float:
    """Odds that a running car stops for good on any one lap after the first."""
    out = laps = 0
    for race in races:
        done = {r["number"]: r["laps"] for r in race["result"]}
        gone = {r["number"] for r in race["result"] if r["status"] in _RETIRED}
        for car in race["cars"]:
            run = done.get(car["number"], 0)
            laps += max(0, run - 1)
            out += car["number"] in gone and run > 0
    return (out + 1) / (laps + 700)


_RETIRED = frozenset({"Retired", "Accident", "Collision", "Engine", "Gearbox", "Disqualified"})


@dataclass(frozen=True)
class Passing:
    """Odds of passing the car ahead on one lap: `1 / (1 + exp(-(ease + bite x advantage)))`."""

    ease: float
    bite: float


def chances(race: RaceFile, fit: RaceFit) -> list[tuple[float, bool]]:
    """Every lap a car spent within reach of the next: its pace advantage, and whether it passed."""
    slow = cautions(race)
    ahead = gaps_ahead(race)
    laps = {(lap["n"], c["number"]): lap for c in race["cars"] for lap in c["laps"]}
    found = []
    for (number, car), (rival, gap_ms) in ahead.items():
        if gap_ms > CLOSE_S * 1000 or not {car, rival} <= fit.cars.keys():
            continue
        mine, theirs = laps.get((number + 1, car)), laps.get((number + 1, rival))
        if mine is None or theirs is None:
            continue
        if not all(is_racing(lap) and is_green(lap, slow) for lap in (mine, theirs)):
            continue
        advantage = pace_of(fit, race, rival, theirs) - pace_of(fit, race, car, mine)
        found.append((advantage, mine["end_ms"] < theirs["end_ms"]))
    return found


def pace_of(fit: RaceFit, race: RaceFile, car: int, lap: dict[str, Any]) -> float:
    """Say what the fit expects a lap to take in clear air, on a 90 s lap."""
    effect: dict[str, float] = dict(zip(EFFECTS, fit.effects.tolist(), strict=True))
    age = lap["age"] * REFERENCE_LAPS / race["laps"]
    offset = {"SOFT": effect["soft"], "HARD": effect["hard"]}.get(lap["tyre"], 0.0)
    wear = effect[f"wear_{lap['tyre'].lower()}"] * float(age)
    return float(fit.cars[car]) + offset + wear


def passing(
    chances_by_race: Sequence[tuple[str, list[tuple[float, bool]]]], circuit: str
) -> Passing:
    """Fit the odds of a pass: one `bite` everywhere, and an `ease` each circuit pulls its way."""
    circuits = sorted({c for c, _ in chances_by_race})
    rows = [(circuits.index(c), a, p) for c, seen in chances_by_race for a, p in seen]
    if len(rows) < 200:  # noqa: PLR2004
        return Passing(-2.0, 1.0)
    where = np.array([r[0] for r in rows])
    advantage = np.clip(np.array([r[1] for r in rows]), -3, 3)
    passed = np.array([r[2] for r in rows], dtype=float)
    # Columns: ease, bite, then each circuit's own pull, held near zero by a prior of sd 0.7.
    x = np.zeros((len(rows), 2 + len(circuits)))
    x[:, 0], x[:, 1] = 1, advantage
    x[np.arange(len(rows)), 2 + where] = 1
    hold = np.diag([1e-6, 1e-6] + [1 / 0.7**2] * len(circuits))
    beta: Floats = np.zeros(x.shape[1])
    for _ in range(30):
        odds = 1 / (1 + np.exp(-(x @ beta)))
        slope = x.T @ (passed - odds) - hold @ beta
        curve = (x * (odds * (1 - odds))[:, None]).T @ x + hold
        step = np.linalg.solve(curve, slope)
        beta = beta + step
        if np.abs(step).max() < 1e-9:  # noqa: PLR2004
            break
    pull = float(beta[2 + circuits.index(circuit)]) if circuit in circuits else 0.0
    return Passing(float(beta[0]) + pull, float(beta[1]))
