"""Reproducing the page: one race is pulled, and a byte that differs is named."""

import json
from collections.abc import Sequence
from pathlib import Path

import pytest
from test_pull import RACE, STINT, FakeSource

from undercut_fit import cache, export, pull, replay, stamp
from undercut_fit.quality import RaceKey

OTHER = RACE | {"session_key": 30, "meeting_key": 3}


def test_only_the_asked_weekend_is_pulled(tmp_path: Path) -> None:
    store = cache.Store(cache=tmp_path / "cache", manifests=tmp_path / "snapshots")
    source = FakeSource({"sessions": [RACE, OTHER], "stints": [STINT]})
    pull.pull_openf1([2024], source, store, before="2026-12-23T00:00:00+00:00", only=2)
    assert set(store.manifest("openf1", 2024)) == {"20"}
    assert not [url for url in source.asked if "meeting_key=3" in url]


def test_a_race_is_found_among_the_committed_hashes() -> None:
    assert replay.find(cache.Store(), "2026-01").circuit == "Melbourne"
    with pytest.raises(SystemExit, match="2026-77"):
        replay.find(cache.Store(), "2026-77")


def test_a_table_corrected_at_the_source_is_named(tmp_path: Path) -> None:
    store = cache.Store(cache=tmp_path / "cache", manifests=tmp_path / "snapshots")
    before = "2026-12-23T00:00:00+00:00"
    pull.pull_openf1(
        [2024], FakeSource({"sessions": [RACE], "stints": [STINT]}), store, before=before
    )
    clean = cache.Store(cache=tmp_path / "elsewhere", manifests=store.manifests)
    moved = FakeSource({"sessions": [RACE], "stints": [STINT | {"lap_end": 11}]})

    def no_official(_url: str) -> object:
        return {"MRData": {"RaceTable": {"Races": []}, "total": "0"}}

    key = RaceKey(2024, "20", "14", "Spa-Francorchamps")
    assert replay.fetch(clean, key, moved, no_official) == ["openf1 2024 20 stints"]


def test_the_engine_is_built_from_the_source_unless_one_is_named(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A binary left over from an older checkout would prove the wrong code.
    monkeypatch.delenv("UNDERCUT_ENGINE", raising=False)
    assert replay.engine_command()[:2] == ["cargo", "run"]
    monkeypatch.setenv("UNDERCUT_ENGINE", "/undercut/undercut")
    assert replay.engine_command() == ["/undercut/undercut"]


def test_an_answer_that_differs_by_a_byte_is_named(tmp_path: Path) -> None:
    (tmp_path / "2026-01.calls.json").write_bytes(b"calls\n")
    (tmp_path / "2026-01.gaps.json").write_bytes(b"gaps\n")

    def engine(args: object) -> bytes:
        return b"calls\n" if "explore" in list(args) else b"gapz\n"  # type: ignore[call-overload]

    assert replay.compare("2026-01", Path("race.json"), engine, tmp_path) == ["gaps"]


def test_the_page_is_written_whole_and_stamped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = []

    def engine(args: Sequence[str]) -> bytes:
        asked.append(list(args))
        return args[0].encode()

    def rebuild(_: object, keys: list[RaceKey]) -> None:
        asked.append([f"build {keys[0].year} {keys[0].circuit}"])

    monkeypatch.setattr(replay, "SITE", tmp_path)
    monkeypatch.setattr(export, "write_races", rebuild)
    assert replay.publish("2026-01", cache.Store(), lambda _: None, engine) == 0
    assert [args[0] for args in asked] == ["build 2026 Melbourne", "explore", "gaps"]
    assert (tmp_path / "2026-01.gaps.json").read_bytes() == b"gaps"
    kept = cache.REPO / "docs" / "reports" / "backtest.json"
    assert (tmp_path / "backtest.json").read_bytes() == kept.read_bytes()
    stamped = json.loads((tmp_path / "2026-01.stamp.json").read_text(encoding="utf-8"))
    assert stamped == {"made_from": stamp.page("2026-01")}


def test_an_engine_that_changes_while_it_answers_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stamps = iter(["before", "after"])
    monkeypatch.setattr(replay, "SITE", tmp_path)
    monkeypatch.setattr(export, "write_races", lambda *_: None)
    monkeypatch.setattr(stamp, "page", lambda _: next(stamps))
    assert replay.publish("2026-01", cache.Store(), lambda _: None, lambda _: b"") == 1
    assert list(tmp_path.iterdir()) == []


def test_an_engine_built_elsewhere_is_never_stamped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(replay, "SITE", tmp_path)
    monkeypatch.setenv("UNDERCUT_ENGINE", "/undercut/undercut")
    assert replay.publish("2026-01", cache.Store(), lambda _: None, lambda _: b"") == 1
    assert list(tmp_path.iterdir()) == []
