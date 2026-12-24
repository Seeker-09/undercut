"""Score the engine on races it never learnt from, against simpler ways to guess.

Each 2026 race is foretold at five moments with parameters fitted only on the races before it. A
forecast is a full set of odds (how likely each finishing place is), so it is scored as odds: a
sure miss costs more than a doubtful one (the CRPS for places, the Brier score for yes or no).
Races, not cars, are the sample: the ranges come from drawing the races again with replacement.
"""

import json
import subprocess
import tempfile
import tomllib
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from undercut_fit import doubt, export, params, quality, stamp
from undercut_fit.cache import REPO, Store
from undercut_fit.laps import Floats, RaceFile
from undercut_fit.redraw import spread

REPORTS = REPO / "docs" / "reports"
SOON = 8
"""A stop is "soon" within this many laps."""

NEAR = 3
"""The past-races guess reads cars that ran within this many places."""

type Forecast = dict[str, Any]


@dataclass(frozen=True)
class Car:
    """One car at one moment: the odds given, and what happened."""

    race: str
    moment: int
    places: Floats
    past: Floats
    held: int
    finished: int
    soon: float
    stopped_soon: bool

    def crps(self, odds: Floats) -> float:
        """Score odds of each place: 0 is certain and right; for a flat guess, places out."""
        reached = np.arange(1, len(odds) + 1) >= self.finished
        return float(np.sum((np.cumsum(odds) - reached)[:-1] ** 2))

    def top(self, odds: Floats, places: int) -> tuple[float, bool]:
        """Read off the odds of finishing in the first `places`, and whether it did."""
        return float(odds[:places].sum()), self.finished <= places


def ask_engine(races: Sequence[RaceFile], folder: Path | None = None) -> list[Forecast]:
    """Have the engine foretell these races."""
    paths = [str(Store().cache / "races" / f"{r['id']}.json") for r in races]
    command = ["cargo", "run", "-q", "--release", "-p", "undercut-cli", "--", "forecast"]
    command += ["--params-dir", str(folder)] if folder else []
    command += paths
    done = subprocess.run(command, cwd=REPO, check=True, stdout=subprocess.PIPE, text=True)  # noqa: S603
    return [json.loads(line) for line in done.stdout.splitlines() if line]


def order_at(race: RaceFile, lap: int) -> list[int]:
    """List the cars in race order as the leader ends `lap`."""
    now = min((x["end_ms"] for c in race["cars"] for x in c["laps"] if x["n"] == lap), default=0)
    done = []
    for car in race["cars"]:
        laps = [x for x in car["laps"] if x["end_ms"] <= now]
        if laps:
            done.append((-laps[-1]["n"], laps[-1]["end_ms"], car["number"]))
    return [number for _, _, number in sorted(done)]


def moves(race: RaceFile, moment: int) -> list[tuple[int, int]]:
    """List where each car ran at a moment and how many places it then lost."""
    end = {r["number"]: r["position"] for r in race["result"]}
    lap = (race["laps"] * moment + 50) // 100
    return [
        (place, end[number] - place)
        for place, number in enumerate(order_at(race, lap), 1)
        if number in end
    ]


def from_past(seen: Sequence[tuple[int, int]], place: int, field: int) -> Floats:
    """Guess as past races went: cars that ran about there moved like this."""
    odds = np.full(field, 1e-3)
    for ran, lost in seen:
        if abs(ran - place) <= NEAR:
            odds[min(max(place + lost, 1), field) - 1] += 1
    share: Floats = odds / odds.sum()
    return share


def match(forecasts: Sequence[Forecast], everything: Sequence[RaceFile]) -> list[Car]:
    """Set each forecast beside what happened, and beside what earlier races would have said."""
    by_id = {r["id"]: r for r in everything}
    moments = sorted({f["moment"] for f in forecasts})
    moved = {(r["id"], m): moves(r, m) for r in everything for m in moments}
    cars = []
    for f in forecasts:
        if "cannot" in f:
            continue
        race = by_id[f["race"]]
        end = {r["number"]: r["position"] for r in race["result"]}
        stops = {c["number"]: [x["n"] for x in c["laps"] if x.get("in")] for c in race["cars"]}
        past = [
            move
            for r in everything
            if r["date"] < race["date"]
            for move in moved[r["id"], f["moment"]]
        ]
        for c in f["cars"]:
            places = np.array(c["places"], dtype=float)
            stop = np.array(c["next_stop"], dtype=float)
            last = f["lap"] + SOON
            cars.append(
                Car(
                    f["race"],
                    f["moment"],
                    places / places.sum(),
                    from_past(past, c["position"], len(places)),
                    c["position"],
                    end[c["number"]],
                    float(stop[f["lap"] + 1 : last + 1].sum() / stop.sum()),
                    any(f["lap"] < n <= last for n in stops[c["number"]]),
                )
            )
    return cars


def score(cars: Sequence[Car]) -> dict[str, Any]:
    """Score one set of forecasts, whole and by moment."""

    def one(some: Sequence[Car]) -> dict[str, Any]:
        races = [c.race for c in some]
        engine = [c.crps(c.places) for c in some]
        past = [c.crps(c.past) for c in some]
        held = [float(abs(c.finished - c.held)) for c in some]

        def brier(odds: Callable[[Car], Floats], places: int) -> float:
            pairs = [c.top(odds(c), places) for c in some]
            return float(np.mean([(p - hit) ** 2 for p, hit in pairs]))

        soon = np.array([c.stopped_soon for c in some], dtype=float)
        return {
            "cars": len(some),
            "engine": float(np.mean(engine)),
            "past": float(np.mean(past)),
            "held": float(np.mean(held)),
            "better_than_past": spread(races, np.subtract(past, engine).tolist()),
            "better_than_held": spread(races, np.subtract(held, engine).tolist()),
            "points_brier": [brier(lambda c: c.places, 10), brier(lambda c: c.past, 10)],
            "podium_brier": [brier(lambda c: c.places, 3), brier(lambda c: c.past, 3)],
            "stop_brier": [
                float(np.mean([(c.soon - c.stopped_soon) ** 2 for c in some])),
                float(np.mean((soon - soon.mean()) ** 2)),
            ],
        }

    moments = sorted({c.moment for c in cars})
    return {
        "all": one(cars),
        "moments": {str(m): one([c for c in cars if c.moment == m]) for m in moments},
    }


def calibration(pairs: Sequence[tuple[float, bool]]) -> list[dict[str, float]]:
    """Sort odds into tenths: what was said beside how often it happened."""
    said = np.array([p for p, _ in pairs])
    happened = np.array([h for _, h in pairs], dtype=float)
    tenth = np.minimum((said * 10).astype(int), 9)
    return [
        {
            "cars": int((tenth == k).sum()),
            "said": float(said[tenth == k].mean()),
            "happened": float(happened[tenth == k].mean()),
        }
        for k in range(10)
        if (tenth == k).any()
    ]


def leftovers(forecasts: Sequence[Forecast], everything: Sequence[RaceFile]) -> dict[str, Any]:
    """Group what lap times did beyond the forecast: a pattern here is a factor missing."""
    circuits = {r["id"]: r["circuit"] for r in everything}
    names = ("circuit", "compound", "laps ahead", "tyre age", "set", "race run")
    groups: dict[str, dict[str, list[float]]] = {name: defaultdict(list) for name in names}
    for f in forecasts:
        for _, _, tyre, age, ahead, same, over in f.get("laps", []):
            five = 5 * ((ahead - 1) // 5)
            ten = 10 * (age // 10)
            groups["circuit"][circuits[f["race"]]].append(over)
            groups["compound"][tyre.lower()].append(over)
            groups["laps ahead"][f"{five + 1} to {five + 5}"].append(over)
            groups["tyre age"][f"{ten} to {ten + 9}" if age < 40 else "40 or more"].append(over)  # noqa: PLR2004
            groups["set"]["the one on the car" if same else "one fitted later"].append(over)
            groups["race run"][f"{f['moment']}%"].append(over)
    return {
        name: {
            key: {
                "laps": len(v),
                "over_s": float(np.mean(v)),
                "typical_s": float(np.median(np.abs(v))),
            }
            for key, v in group.items()
        }
        for name, group in groups.items()
    }


def against_pirelli(
    season: int, forecasts: Sequence[Forecast], everything: Sequence[RaceFile]
) -> dict[str, Any] | None:
    """Compare first stops with Pirelli's plan and with the engine's, a sixth into the race.

    None for a season whose plans nobody has written down.
    """
    path = REPO / "data" / "pirelli" / f"{season}.toml"
    if not path.exists():
        return None
    plans = tomllib.loads(path.read_text(encoding="utf-8"))
    by_id = {r["id"]: r for r in everything}
    races, ours, theirs, inside = [], [], [], []
    for f in forecasts:
        if f["moment"] != 15 or "cannot" in f or f["race"] not in plans:  # noqa: PLR2004
            continue
        cars = {c["number"]: c for c in by_id[f["race"]]["cars"]}
        early, late = plans[f["race"]]["stops"][0]
        for c in f["cars"]:
            stops = [x["n"] for x in cars[c["number"]]["laps"] if x.get("in")]
            if not stops or stops[0] <= f["lap"]:
                continue
            odds = np.cumsum(c["next_stop"][1:])
            middle = int(np.searchsorted(odds, odds[-1] / 2)) + 1
            races.append(f["race"])
            ours.append(float(abs(middle - stops[0])))
            theirs.append(abs((early + late) / 2 - stops[0]))
            inside.append(early <= stops[0] <= late)
    return {
        "stops": len(races),
        "engine_laps_out": float(np.mean(ours)),
        "pirelli_laps_out": float(np.mean(theirs)),
        "better_than_pirelli": spread(races, np.subtract(theirs, ours).tolist()),
        "inside_window": float(np.mean(inside)),
    }


def _no_cautions(p: params.Params) -> None:
    for kind in p["cautions"].values():
        kind["per_lap"] = 1e-9


def _no_passing_model(p: params.Params) -> None:
    p["field"]["pass_ease"] = 20.0


def _no_habits(p: params.Params) -> None:
    # The engine then has teams stop as clear air says they should.
    p["policy"] = {"base": 0.0, "gain": 5.0} | dict.fromkeys(
        ("caution", "cover", "traffic", "age", "run"), 0.0
    )


def _no_wear(p: params.Params) -> None:
    for tyre in ("soft", "medium", "hard"):
        p["pace"][f"wear_{tyre}"] = {"mean": 0.0, "sd": 1e-3}


def _no_race_learning(p: params.Params) -> None:
    p["pace"]["learning"] = 0.0


def _laps_in_full(p: params.Params) -> None:
    p["pace"]["learning"] = 1.0


def _no_breakdowns(p: params.Params) -> None:
    p["field"]["retire_per_lap"] = 1e-9


WITHOUT: dict[str, Callable[[params.Params], None]] = {
    "how hard passing is": _no_passing_model,
    "what the race so far shows of pace": _no_race_learning,
    "counting its own laps for less than one each": _laps_in_full,
    "teams' habits (stop when clear air says so)": _no_habits,
    "tyre wear": _no_wear,
    "breakdowns": _no_breakdowns,
    "safety cars and red flags": _no_cautions,
}


WHY_KEPT = {
    "how hard passing is": "it decides what coming out in traffic costs",
    "teams' habits (stop when clear air says so)": "they decide who answers a stop",
    "breakdowns": "they decide how often a car is there at the end, and twenty races hold few",
    "safety cars and red flags": "they decide what a stop costs: a third less behind one",
    "counting its own laps for less than one each": "it makes the ranges above true",
}
"""What a factor is kept for when finishing order can't show that it belongs."""

NO_REASON = "nobody has said why, so take it out or write the reason down"


def _kept(found: dict[str, dict[str, float]]) -> list[str]:
    """Say why each factor that has not shown it belongs is still in."""
    unshown = [name for name, worse in found.items() if worse["low"] <= 0]
    return [f"- {name}: {WHY_KEPT.get(name, NO_REASON)}." for name in unshown]


def ablations(
    held_out: Sequence[RaceFile], everything: Sequence[RaceFile], whole: Sequence[Car]
) -> dict[str, dict[str, float]]:
    """Take out one factor at a time: how much worse the forecasts get is what it earns."""
    out = {}
    with_all = [c.crps(c.places) for c in whole]
    for name, spoil in WITHOUT.items():
        with tempfile.TemporaryDirectory() as folder:
            for race in held_out:
                own = tomllib.loads(params.path_for(race["id"]).read_text(encoding="utf-8"))
                spoil(own)
                path = Path(folder) / f"{race['id']}.toml"
                path.write_text(params.to_toml(own), encoding="utf-8")
            cars = match(ask_engine(held_out, Path(folder)), everything)
        without = [c.crps(c.places) for c in cars]
        out[name] = spread([c.race for c in cars], np.subtract(without, with_all).tolist())
    return out


def tyres(season: int, everything: Sequence[RaceFile]) -> dict[str, Any]:
    """Check what the engine says of tyres part way through a race against what later laps say.

    Every season up to this one, each race by parameters fitted on the races before it.
    """
    ids = [r["id"] for r in everything if r["season"] <= season]
    shares = {
        race: tomllib.loads(params.path_for(race).read_text("utf-8"))["pace"]["learning"]
        for race in ids
    }
    return doubt.check(doubt.ask_engine(Store(), ids), shares)


def run(season: int) -> dict[str, Any]:
    """Foretell and score every race of a season."""
    made_from = stamp.backtest(season)
    export.write_races(Store(), list(quality.grands_prix(Store())))
    found = _run(season)
    if stamp.backtest(season) != made_from:
        msg = "the engine, the parameters or the scoring changed while it ran: run it again"
        raise SystemExit(msg)
    return {"made_from": made_from} | found


def _run(season: int) -> dict[str, Any]:
    everything = params.races(Store())
    held_out = [r for r in everything if r["season"] == season]
    forecasts = ask_engine(held_out)
    cars = match(forecasts, everything)
    refused = [f for f in forecasts if "cannot" in f]
    return {
        "season": season,
        "races": len({c.race for c in cars}),
        "refused": [
            {"race": f["race"], "moment": f["moment"], "why": f["cannot"]} for f in refused
        ],
        "scores": score(cars),
        "calibration": {
            "points": calibration([c.top(c.places, 10) for c in cars]),
            "stop": calibration([(c.soon, c.stopped_soon) for c in cars]),
        },
        "tyres": tyres(season, everything),
        "leftovers": leftovers(forecasts, everything),
        "pirelli": against_pirelli(season, forecasts, everything),
        "without": ablations(held_out, everything, cars),
    }


def write(season: int) -> Path:
    """Run the backtest and write its report and its numbers."""
    found = run(season)
    REPORTS.mkdir(parents=True, exist_ok=True)
    numbers = json.dumps(_rounded(found), indent=1) + "\n"
    (REPORTS / "backtest.json").write_text(numbers, encoding="utf-8", newline="\n")
    path = REPORTS / "backtest.md"
    path.write_text(report(found, everything=params.races(Store())), encoding="utf-8", newline="\n")
    return path


def _rounded(value: Any) -> Any:  # noqa: ANN401 (any JSON)
    if isinstance(value, dict):
        return {k: _rounded(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_rounded(v) for v in value]
    return round(value, 4) if isinstance(value, float) else value


def _range(x: dict[str, float], digits: int = 2) -> str:
    return f"{x['mean']:+.{digits}f} ({x['low']:+.{digits}f} to {x['high']:+.{digits}f})"


def _table(head: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    return [
        "| " + " | ".join(head) + " |",
        "|" + "---|" * len(head),
        *("| " + " | ".join(map(str, row)) + " |" for row in rows),
        "",
    ]


def _pirelli(found: dict[str, Any] | None) -> list[str]:
    if found is None:
        return []
    return [
        "## Against Pirelli's plan",
        "",
        f"A car's first stop, over {found['stops']} first stops made after 15% of the race: the",
        f"engine's middle guess was {found['engine_laps_out']:.1f} laps out, the middle of",
        f"Pirelli's window {found['pirelli_laps_out']:.1f}. Saved:",
        f"{_range(found['better_than_pirelli'], 1)} laps. Teams stopped inside the window",
        f"{found['inside_window']:.0%} of the time.",
        "",
    ]


def _tyres(found: dict[str, Any], names: dict[str, str]) -> list[str]:
    held, full = found["held"], found["held_if_every_lap_counted_in_full"]
    missed = ", ".join(f"{names[race]} {race[:4]}" for race in found["worst"]) or "none"
    return [
        "## Does a nine in ten range hold nine times in ten?",
        "",
        "What it said of the tyres at 30%, 45% and 60% of a race (a set 15 laps old against a new",
        "one of the other kind, mediums and hards), against what the laps after that moment say on",
        "their own. No lap is on both sides, and the range allows for the later laps' own doubt.",
        f"{found['races']} dry races since 2023 could tell, {found['ranges']} ranges, each by",
        "parameters fitted on earlier races only. The gate refuses the page if this falls clearly",
        "short of nine in ten.",
        "",
        *_table(
            ("season", "races", "held"),
            [
                *((k, v["races"], f"{v['held']:.0%}") for k, v in found["seasons"].items()),
                ("all", found["races"], f"{_share(held)}"),
                ("all, had every lap counted in full", found["races"], f"{_share(full)}"),
            ],
        ),
        f"Races where more than half the ranges missed: {missed}.",
        "",
        "Without that allowance, the later laps' own rough answer fell inside the engine's range",
        f"{found['alone']['held']:.0%} of the time. Were both exactly as sure as they say, it",
        f"would be {found['alone']['expected']:.0%}.",
        "",
    ]


def _share(x: dict[str, float]) -> str:
    return f"{x['mean']:.0%} ({x['low']:.0%} to {x['high']:.0%})"


def report(found: dict[str, Any], everything: Sequence[RaceFile]) -> str:
    """Write the numbers up."""
    names = {r["id"]: r["name"] for r in everything}
    everywhere = found["scores"]["all"]
    refused: dict[str, list[str]] = defaultdict(list)
    for r in found["refused"]:
        refused[f"{names[r['race']]}: {r['why']}"].append(f"{r['moment']}%")
    moments = [
        (
            moment,
            s["cars"],
            f"{s['engine']:.2f}",
            f"{s['past']:.2f}",
            f"{s['held']:.2f}",
            _range(s["better_than_past"]),
        )
        for moment, s in [
            *((f"{m}%", s) for m, s in found["scores"]["moments"].items()),
            ("all", everywhere),
        ]
    ]
    yes_no = [
        (what, f"{everywhere[key][0]:.3f}", f"{everywhere[key][1]:.3f}")
        for what, key in (
            ("finishes in the points", "points_brier"),
            ("finishes on the podium", "podium_brier"),
            (f"stops within {SOON} laps", "stop_brier"),
        )
    ]
    lines = [
        f"# Backtest: the {found['season']} season, held out",
        "",
        "Written by `uv --directory fit run python -m undercut_fit backtest`; numbers in",
        "`backtest.json`. Every race is foretold with parameters fitted only on races run before",
        f"it. {found['races']} races could be scored, at up to five moments each.",
        "",
        "## Does it beat simpler guesses?",
        "",
        "Places out, scored as odds (CRPS, lower is better). *Past races* guesses that a car",
        "moves as cars that ran there moved in earlier races; *order holds* that nothing changes.",
        "The last column is places saved against past races, and where nine in ten redraws of the",
        "races put it: a range clear of zero is a real gain.",
        "",
        *_table(("race run", "cars", "engine", "past races", "order holds", "saved"), moments),
        "Yes or no questions (Brier score, lower is better), against past races; for stops,",
        "against always giving the season's average odds.",
        "",
        *_table(("the car", "engine", "simple guess"), yes_no),
        *_pirelli(found["pirelli"]),
        "## When it says 70%, does it happen 70% of the time?",
        "",
    ]
    for what, key in (("In the points", "points"), (f"Stops within {SOON} laps", "stop")):
        rows = [
            (c["cars"], f"{c['said']:.0%}", f"{c['happened']:.0%}")
            for c in found["calibration"][key]
        ]
        lines += [f"{what}:", "", *_table(("cars", "said", "happened"), rows)]
    lines += [
        *_tyres(found["tyres"], names),
        "## What each factor earns",
        "",
        "Places lost when one factor is taken out of the engine.",
        "",
        *_table(("without", "worse by"), [(k, _range(v, 3)) for k, v in found["without"].items()]),
        "One whose range reaches zero has not shown here that it belongs: finishing order is a",
        "blunt test of what a stop is worth. Why each of those is kept:",
        "",
        *_kept(found["without"]),
        "",
        "## What is left over",
        "",
        "Clean laps in the 15 after each forecast, against what the engine expected of that car on",
        "the tyres it really had, in seconds on a 90 s lap. A group that sits well off zero points",
        "at a factor the model lacks.",
        "",
    ]
    for name, group in found["leftovers"].items():
        lap_rows = [
            (key, g["laps"], f"{g['over_s']:+.2f}", f"{g['typical_s']:.2f}")
            for key, g in sorted(group.items(), key=lambda kv: (len(kv[0].split(" ")[0]), kv[0]))
        ]
        lines += _table((name, "laps", "slower than expected", "typical miss"), lap_rows)
    lines += ["## Where it said it could not tell", ""]
    lines += [f"- {why} (at {', '.join(when)})" for why, when in refused.items()]
    return "\n".join(lines).rstrip() + "\n"
