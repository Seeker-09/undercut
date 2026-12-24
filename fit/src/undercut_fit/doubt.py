"""How sure the engine may be of what a race's own laps show, and whether that turned out honest.

A lap is not an independent look at a tyre: the driver saves it, the track changes, the car ahead
sets the pace, and the next lap shares all of it. Count every lap in full and the error bars come
out far too small. So a race's laps count for a share of themselves (`learning`), and the share is
the one under which what earlier races' laps said part way best foretold what their later laps said.

The two sides share no lap. An ending worked out from the whole race would hold the early laps too,
and pull the answer towards what was believed.

The same comparison, each race by the share chosen before it, is the check the backtest prints and
the gate holds the page to: a nine in ten range has to hold about nine times in ten.
"""

import json
import math
import subprocess
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from undercut_fit.cache import REPO, Store
from undercut_fit.redraw import spread

SHARES = (1.0, 0.7, 0.5, 0.35, 0.25, 0.18, 0.12, 0.09, 0.06, 0.045, 0.03)
"""What is tried, each about three quarters of the one before."""

WARY = 0.1
"""The share before enough races have been read to tell: ten laps count as one."""

ENOUGH_RACES = 5
CLEAR_S = 0.35
"""The later laps have to know their own answer about this well, taken at face value, or there is
nothing to check a belief against (seconds on a 90 s lap)."""

NINE_IN_TEN = 1.645
FACTS = ("old mediums for hards", "old hards for mediums")


@dataclass(frozen=True)
class Look:
    """What was believed part way through a race, beside what the laps after it said."""

    race: str
    share: float
    believed: float
    sd: float
    later: float
    later_sd: float

    @property
    def out(self) -> float:
        """Say how many error bars apart the two are: both are doubtful, so both count."""
        return (self.believed - self.later) / self.apart

    @property
    def apart(self) -> float:
        """How far apart chance alone would put them."""
        return float(np.hypot(self.sd, self.later_sd))

    @property
    def held(self) -> bool:
        """Whether the nine in ten range held."""
        return abs(self.out) <= NINE_IN_TEN

    @property
    def score(self) -> float:
        """Score the belief as odds (log score): sure and wrong costs most, vague costs some."""
        return float(-np.log(self.apart) - self.out**2 / 2)


def read(text: str) -> list[Look]:
    """Read what `undercut beliefs` prints, leaving out moments no later lap can speak to."""
    said = [json.loads(line) for line in text.splitlines() if line.strip()]
    clear = {
        (x["race"], x["moment"], fact)
        for x in said
        for fact in FACTS
        if x["learning"] == 1.0 and x[fact][3] <= CLEAR_S
    }
    return [
        Look(x["race"], x["learning"], *map(float, x[fact]))
        for x in said
        for fact in FACTS
        if (x["race"], x["moment"], fact) in clear
    ]


def ask_engine(store: Store, race_ids: Sequence[str], folder: Path | None = None) -> list[Look]:
    """Have the engine say what it believed in these races, at every share."""
    paths = [str(store.cache / "races" / f"{race}.json") for race in race_ids]
    if not paths:
        return []
    command = ["cargo", "run", "-q", "--release", "-p", "undercut-cli", "--", "beliefs"]
    command += ["--params-dir", str(folder)] if folder else []
    command += ["--learning", ",".join(map(str, (*SHARES, WARY))), *paths]
    done = subprocess.run(command, cwd=REPO, check=True, stdout=subprocess.PIPE, text=True)  # noqa: S603
    return read(done.stdout)


def choose(looks: Iterable[Look], races: set[str]) -> float:
    """Choose the share under which these races' beliefs scored best."""
    mine = [look for look in looks if look.race in races]
    if len({look.race for look in mine}) < ENOUGH_RACES:
        return WARY
    scores = {share: sum(look.score for look in mine if look.share == share) for share in SHARES}
    return max(SHARES, key=lambda share: scores[share])


def spread_held(looks: Sequence[Look]) -> dict[str, float]:
    """Say how often the nine in ten ranges held, and where redrawing the races puts that."""
    return spread([look.race for look in looks], [float(look.held) for look in looks])


def alone(looks: Sequence[Look]) -> dict[str, float]:
    """Say how often the later laps' answer fell in the engine's own range, and how often it should.

    That answer is rough too, so it ought to miss a true range more than one time in ten.
    """
    reach = [NINE_IN_TEN * look.sd for look in looks]
    inside = [abs(k.believed - k.later) <= r for k, r in zip(looks, reach, strict=True)]
    should = [math.erf(r / k.apart / math.sqrt(2)) for k, r in zip(looks, reach, strict=True)]
    return {"held": float(np.mean(inside)), "expected": float(np.mean(should))}


def check(looks: Sequence[Look], shares: dict[str, float]) -> dict[str, Any]:
    """Check the ranges on every race against the share chosen from the races before it."""
    own = [look for look in looks if look.share == shares.get(look.race)]
    left_out = {look.race for look in looks} - {look.race for look in own}
    if left_out:
        msg = f"never asked at their own share: {', '.join(sorted(left_out))}"
        raise ValueError(msg)
    whole = [look for look in looks if look.share == 1.0]
    seasons = sorted({look.race[:4] for look in own})
    return {
        "races": len({look.race for look in own}),
        "ranges": len(own),
        "held": spread_held(own),
        "alone": alone(own),
        "held_if_every_lap_counted_in_full": spread_held(whole),
        "seasons": {
            season: {
                "races": len({look.race for look in own if look.race.startswith(season)}),
                "held": float(np.mean([look.held for look in own if look.race.startswith(season)])),
            }
            for season in seasons
        },
        "worst": worst(own),
    }


def worst(looks: Sequence[Look]) -> list[str]:
    """Name the races where more than half of the ranges missed."""
    races = sorted({look.race for look in looks})
    held = {race: np.mean([look.held for look in looks if look.race == race]) for race in races}
    return [race for race in races if held[race] < 0.5]  # noqa: PLR2004
