"""Which engine, parameters and data a published number came from.

The page and the backtest are files. Nothing makes them follow a change to the engine, and an old
number looks as good as a new one. So each is stamped with a hash of what it was worked out from,
and a test refuses any whose hash is no longer this repository's.
"""

import ast
import datetime as dt
import hashlib
import json
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from undercut_fit.cache import REPO

_FIT = "fit/src/undercut_fit"
_ENGINE = (
    "crates/engine/src/*.rs",
    "crates/cli/src/*.rs",
    "data/rules/*.toml",
    "data/circuits.toml",
    *(f"{_FIT}/{name}.py" for name in ("export", "lane", "quality", "race")),
)
"""What works any answer out: the engine, and what turns the pulls into the file it reads."""

_SCORING = ("data/pirelli/*.toml", *(f"{_FIT}/{x}.py" for x in ("backtest", "doubt", "redraw")))

_CRATES = ("crates/engine", "crates/cli")


def page(race_id: str, root: Path = REPO) -> str:
    """Hash what a race's page is made from: the engine, its parameters and the race's tables."""
    year, number = race_id.split("-")
    tables = _tables(root, int(year), str(int(number)))
    return _hash(root, (*_ENGINE, f"data/params/{race_id}.toml"), tables)


def backtest(season: int, root: Path = REPO) -> str:
    """Hash what a season's backtest is made from: every race up to it, and how it is scored."""
    years = [int(p.stem) for p in sorted((root / "data/snapshots/jolpica").glob("*.json"))]
    past = [year for year in years if year <= season]
    if season not in past:
        msg = f"no race of {season} has been hashed"
        raise FileNotFoundError(msg)
    tables = [line for year in past for line in _tables(root, year)]
    fitted = (f"data/params/{year}-*.toml" for year in past)
    numpy = _locked(root / "fit/uv.lock", {"numpy"})
    return _hash(root, (*_ENGINE, *_SCORING, *fitted), [*tables, *numpy])


def _hash(root: Path, parts: tuple[str, ...], more: list[str]) -> str:
    whole = hashlib.sha256()
    for part in parts:
        found = sorted(root.glob(part))
        if not found:
            msg = f"nothing at {part}: the stamp would not notice it changing"
            raise FileNotFoundError(msg)
        for path in found:
            text = path.read_text(encoding="utf-8")
            if path.suffix == ".rs":
                text = rust_only(text)
            elif path.suffix == ".py":
                text = ast.unparse(ast.parse(text))
            whole.update(f"{path.name}\n{text}\0".encode())
    for line in (*_engine_packages(root), *more):
        whole.update(f"{line}\0".encode())
    return whole.hexdigest()


def _tables(root: Path, year: int, number: str | None = None) -> list[str]:
    """List the hashes of a year's pulled tables, or of one race weekend's."""
    pulled = {
        source: json.loads((root / f"data/snapshots/{source}/{year}.json").read_text("utf-8"))
        for source in ("jolpica", "openf1")
    }
    if number is not None:
        official = pulled["jolpica"][number]
        pulled["jolpica"] = {number: official}
        weekend = {
            facts["meeting_key"]
            for facts in pulled["openf1"].values()
            # A night race's date can be a day off: OpenF1's is UTC, the official one local.
            if facts["session_name"] == "Race" and _near(facts["date_start"], official["date"])
        }
        pulled["openf1"] = {
            session: facts
            for session, facts in pulled["openf1"].items()
            if facts["meeting_key"] in weekend
        }
    return [
        f"{source} {year} {key} {name} {table['sha256']}"
        for source, entries in pulled.items()
        for key, facts in sorted(entries.items())
        for name, table in sorted(facts["tables"].items())
    ]


def _near(start: str, date: str) -> bool:
    apart = dt.date.fromisoformat(start[:10]) - dt.date.fromisoformat(date)
    return abs(apart.days) <= 1


def _engine_packages(root: Path) -> list[str]:
    """List the packages the engine is built with, and not those only its tests use."""
    manifests = [tomllib.loads((root / c / "Cargo.toml").read_text("utf-8")) for c in _CRATES]
    named = {name for manifest in manifests for name in manifest["dependencies"]}
    return _locked(root / "Cargo.lock", named - {m["package"]["name"] for m in manifests})


def _locked(lock: Path, names: set[str]) -> list[str]:
    """List these packages and all they need, as a lock file pins them."""
    packages = tomllib.loads(lock.read_text(encoding="utf-8"))["package"]
    wanted, seen = set(names), set[str]()
    while wanted - seen:
        name = min(wanted - seen)
        seen.add(name)
        for package in packages:
            if package["name"] == name:
                wanted |= set(_needs(package))
    return sorted(f"{p['name']} {p['version']}" for p in packages if p["name"] in seen)


def _needs(package: dict[str, Any]) -> Iterator[str]:
    """Name what a package needs: Cargo writes "name version", uv writes a table."""
    for need in package.get("dependencies", []):
        yield need["name"] if isinstance(need, dict) else need.split(" ")[0]


def rust_only(text: str) -> str:
    """Leave out what changes no answer: comment lines, blank ones and the tests at the end."""
    body = text.split("#[cfg(test)]\nmod tests {", maxsplit=1)[0]
    lines = (line for line in body.splitlines() if line.strip())
    return "\n".join(line for line in lines if not line.lstrip().startswith("//"))
