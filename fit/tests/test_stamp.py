"""The stamp moves with anything that can move an answer, and with nothing else."""

import json
import shutil
from pathlib import Path

import pytest

from undercut_fit import stamp
from undercut_fit.cache import REPO

RACE = "2026-01"
KEPT = ("crates", "data/params", "data/pirelli", "data/rules", "data/snapshots", "fit/src")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """Copy everything the stamps read."""
    for folder in KEPT:
        shutil.copytree(REPO / folder, tmp_path / folder)
    for name in ("Cargo.lock", "data/circuits.toml", "fit/uv.lock"):
        shutil.copy(REPO / name, tmp_path / name)
    return tmp_path


def change(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, path
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def moved(root: Path) -> tuple[bool, bool]:
    """Whether the page's stamp is another than this repository's, and the backtest's."""
    return (
        stamp.page(RACE, root) != stamp.page(RACE),
        stamp.backtest(2026, root) != stamp.backtest(2026),
    )


def test_a_copy_has_the_same_stamps(root: Path) -> None:
    assert moved(root) == (False, False)


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("crates/engine/src/gaps.rs", "SMALLEST: f64 = 0.5", "SMALLEST: f64 = 0.4"),
        ("data/params/2026-01.toml", "learning = 0.", "learning = 1."),
        ("fit/src/undercut_fit/race.py", "import ", "import os, "),
        ("data/circuits.toml", "= ", "= 1"),
    ],
)
def test_what_makes_the_pages_answers_moves_both(root: Path, name: str, old: str, new: str) -> None:
    change(root / name, old, new)
    assert moved(root) == (True, True)


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("fit/src/undercut_fit/doubt.py", "CLEAR_S = 0.35", "CLEAR_S = 0.3"),
        ("data/params/2024-05.toml", "learning = 0.", "learning = 1."),
    ],
)
def test_what_only_the_backtest_reads_moves_only_its(
    root: Path, name: str, old: str, new: str
) -> None:
    change(root / name, old, new)
    assert moved(root) == (False, True)


def test_comments_and_tests_move_neither(root: Path) -> None:
    gaps = root / "crates/engine/src/gaps.rs"
    text = "// Because of Melbourne.\n" + gaps.read_text(encoding="utf-8") + "\n// The end.\n"
    gaps.write_text(text, encoding="utf-8")
    doubt = root / "fit/src/undercut_fit/doubt.py"
    doubt.write_text("# Of ten.\n" + doubt.read_text(encoding="utf-8"), encoding="utf-8")
    assert moved(root) == (False, False)


def repull(root: Path, meeting: int) -> None:
    """Have the source correct one table of that weekend's race."""
    path = root / "data/snapshots/openf1/2026.json"
    pulled = json.loads(path.read_text(encoding="utf-8"))
    race = next(
        s for s in pulled.values() if s["meeting_key"] == meeting and s["session_name"] == "Race"
    )
    race["tables"]["laps"]["sha256"] = "0" * 64
    path.write_text(json.dumps(pulled), encoding="utf-8")


def test_a_corrected_pull_moves_what_was_made_from_it(root: Path) -> None:
    melbourne = 1279
    repull(root, melbourne)
    assert moved(root) == (True, True)


def test_another_races_pull_leaves_this_page_alone(root: Path) -> None:
    melbourne = 1279
    openf1 = json.loads((root / "data/snapshots/openf1/2026.json").read_text(encoding="utf-8"))
    races = (s["meeting_key"] for s in openf1.values() if s["session_name"] == "Race")
    repull(root, next(meeting for meeting in races if meeting != melbourne))
    assert moved(root) == (False, True)


def test_only_the_packages_that_reach_an_answer_count(root: Path) -> None:
    lock = root / "Cargo.lock"
    version = 'name = "{}"\nversion = "'
    change(lock, version.format("proptest"), version.format("proptest") + "9")
    assert moved(root) == (False, False)
    # Needed by rand_chacha, which the engine names: reached, not listed.
    change(lock, version.format("ppv-lite86"), version.format("ppv-lite86") + "9")
    assert moved(root) == (True, True)


def test_numpy_draws_the_backtests_ranges(root: Path) -> None:
    named = 'name = "numpy"\nversion = "'
    change(root / "fit/uv.lock", named, named + "9")
    assert moved(root) == (False, True)


def test_a_part_that_is_gone_is_said_and_not_passed_over(root: Path) -> None:
    (root / "fit/src/undercut_fit/lane.py").unlink()
    with pytest.raises(FileNotFoundError, match=r"lane\.py"):
        stamp.page(RACE, root)


def test_a_season_never_pulled_has_no_backtest(root: Path) -> None:
    with pytest.raises(FileNotFoundError, match="2031"):
        stamp.backtest(2031, root)
