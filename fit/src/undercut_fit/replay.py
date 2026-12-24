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

from undercut_fit import export, pull, sources, stamp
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
    """Pull one race's weekend, and name every table that is not what was hashed.

    A source that stops answering, or answers without the race, is an error only where nothing was
    found to have changed: a correction already seen is the better news.
    """
    now = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    meeting = store.manifest("openf1", key.year)[key.session]["meeting_key"]
    report = pull.Report()
    try:
        pull.pull_openf1([key.year], openf1, store, before=now, only=meeting, report=report)
        pull.pull_jolpica([key.year], jolpica, store, before=now, only=key.round, report=report)
    except sources.SourceError:
        if not report.changed:
            raise
    if not report.changed and (missing := _missing(store, key, meeting)):
        msg = f"{len(missing)} of the race's tables did not come, the first {missing[0]}"
        raise sources.FetchError(msg)
    return report.changed


def _missing(store: Store, key: RaceKey, meeting: int) -> list[str]:
    """Name the hashed tables of one race's weekend that this machine does not hold."""
    weekend = {
        ("openf1", session): facts["tables"]
        for session, facts in store.manifest("openf1", key.year).items()
        if facts["meeting_key"] == meeting
    }
    official = store.manifest("jolpica", key.year).get(str(key.round), {"tables": {}})
    return [
        f"{source} {key.year} {number} {table}"
        for (source, number), tables in (
            weekend | {("jolpica", str(key.round)): official["tables"]}
        ).items()
        for table in tables
        if not store.has(source, key.year, number, table)
    ]


def compare(race_id: str, race: Path, engine: Engine, site: Path) -> list[str]:
    """Ask the engine everything the page shows of a race; name what came out otherwise."""
    return [
        name
        for name, args in ANSWERS.items()
        if engine([args[0], str(race), *args[1:]]) != (site / f"{race_id}.{name}.json").read_bytes()
    ]


def publish(race_id: str, store: Store, say: Say, engine: Engine = ask_engine) -> int:
    """Write everything the page shows of a race, and stamp it with what it was made from."""
    if "UNDERCUT_ENGINE" in os.environ:
        say(
            "UNDERCUT_ENGINE names an engine built elsewhere: only this source's own can be stamped"
        )
        return 1
    before = stamp.page(race_id)
    export.write_races(store, [find(store, race_id)])
    race = export.race_path(store, race_id)
    answers = {name: engine([args[0], str(race), *args[1:]]) for name, args in ANSWERS.items()} | {
        "stamp": (json.dumps({"made_from": before}) + "\n").encode()
    }
    if stamp.page(race_id) != before:
        say("the engine or the parameters changed while it ran: nothing written, run it again")
        return 1
    for name, answer in answers.items():
        (SITE / f"{race_id}.{name}.json").write_bytes(answer)
        say(f"wrote site/data/{race_id}.{name}.json")
    backtest = REPO / "docs" / "reports" / "backtest.json"
    (SITE / "backtest.json").write_bytes(backtest.read_bytes())
    return 0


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
