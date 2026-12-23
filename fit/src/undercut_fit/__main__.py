"""The fitting side's command line: `uv --directory fit run python -m undercut_fit <command>`."""

import argparse
import datetime as dt
import sys
from pathlib import Path

from undercut_fit import export, order, params, pull, quality, sources
from undercut_fit.cache import REPO, Store

FIRST_YEAR = 2023


def main(argv: list[str]) -> int:
    """Run one command; 0 is done, 1 is a finding, 2 is a bad command line."""
    parser = argparse.ArgumentParser(prog="undercut_fit", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    puller = commands.add_parser("pull", help="fill the cache from OpenF1 and Jolpica")
    puller.add_argument("--year", type=int, action="append", help="only this season (repeatable)")
    puller.add_argument("--source", choices=["openf1", "jolpica"], help="only this source")
    puller.add_argument("--refresh", action="store_true", help="fetch again what is cached")
    puller.add_argument("--accept", action="store_true", help="take data that changed at source")
    commands.add_parser("verify", help="check the cache against the committed hashes")
    commands.add_parser("quality", help="write docs/reports/data-quality.md")
    commands.add_parser("races", help="write each cached race as the file the engine reads")
    orders = commands.add_parser("order", help="write docs/reports/race-order.md")
    orders.add_argument("--engine", type=Path, default=REPO / "target" / "release" / "undercut")
    fitter = commands.add_parser("params", help="fit each race's parameters on the races before it")
    fitter.add_argument("race", nargs="+", help="a race id such as 2026-09, or a season")
    args = parser.parse_args(argv)
    if args.command == "pull":
        return _pull(args)
    if args.command == "quality":
        return _write("data-quality.md", quality.report(Store()))
    if args.command == "order":
        return _write("race-order.md", order.report(Store(), args.engine))
    if args.command == "races":
        store = Store()
        _say(f"wrote {len(export.write_races(store, list(quality.grands_prix(store))))} races")
        return 0
    if args.command == "params":
        store = Store()
        ids = [r["id"] for r in params.races(store) if {r["id"], r["id"][:4]} & set(args.race)]
        _say(f"wrote {len(params.write(store, ids))} parameter files")
        return 0
    return _verify()


def _pull(args: argparse.Namespace) -> int:
    # A session is left a day to settle: both sources correct their data in the first hours.
    settled = dt.datetime.now(dt.UTC) - dt.timedelta(days=1)
    before = settled.isoformat(timespec="seconds")
    years = args.year or list(range(FIRST_YEAR, settled.year + 1))
    flags = {"before": before, "refresh": args.refresh, "accept": args.accept}
    changed = []
    for name, puller, client in (
        ("openf1", pull.pull_openf1, sources.openf1),
        ("jolpica", pull.pull_jolpica, sources.jolpica),
    ):
        if args.source in {None, name}:
            fetch = client()
            for year in years:
                report = puller([year], fetch, Store(), **flags)
                changed += report.changed
                _say(f"{name} {year}: {report.fetched} tables fetched")
                for new in report.new_fields:
                    _say(f"  a field nobody reads yet: {new}")
    for table in changed:
        _say(f"changed at source since it was hashed: {table}")
    if changed and not args.accept:
        _say("kept the hashed data; --accept takes the new")
        return 1
    return 0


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
