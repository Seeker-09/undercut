"""The one parameter file: everything the engine believes before a race, and what it is based on.

One file per race, fitted only on races run before it, so the engine judging a race never learned
from it. The engine checks the date again when it loads the file.
"""

import json
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from undercut_fit import doubt, events, pace, policy
from undercut_fit.cache import REPO, Store
from undercut_fit.export import rules
from undercut_fit.laps import SLICKS, RaceFile
from undercut_fit.snapshot import snapshot_hash

SCHEMA = 1
LIFE_PERCENTILE = 97.5
CLIFF_S = 0.05
"""Past a tyre's life each lap costs this much more than the last, on a 90 s lap. A guess and
marked as one: teams stop before the cliff, so public laps never show it (docs/learn/step-3.md)."""

type Params = dict[str, Any]


def races(store: Store) -> list[RaceFile]:
    """Read every race file, oldest first."""
    found = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in (store.cache / "races").glob("*.json")
    ]
    return sorted(found, key=lambda r: (str(r["date"]), str(r["id"])))


def before(all_races: Sequence[RaceFile], race: RaceFile) -> list[RaceFile]:
    """Take the races run before this one: the only ones its parameters may learn from."""
    return [r for r in all_races if r["date"] < race["date"]]


def fit(race: RaceFile, past: Sequence[RaceFile], season: Params) -> Params:
    """Fit what to believe going into `race` from `past` alone."""
    late = [r["id"] for r in past if r["date"] >= race["date"]]
    if late:
        msg = f"{race['id']} may not learn from {', '.join(late)}: not run before it"
        raise ValueError(msg)
    fits = {r["id"]: f for r in past if (f := pace.fit_race(r)) is not None}
    circuit = race["circuit"]
    pooled = pace.pool(list(fits.values()), circuit, race["season"])
    loss, spread = events.pit_loss(past, circuit)
    slow_share, slow_extra = events.slow_stops(past)
    chances = [(r["circuit"], events.chances(r, fits[r["id"]])) for r in past if r["id"] in fits]
    passing = events.passing(chances, circuit)
    per_slot, car_sd = grid_pace(past, fits)
    event = season.get("events", {}).get(race["name"], {})
    return {
        "schema": SCHEMA,
        "race": race["id"],
        "circuit": circuit,
        "season": race["season"],
        "fitted_through": max((r["date"] for r in past), default=""),
        "fitted_on": len(past),
        "data": snapshot_hash([[r["id"], r["inputs"]] for r in past]),
        "pace": {name: {"mean": b.mean, "sd": b.sd} for name, b in pooled.items()}
        | {
            "noise_s": _middle([f.noise_s for f in fits.values()], 0.4),
            "stint_s": _middle([f.stint_s for f in fits.values()], 0.1),
            "wear_alike": pace.wears_alike(list(fits.values())),
            "learning": doubt.WARY,
        },
        "tyres": {"life": lives(past), "cliff_s": CLIFF_S},
        "stop": {
            "loss_s": {"mean": loss.mean, "sd": loss.sd},
            "spread_s": spread,
            "slow_share": slow_share,
            "slow_extra_s": slow_extra,
            "under_sc": events.caution_discount(past, "sc", 0.5),
            "under_vsc": events.caution_discount(past, "vsc", 0.6),
        },
        "cautions": {
            status: vars(events.caution_odds(past, circuit, status))
            for status in ("sc", "vsc", "red")
        },
        "field": {
            "retire_per_lap": events.retirement_odds(past),
            "grid_s": per_slot,
            "car_sd": car_sd,
            "pass_ease": passing.ease,
            "pass_bite": passing.bite,
        },
        "rules": {
            "points": season["points"],
            "fastest_lap_point": season["fastest_lap_point"],
            "compounds_needed": season["slick_compounds_needed"],
            "sets_needed": event.get("sets_needed", 1),
            "max_laps_on_a_set": event.get("max_laps_on_a_set", 999),
        },
    }


def grid_pace(past: Sequence[RaceFile], fits: dict[str, pace.RaceFit]) -> tuple[float, float]:
    """Say how much slower each grid slot back tends to race, and how far cars sit off that line."""
    slots, paces = [], []
    for race in past:
        if race["id"] not in fits:
            continue
        cars = fits[race["id"]].cars
        grid = {c["number"]: c["grid"] for c in race["cars"] if c["number"] in cars}
        slot = np.array([grid[n] for n in cars], dtype=float)
        time = np.array(list(cars.values()))
        slots.append(slot - slot.mean())
        paces.append(time - time.mean())
    if not slots:
        return 0.06, 0.5
    slot, time = np.concatenate(slots), np.concatenate(paces)
    per_slot = float(slot @ time / (slot @ slot))
    left = time - per_slot * slot
    return per_slot, float(1.4826 * np.median(np.abs(left)))


def lives(past: Sequence[RaceFile]) -> dict[str, float]:
    """How long each compound has been made to last, as a share of a race: 39 stints in 40."""
    found: dict[str, list[float]] = {tyre: [] for tyre in SLICKS}
    for race in past:
        for car in race["cars"]:
            for lap, then in zip(car["laps"], car["laps"][1:], strict=False):
                if then.get("new_tyres") and lap["tyre"] in found:
                    found[lap["tyre"]].append((lap["age"] + 1) / race["laps"])
    return {
        tyre: float(np.percentile(seen, LIFE_PERCENTILE)) if len(seen) >= 40 else 0.7  # noqa: PLR2004
        for tyre, seen in found.items()
    }


def _middle(values: list[float], default: float) -> float:
    return float(np.median(values)) if values else default


def path_for(race_id: str) -> Path:
    """Name a race's committed parameter file."""
    return REPO / "data" / "params" / f"{race_id}.toml"


def to_toml(params: Params) -> str:
    """Write the parameters: six significant figures, in the order they were built."""
    top = [f"{key} = {_value(v)}" for key, v in params.items() if not isinstance(v, dict)]
    lines = [
        "# Fitted by `uv --directory fit run python -m undercut_fit params`; not edited by hand.",
        *top,
    ]
    for name, table in params.items():
        if isinstance(table, dict):
            lines += ["", f"[{name}]", *(f"{key} = {_value(v)}" for key, v in table.items())]
    return "\n".join(lines) + "\n"


def _value(value: Any) -> str:  # noqa: ANN401 (whatever TOML can hold)
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{k} = {_value(v)}" for k, v in value.items()) + " }"
    if isinstance(value, list):
        return "[" + ", ".join(map(_value, value)) + "]"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        # Enough digits to act on; more would only be the fit's rounding, machine by machine.
        text = f"{value:.6g}"
        return text if any(c in text for c in ".en") else text + ".0"
    if isinstance(value, int):
        return str(value)
    return json.dumps(value)


def write(store: Store, race_ids: Sequence[str]) -> list[str]:
    """Fit and write the parameter file of each race asked for.

    It takes two passes: how far a race's own laps are to be believed and teams' habits are both
    learnt from what the engine makes of earlier races, and for that it needs those races' own
    parameters. The drafts go to a folder of their own: nobody's finished file is overwritten with
    half of one.
    """
    everything = races(store)
    last = max((r["date"] for r in everything if r["id"] in race_ids), default="")
    needed = [r for r in everything if r["date"] <= last]
    earlier = [r["id"] for r in needed if r["date"] < last]
    past = {r["id"]: {p["id"] for p in before(everything, r)} for r in needed}
    fitted = {r["id"]: fit(r, before(everything, r), rules(r["season"])) for r in needed}
    with tempfile.TemporaryDirectory() as folder:
        for race, draft in fitted.items():
            _write(Path(folder) / f"{race}.toml", draft)
        looks = doubt.ask_engine(store, earlier, Path(folder))
        for race, draft in fitted.items():
            draft["pace"]["learning"] = doubt.choose(looks, past[race])
            _write(Path(folder) / f"{race}.toml", draft)
        calls = policy.ask_engine(store, earlier, Path(folder))
    asked = [r["id"] for r in needed if r["id"] in race_ids]
    for race in asked:
        _write(path_for(race), fitted[race] | {"policy": policy.fit(calls, past[race])})
    return asked


def _write(path: Path, params: Params) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(to_toml(params), encoding="utf-8", newline="\n")
