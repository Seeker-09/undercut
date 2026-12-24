"""The fitting side's command line: `uv --directory fit run python -m undercut_fit <command>`."""

import argparse
import datetime as dt
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from undercut_fit import backtest, export, lane, order, params, pull, quality, replay, sources
from undercut_fit.cache import REPO, Store

if TYPE_CHECKING:
    from collections.abc import Callable

FIRST_YEAR = 2023
NO_ANSWER = 3
"""The exit code where a source gave nothing usable: no finding either way."""


def main(argv: list[str]) -> int:
    """Run one command; 0 is done, 1 a finding, 2 a bad command line, 3 nothing usable came."""
    parser = argparse.ArgumentParser(prog="undercut_fit", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    puller = commands.add_parser("pull", help="fill the cache from OpenF1 and Jolpica")
    puller.add_argument("--year", type=int, action="append", help="only this season (repeatable)")
    puller.add_argument("--source", choices=["openf1", "jolpica"], help="only this source")
    puller.add_argument("--refresh", action="store_true", help="fetch again what is cached")
    puller.add_argument("--accept", action="store_true", help="take data that changed at source")
    commands.add_parser("verify", help="check the cache against the committed hashes")
    commands.add_parser("quality", help="write docs/reports/data-quality.md")
    commands.add_parser("circuits", help="measure each circuit's pit lane: data/circuits.toml")
    commands.add_parser("races", help="write each cached race as the file the engine reads")
    orders = commands.add_parser("order", help="write docs/reports/race-order.md")
    orders.add_argument("--engine", type=Path, default=REPO / "target" / "release" / "undercut")
    fitter = commands.add_parser("params", help="fit each race's parameters on the races before it")
    fitter.add_argument("race", nargs="+", help="a race id such as 2026-09, or a season")
    scorer = commands.add_parser("backtest", help="foretell a season's races and score it")
    scorer.add_argument("--season", type=int, default=2026)
    replayer = commands.add_parser("replay", help="pull one race and reproduce the page's numbers")
    replayer.add_argument("race", nargs="?", default="2026-01", help="a race the page shows")
    pager = commands.add_parser("page", help="write what the page shows of a race, stamped")
    pager.add_argument("race", nargs="?", default="2026-01", help="a race with cached data")
    args = parser.parse_args(argv)
    actions: dict[str, Callable[[], int]] = {
        "pull": lambda: _pull(args),
        "verify": _verify,
        "quality": lambda: _write("data-quality.md", quality.report(Store(), lane.load())),
        "circuits": _circuits,
        "races": _races,
        "order": lambda: _write("race-order.md", order.report(Store(), args.engine)),
        "params": lambda: _params(set(args.race)),
        "replay": lambda: replay.run(args.race, Store(), _say),
        "page": lambda: replay.publish(args.race, Store(), _say),
        "backtest": lambda: _done(f"wrote {backtest.write(args.season)}"),
    }
    try:
        return actions[args.command]()
    except sources.SourceError as e:
        return _no_answer(e)


def _no_answer(why: sources.SourceError) -> int:
    _say(f"A public data source gave nothing usable: {why}")
    if isinstance(why, sources.FetchError):
        _say("Try again later.")
    return NO_ANSWER


def _done(message: str) -> int:
    _say(message)
    return 0


def _circuits() -> int:
    store = Store()
    lanes = export.measure_lanes(store, list(quality.grands_prix(store)))
    lane.PATH.write_text(lane.to_toml(lanes), encoding="utf-8", newline="\n")
    return _done(f"measured {len(lanes)} pit lanes")


def _races() -> int:
    store = Store()
    written, left_out = export.write_races(store, list(quality.grands_prix(store)))
    for race in left_out:
        _say(f"left out {race}")
    return _done(f"wrote {len(written)} races")


def _params(asked: set[str]) -> int:
    store = Store()
    ids = [r["id"] for r in params.races(store) if {r["id"], r["id"][:4]} & asked]
    return _done(f"wrote {len(params.write(store, ids))} parameter files")


def _pull(args: argparse.Namespace) -> int:
    # A session is left a day to settle: both sources correct their data in the first hours.
    settled = dt.datetime.now(dt.UTC) - dt.timedelta(days=1)
    before = settled.isoformat(timespec="seconds")
    years = args.year or list(range(FIRST_YEAR, settled.year + 1))
    flags = {"before": before, "refresh": args.refresh, "accept": args.accept}
    changed = []
    silent: sources.SourceError | None = None
    for name, puller, client in (
        ("openf1", pull.pull_openf1, sources.openf1),
        ("jolpica", pull.pull_jolpica, sources.jolpica),
    ):
        if args.source in {None, name} and silent is None:
            fetch = client()
            for year in years:
                report = pull.Report()
                try:
                    puller([year], fetch, Store(), report=report, **flags)
                except sources.SourceError as e:
                    silent = e
                changed += report.changed
                _say(f"{name} {year}: {report.fetched} tables fetched")
                for new in report.new_fields:
                    _say(f"  a field nobody reads yet: {new}")
                if silent is not None:
                    break
    for table in changed:
        _say(f"changed at source since it was hashed: {table}")
    stopped = _no_answer(silent) if silent is not None else 0
    if changed and not args.accept:
        _say("kept the hashed data; --accept takes the new")
        return 1
    return stopped


def _verify() -> int:
    problems = Store().verify()
    for problem in problems:
        _say(problem)
    _say(f"{len(problems)} problems" if problems else "the cache is what was hashed")
    return 1 if problems else 0


def _write(name: str, text: str) -> int:
    path = REPO / "docs" / "reports" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    _say(f"wrote {path.relative_to(REPO)}")
    return 0


def _say(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
