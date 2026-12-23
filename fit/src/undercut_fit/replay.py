"""Reproduce the page: pull one race, check it is the data the page was made from, ask again.

What the page shows is what the engine printed, byte for byte. So the proof is short: the same
data and the same seed must print the same bytes on any machine.
"""

import datetime as dt
import json
import os
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from undercut_fit import export, pull, sources
from undercut_fit.cache import REPO, Store
from undercut_fit.quality import RaceKey, grands_prix

SITE = REPO / "site" / "data"

ANSWERS = {"calls": ("explore",), "gaps": ("gaps", "--json")}
"""What the page holds of a race (`<race>.<name>.json`), and what the engine is asked for it."""

type Say = Callable[[str], None]
type Engine = Callable[[Sequence[str]], bytes]


def engine_command() -> list[str]:
    """Say how to run the engine: through cargo, so it is this source, unless one is named.

    The Docker image names the one it has just built.
    """
    named = os.environ.get("UNDERCUT_ENGINE")
    cargo = ["cargo", "run", "-q", "--release", "--locked", "-p", "undercut-cli", "--"]
    return [named] if named else cargo


def ask_engine(args: Sequence[str]) -> bytes:
    """Run the engine's command line."""
    done = subprocess.run([*engine_command(), *args], cwd=REPO, check=True, stdout=subprocess.PIPE)  # noqa: S603
    return done.stdout


def find(store: Store, race_id: str) -> RaceKey:
    """Find a race among the committed hashes."""
    year, number = race_id.split("-")
    for key in grands_prix(store):
        if key.year == int(year) and key.round == str(int(number)):
            return key
    msg = f"no race {race_id} has been hashed"
    raise SystemExit(msg)


def fetch(store: Store, key: RaceKey, openf1: sources.Fetch, jolpica: sources.Fetch) -> list[str]:
    """Pull one race's weekend, and name every table that is not what was hashed."""
    now = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    meeting = store.manifest("openf1", key.year)[key.session]["meeting_key"]
    first = pull.pull_openf1([key.year], openf1, store, before=now, only=meeting)
    second = pull.pull_jolpica([key.year], jolpica, store, before=now, only=key.round)
    return first.changed + second.changed


def compare(race_id: str, race: Path, engine: Engine, site: Path) -> list[str]:
    """Ask the engine everything the page shows of a race; name what came out otherwise."""
    return [
        name
        for name, args in ANSWERS.items()
        if engine([args[0], str(race), *args[1:]]) != (site / f"{race_id}.{name}.json").read_bytes()
    ]


def run(race_id: str, store: Store, say: Say) -> int:
    """Reproduce one race's page; 0 when every byte is the same."""
    key = find(store, race_id)
    say(f"Pulling the {key.year} race at {key.circuit} from OpenF1 and Jolpica (a minute or two)")
    changed = fetch(store, key, sources.openf1(), sources.jolpica())
    for table in changed:
        say(f"  corrected at the source since the page was made: {table}")
    if changed:
        say("The page's own data can no longer be pulled, so its numbers cannot be reproduced.")
        return 1
    say("  every table is, by its hash, what the page was made from")
    export.write_races(store, [key])
    say("Playing out every call of the race (some minutes)")
    other = compare(race_id, export.race_path(store, race_id), ask_engine, SITE)
    for name in other:
        say(f"  DIFFERENT: site/data/{race_id}.{name}.json")
    if other:
        return 1
    say("  the same as the page, byte for byte")
    gaps = json.loads((SITE / f"{race_id}.gaps.json").read_text(encoding="utf-8"))
    found = [q for q in gaps["questions"] if q["gap"]]
    title = f"{gaps['season']} {gaps['name']}"
    say(f"\n{title}: {len(found)} gaps in {gaps['judged']} calls judged")
    for question in sorted(found, key=lambda q: -q["points"]):
        say(f"  {question['words']}")
    return 0
