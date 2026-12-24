"""Pull every session since 2023 once, check its shape, and keep a hash of what came back.

Both sources correct their data after a race. A table already named by a committed hash is never
silently replaced: a pull that finds it changed says so, keeps the cached rows, and only `accept`
moves the hash.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from undercut_fit import sources
from undercut_fit.cache import Manifest, Row, Store, in_order
from undercut_fit.snapshot import snapshot_hash

PAGE = 100
"""The most rows Jolpica gives in one answer."""

_SESSION_FACTS = (
    "meeting_key",
    "circuit_key",
    "circuit_short_name",
    "session_type",
    "session_name",
    "date_start",
)


@dataclass
class Report:
    """What a pull did."""

    fetched: int = 0
    changed: list[str] = field(default_factory=list)
    new_fields: list[str] = field(default_factory=list)


def pull_openf1(  # noqa: PLR0913 (the last two are the command's own flags)
    years: Iterable[int],
    fetch: sources.Fetch,
    store: Store,
    *,
    before: str,
    refresh: bool = False,
    accept: bool = False,
    only: int | None = None,
    report: Report | None = None,
) -> Report:
    """Pull every OpenF1 session of `years` that ended before `before`, a meeting at a time.

    `only` keeps to the one meeting with that key. What is found goes in `report` as it is found, so
    a caller that gave one still has it when a source stops answering part way.
    """
    report = report or Report()
    keeper = _Keeper(store, report, accept)
    for year in years:
        manifest = store.manifest("openf1", year)
        sessions = _rows(fetch(f"{sources.OPENF1}/sessions?year={year}"))
        meetings: dict[int, list[Row]] = {}
        for session in sessions:
            wanted = only in {None, session["meeting_key"]}
            if wanted and not session["is_cancelled"] and session["date_end"] < before:
                meetings.setdefault(session["meeting_key"], []).append(session)
        for meeting, its_sessions in sorted(meetings.items()):
            for table in sources.OPENF1_TABLES:
                having = [s for s in its_sessions if s["session_type"] in table.sessions]
                keys = [str(s["session_key"]) for s in having]
                held = (keeper.holds(("openf1", year, k, table.name), manifest) for k in keys)
                if not keys or (not refresh and all(held)):
                    continue
                rows = _rows(fetch(f"{sources.OPENF1}/{table.name}?meeting_key={meeting}"))
                report.new_fields = sorted(
                    sources.check_shape(table, rows).union(report.new_fields)
                )
                for key in keys:
                    mine = [r for r in rows if r["session_key"] == int(key)]
                    entry = manifest.setdefault(key, {"tables": {}})
                    keeper.keep(("openf1", year, key, table.name), mine, entry)
            for session in its_sessions:
                entry = manifest.setdefault(str(session["session_key"]), {"tables": {}})
                facts = {name: session[name] for name in _SESSION_FACTS}
                manifest[str(session["session_key"])] = facts | {"tables": entry["tables"]}
            keeper.save("openf1", year, manifest)
    return report


def pull_jolpica(  # noqa: PLR0913
    years: Iterable[int],
    fetch: sources.Fetch,
    store: Store,
    *,
    before: str,
    refresh: bool = False,
    accept: bool = False,
    only: str | None = None,
    report: Report | None = None,
) -> Report:
    """Pull the official results, lap positions and stops of every race run before `before`.

    `only` keeps to the one round with that number; `report` is as for OpenF1.
    """
    report = report or Report()
    keeper = _Keeper(store, report, accept)
    for year in years:
        manifest = store.manifest("jolpica", year)
        season = _races(fetch(f"{sources.JOLPICA}/{year}.json?limit={PAGE}"))
        for race in season:
            if race["date"] >= before[:10] or only not in {None, race["round"]}:
                continue
            number = race["round"]
            facts = {"race": race["raceName"], "date": race["date"]}
            entry = manifest.setdefault(number, {"tables": {}})
            for table, flatten in _JOLPICA_TABLES.items():
                if refresh or not keeper.holds(("jolpica", year, number, table), manifest):
                    url = f"{sources.JOLPICA}/{year}/{number}/{table}.json"
                    rows = flatten(_pages(fetch, url))
                    keeper.keep(("jolpica", year, number, table), rows, entry)
            manifest[number] = facts | {"tables": entry["tables"]}
            keeper.save("jolpica", year, manifest)
    return report


@dataclass(frozen=True)
class _Keeper:
    """Caches rows and hashes them, unless a committed hash already names other rows.

    Rows wait until their weekend is whole and are then saved with their hashes: a source that falls
    silent part way leaves the cache and the hashes as they were, still agreeing.
    """

    store: Store
    report: Report
    accept: bool
    waiting: list[tuple[tuple[str, int, str, str], list[Row]]] = field(default_factory=list)

    def holds(self, where: tuple[str, int, str, str], manifest: Manifest) -> bool:
        """Say whether a table is both cached and hashed; a killed pull leaves the first alone."""
        hashed = where[3] in manifest.get(where[2], {"tables": {}})["tables"]
        return hashed and self.store.has(*where)

    def keep(self, where: tuple[str, int, str, str], rows: list[Row], entry: Row) -> None:
        rows = in_order(rows)
        found = {"rows": len(rows), "sha256": snapshot_hash(rows)}
        self.report.fetched += 1
        named = entry["tables"].get(where[3])
        if named is not None and named["rows"] and not rows:
            # A race run is never unrun: an outage, which `accept` would write over good data.
            msg = f"no rows for {' '.join(map(str, where))}, which had {named['rows']}"
            raise sources.FetchError(msg)
        if named is not None and named != found:
            self.report.changed.append(" ".join(map(str, where)))
            if not self.accept:
                return
        self.waiting.append((where, rows))
        entry["tables"][where[3]] = found

    def save(self, source: str, year: int, manifest: Manifest) -> None:
        """Write what waits, then the hashes that name it."""
        for where, rows in self.waiting:
            self.store.write(*where, rows)
        self.waiting.clear()
        self.store.write_manifest(source, year, manifest)


def _rows(answer: object) -> list[Row]:
    """Take OpenF1's answer: a list of rows, or nothing (its 404)."""
    if answer is None:
        return []
    if not isinstance(answer, list):
        msg = f"OpenF1 answered {str(answer)[:200]}, not a list of rows"
        raise sources.SchemaError(msg)
    return answer


def _races(answer: object) -> list[dict[str, Any]]:
    """Take the races out of Jolpica's envelope."""
    try:
        races: list[dict[str, Any]] = answer["MRData"]["RaceTable"]["Races"]  # type: ignore[index]
    except (KeyError, TypeError) as e:
        msg = f"Jolpica answered {str(answer)[:200]}, not a race table"
        raise sources.SchemaError(msg) from e
    return races


def _pages(fetch: sources.Fetch, url: str) -> list[dict[str, Any]]:
    """Read every page of a Jolpica table."""
    races: list[dict[str, Any]] = []
    offset, total = 0, 1
    while offset < total:
        answer = fetch(f"{url}?limit={PAGE}&offset={offset}")
        races += _races(answer)
        total = int(answer["MRData"]["total"])  # type: ignore[index]
        offset += PAGE
    return races


def _flat_results(races: list[dict[str, Any]]) -> list[Row]:
    return [
        {
            "driverId": r["Driver"]["driverId"],
            "number": int(r["number"]),
            "position": int(r["position"]),
            "positionText": r["positionText"],
            "grid": int(r["grid"]),
            "laps": int(r["laps"]),
            "points": float(r["points"]),
            "status": r["status"],
        }
        for race in races
        for r in race["Results"]
    ]


def _flat_laps(races: list[dict[str, Any]]) -> list[Row]:
    return [
        {
            "lap": int(lap["number"]),
            "driverId": t["driverId"],
            "position": int(t["position"]),
            "time": t["time"],
        }
        for race in races
        for lap in race["Laps"]
        for t in lap["Timings"]
    ]


def _flat_stops(races: list[dict[str, Any]]) -> list[Row]:
    return [
        {
            "driverId": p["driverId"],
            "lap": int(p["lap"]),
            "stop": int(p["stop"]),
            "duration": p.get("duration"),
        }
        for race in races
        for p in race["PitStops"]
    ]


_JOLPICA_TABLES = {"results": _flat_results, "laps": _flat_laps, "pitstops": _flat_stops}
