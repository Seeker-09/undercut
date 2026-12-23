"""Check the engine's race state against the official lap chart, position by position."""

import json
import subprocess
from pathlib import Path

from undercut_fit.cache import Store

type Order = dict[tuple[int, int], int]


def read(text: str) -> Order:
    """Read `undercut positions`: lap, car, position."""
    rows = (map(int, line.split()) for line in text.splitlines())
    return {(lap, car): position for lap, car, position in rows}


def agree(ours: Order, official: Order) -> tuple[int, int]:
    """Count the positions that match, out of those both have."""
    both = ours.keys() & official.keys()
    return sum(ours[k] == official[k] for k in both), len(both)


def report(store: Store, engine: Path) -> str:
    """Compare every race file's order with the official lap chart."""
    lines, matched, total = [], 0, 0
    for path in sorted((store.cache / "races").glob("*.json")):
        race = json.loads(path.read_text(encoding="utf-8"))
        year, number = race["season"], str(race["round"])
        car = {r["driverId"]: r["number"] for r in store.read("jolpica", year, number, "results")}
        chart = {
            (r["lap"], car[r["driverId"]]): r["position"]
            for r in store.read("jolpica", year, number, "laps")
            if r["driverId"] in car
        }
        printed = subprocess.run(  # noqa: S603 (our own binary, our own file)
            [engine, "positions", path], capture_output=True, text=True, check=True
        )
        right, of = agree(read(printed.stdout), chart)
        matched, total = matched + right, total + of
        lines.append(f"| {race['id']} | {race['circuit']} | {right} | {of} |")
    share = 100 * matched / total if total else 0.0
    return (
        "# The rebuilt race order against the official lap chart\n\n"
        "Written by `uv --directory fit run python -m undercut_fit order`; not edited by hand.\n"
        "Each time a car crosses the line, the engine's state at that moment gives its position;\n"
        "the official chart gives another. What is left is ties to the millisecond, and cars the\n"
        "engine already counts as stopped while the chart still ranks their last lap.\n\n"
        f"{matched} of {total} positions agree ({share:.2f}%).\n\n"
        "| Race | Circuit | Agree | Of |\n|---|---|---|---|\n" + "\n".join(lines) + "\n"
    )
