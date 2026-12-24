"""When teams pit: learnt from every call every team had, as the engine saw it at the time.

The engine says what each possible stop was worth in clear air, whether the race was slowed, a
rival had just stopped or the stop led into traffic, how old the tyres were and how much of the race
was run (`undercut features`). Here the odds of the team stopping are fitted to those numbers (a
logistic regression), on earlier races only.
"""

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from undercut_fit.cache import REPO, Store
from undercut_fit.laps import Floats

NAMES = ("base", "gain", "caution", "cover", "traffic", "age", "run")

BEFORE_ANY = (-2.5, 0.5, 0.0, 0.0, 0.0, 0.0, 0.0)
"""What to believe with no race read yet; the engine's own default."""

DOUBT = (2.0, 0.5, 2.0, 1.0, 1.0, 5.0, 5.0)
"""How far from that each may be."""


@dataclass(frozen=True)
class Calls:
    """Every call: its race, what was known, and whether the car came in."""

    race: list[str]
    known: Floats
    stopped: Floats


def read(text: str) -> Calls:
    """Read what `undercut features` prints."""
    rows = [line.split() for line in text.splitlines() if line.strip()]
    table = np.array([[float(v) for v in row[3:]] for row in rows]).reshape(-1, len(NAMES))
    return Calls([row[0] for row in rows], table[:, :-1], table[:, -1])


def ask_engine(store: Store, race_ids: Sequence[str], folder: Path) -> Calls:
    """Have the engine weigh every call of these races, with each race's parameters in `folder`."""
    paths = [str(store.cache / "races" / f"{race}.json") for race in race_ids]
    if not paths:
        return read("")
    command = ["cargo", "run", "-q", "--release", "-p", "undercut-cli", "--", "features"]
    command += ["--params-dir", str(folder), *paths]
    done = subprocess.run(command, cwd=REPO, check=True, stdout=subprocess.PIPE, text=True)  # noqa: S603
    return read(done.stdout)


def fit(calls: Calls, races: set[str]) -> dict[str, float]:
    """Fit the odds of stopping on the calls of these races."""
    mine = np.array([race in races for race in calls.race], dtype=bool)
    x = np.column_stack([np.ones(int(mine.sum())), calls.known[mine]])
    y = calls.stopped[mine]
    start = np.array(BEFORE_ANY)
    hold = np.diag(1 / np.square(DOUBT))
    beta = start.copy()
    for _ in range(50):
        odds = 1 / (1 + np.exp(-(x @ beta)))
        slope = x.T @ (y - odds) - hold @ (beta - start)
        step = np.linalg.solve((x * (odds * (1 - odds))[:, None]).T @ x + hold, slope)
        beta = beta + np.clip(step, -1, 1)
        if np.abs(step).max() < 1e-9:  # noqa: PLR2004
            break
    return dict(zip(NAMES, beta.tolist(), strict=True))
