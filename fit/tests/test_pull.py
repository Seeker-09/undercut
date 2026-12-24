"""The puller: what it asks for, what it keeps, and what it refuses."""

import json
import ssl
from http.client import IncompleteRead
from io import BytesIO
from pathlib import Path

import pytest

from undercut_fit import cache, pull, sources
from undercut_fit.snapshot import snapshot_hash

RACE = {
    "session_key": 20,
    "meeting_key": 2,
    "session_type": "Race",
    "session_name": "Race",
    "circuit_key": 7,
    "circuit_short_name": "Spa-Francorchamps",
    "date_start": "2024-07-28T13:00:00+00:00",
    "date_end": "2024-07-28T15:00:00+00:00",
    "year": 2024,
    "is_cancelled": False,
}
PRACTICE = RACE | {"session_key": 19, "session_type": "Practice", "session_name": "Practice 1"}
STINT = {
    "meeting_key": 2,
    "session_key": 20,
    "stint_number": 1,
    "driver_number": 63,
    "lap_start": 1,
    "lap_end": 10,
    "compound": "MEDIUM",
    "tyre_age_at_start": 0,
}


class FakeSource:
    """Answers like OpenF1: rows for the asked meeting, a 404 (None) when it has none."""

    def __init__(self, tables: dict[str, list[dict[str, object]]]) -> None:
        self.tables = tables
        self.asked: list[str] = []

    def __call__(self, url: str) -> object:
        self.asked.append(url)
        name = url.split("/v1/")[1].split("?", maxsplit=1)[0]
        return self.tables.get(name)


@pytest.fixture
def store(tmp_path: Path) -> cache.Store:
    return cache.Store(cache=tmp_path / "cache", manifests=tmp_path / "snapshots")


def pull_2024(
    source: sources.Fetch, store: cache.Store, *, refresh: bool = False, accept: bool = False
) -> pull.Report:
    before = "2026-12-23T00:00:00+00:00"
    return pull.pull_openf1([2024], source, store, before=before, refresh=refresh, accept=accept)


def test_a_pull_splits_a_meeting_into_its_sessions_and_hashes_each(store: cache.Store) -> None:
    source = FakeSource({"sessions": [PRACTICE, RACE], "stints": [STINT]})
    pull_2024(source, store)
    assert store.read("openf1", 2024, "20", "stints") == [STINT]
    assert store.read("openf1", 2024, "19", "stints") == []
    entry = store.manifest("openf1", 2024)["20"]
    assert entry["tables"]["stints"] == {"rows": 1, "sha256": snapshot_hash([STINT])}


def test_rows_hash_the_same_in_any_order(store: cache.Store) -> None:
    second = STINT | {"stint_number": 2, "lap_start": 11, "lap_end": 44, "compound": "HARD"}
    pull_2024(FakeSource({"sessions": [RACE], "stints": [STINT, second]}), store)
    before = store.manifest("openf1", 2024)
    report = pull_2024(
        FakeSource({"sessions": [RACE], "stints": [second, STINT]}), store, refresh=True
    )
    assert report.changed == []
    assert store.manifest("openf1", 2024) == before


def test_a_second_pull_asks_only_for_the_session_list(store: cache.Store) -> None:
    source = FakeSource({"sessions": [RACE], "stints": [STINT]})
    pull_2024(source, store)
    source.asked.clear()
    pull_2024(source, store)
    assert [u for u in source.asked if "/sessions?" not in u] == []


def test_a_pull_killed_before_its_hashes_were_written_is_finished_by_the_next(
    store: cache.Store,
) -> None:
    source = FakeSource({"sessions": [RACE], "stints": [STINT]})
    store.write("openf1", 2024, "20", "stints", [STINT])
    pull_2024(source, store)
    assert store.manifest("openf1", 2024)["20"]["tables"]["stints"]["rows"] == 1


def test_a_source_that_changed_after_the_race_is_reported_and_not_accepted(
    store: cache.Store,
) -> None:
    pull_2024(FakeSource({"sessions": [RACE], "stints": [STINT]}), store)
    before = store.manifest("openf1", 2024)
    corrected = FakeSource({"sessions": [RACE], "stints": [STINT | {"lap_end": 11}]})
    report = pull_2024(corrected, store, refresh=True)
    assert report.changed == ["openf1 2024 20 stints"]
    assert store.manifest("openf1", 2024) == before
    assert store.read("openf1", 2024, "20", "stints") == [STINT], "the cache keeps the named data"
    pull_2024(corrected, store, refresh=True, accept=True)
    assert store.manifest("openf1", 2024) != before


def test_verify_names_a_cached_file_that_no_longer_matches_its_hash(store: cache.Store) -> None:
    pull_2024(FakeSource({"sessions": [RACE], "stints": [STINT]}), store)
    assert store.verify() == []
    store.write("openf1", 2024, "20", "stints", [STINT | {"compound": "SOFT"}])
    assert store.verify() == ["openf1 2024 20 stints: the cached data is not what was hashed"]


def test_verify_names_a_missing_file(store: cache.Store) -> None:
    pull_2024(FakeSource({"sessions": [RACE], "stints": [STINT]}), store)
    store.path("openf1", 2024, "20", "stints").unlink()
    assert store.verify() == ["openf1 2024 20 stints: not in the cache (run the pull)"]


def test_verify_names_a_table_a_killed_pull_never_hashed(store: cache.Store) -> None:
    pull_2024(FakeSource({"sessions": [RACE], "stints": [STINT]}), store)
    manifest = store.manifest("openf1", 2024)
    del manifest["20"]["tables"]["stints"]
    store.write_manifest("openf1", 2024, manifest)
    assert store.verify() == ["openf1 2024 20 stints: cached but never hashed (run the pull)"]


@pytest.mark.parametrize(
    ("row", "problem"),
    [
        ({k: v for k, v in STINT.items() if k != "compound"}, "stints.compound is missing"),
        (STINT | {"lap_end": "ten"}, "stints.lap_end is str"),
        (STINT | {"stint_number": None}, "stints.stint_number is NoneType"),
        (STINT | {"stint_number": True}, "stints.stint_number is bool"),
    ],
)
def test_a_schema_break_stops_the_pull(
    store: cache.Store, row: dict[str, object], problem: str
) -> None:
    with pytest.raises(sources.SchemaError, match=problem):
        pull_2024(FakeSource({"sessions": [RACE], "stints": [row]}), store)
    assert not store.path("openf1", 2024, "20", "stints").exists()


def test_a_new_field_is_noted_not_refused(store: cache.Store) -> None:
    source = FakeSource({"sessions": [RACE], "stints": [STINT | {"rim_colour": "red"}]})
    assert pull_2024(source, store).new_fields == ["stints.rim_colour"]


def test_cancelled_and_unfinished_sessions_are_skipped(store: cache.Store) -> None:
    source = FakeSource(
        {
            "sessions": [
                RACE | {"is_cancelled": True},
                PRACTICE | {"date_end": "2026-12-23T01:00:00+00:00"},
            ]
        }
    )
    pull_2024(source, store)
    assert store.manifest("openf1", 2024) == {}


def test_race_only_tables_are_not_asked_for_on_a_practice_only_meeting(store: cache.Store) -> None:
    source = FakeSource({"sessions": [PRACTICE]})
    pull_2024(source, store)
    asked = {u.split("/v1/")[1].split("?")[0] for u in source.asked}
    assert "laps" in asked
    assert not asked & {"intervals", "pit", "overtakes"}


def test_jolpica_pages_are_joined(store: cache.Store) -> None:
    def race(laps: list[dict[str, object]]) -> dict[str, object]:
        return {"season": "2026", "round": "1", "raceName": "Test", "date": "2026-03-08"} | (
            {"Laps": laps} if laps else {}
        )

    def lap(number: int, driver: str) -> dict[str, object]:
        timing = {"driverId": driver, "position": "1", "time": "1:20.000"}
        return {"number": str(number), "Timings": [timing]}

    def source(url: str) -> object:
        races: list[dict[str, object]] = []
        total = 1
        if "/laps.json" in url:
            total = 150
            races = [race([lap(1, "a"), lap(2, "a")] if "offset=0" in url else [lap(2, "b")])]
        elif url.split("?", maxsplit=1)[0].endswith("2026.json"):
            races = [race([])]
        return {"MRData": {"total": str(total), "RaceTable": {"Races": races}}}

    pull.pull_jolpica([2026], source, store, before="2026-12-23T00:00:00+00:00")
    laps = store.read("jolpica", 2026, "1", "laps")
    assert [(r["lap"], r["driverId"]) for r in laps] == [(1, "a"), (2, "a"), (2, "b")]


class Source:
    """Answers like OpenF1, but falls silent when asked for `silent`."""

    def __init__(self, tables: dict[str, list[dict[str, object]]], silent: str) -> None:
        self.source, self.silent = FakeSource(tables), silent

    def __call__(self, url: str) -> object:
        if f"/{self.silent}?" in url:
            raise sources.FetchError(url)
        return self.source(url)


def test_a_table_that_comes_back_empty_is_an_outage_not_a_correction(store: cache.Store) -> None:
    pull_2024(FakeSource({"sessions": [RACE], "stints": [STINT]}), store)
    for accept in (False, True):
        with pytest.raises(sources.FetchError, match="openf1 2024 20 stints"):
            pull_2024(FakeSource({"sessions": [RACE]}), store, refresh=True, accept=accept)
    assert store.verify() == []


def test_a_pull_that_stops_part_way_leaves_the_cache_and_its_hashes_agreeing(
    store: cache.Store,
) -> None:
    pull_2024(FakeSource({"sessions": [RACE], "stints": [STINT]}), store)
    moved = Source({"sessions": [RACE], "stints": [STINT | {"lap_end": 11}]}, silent="weather")
    with pytest.raises(sources.FetchError):
        pull_2024(moved, store, refresh=True, accept=True)
    assert store.verify() == []


def test_a_new_field_is_noted_before_a_source_falls_silent(store: cache.Store) -> None:
    stint = STINT | {"rim_colour": "red"}
    report = pull.Report()
    before = "2026-12-23T00:00:00+00:00"
    source = Source({"sessions": [RACE], "stints": [stint]}, silent="weather")
    with pytest.raises(sources.FetchError):
        pull.pull_openf1([2024], source, store, before=before, report=report)
    assert report.new_fields == ["stints.rim_colour"]


class CutOff(BytesIO):
    """A body whose connection ends while it is read."""

    def read(self, *_: object) -> bytes:
        raise ssl.SSLError


@pytest.mark.parametrize(
    "broken", [CutOff(), BytesIO(b'["P\xc3'), BytesIO(b"[1"), IncompleteRead(b"[1")]
)
def test_an_answer_cut_off_part_way_is_asked_for_again(
    broken: BytesIO | IncompleteRead, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = []

    def urlopen(*_: object, **__: object) -> BytesIO:
        asked.append(1)
        if len(asked) > 1:
            return BytesIO(b"[1]")
        if isinstance(broken, IncompleteRead):
            raise broken
        return broken

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    monkeypatch.setattr("time.sleep", lambda _: None)
    assert sources.Http(limiters=())("https://api.openf1.org/v1/laps") == [1]


def test_the_limiter_keeps_a_source_inside_its_rate() -> None:
    now = [0.0]
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        now[0] += seconds

    limiter = sources.Limiter(per_window=2, window_s=60.0, clock=lambda: now[0], sleep=sleep)
    for _ in range(5):
        limiter.wait()
    assert now[0] >= 120.0
    assert len(slept) == 2


def test_the_cache_file_is_the_same_bytes_every_time(store: cache.Store) -> None:
    store.write("openf1", 2024, "20", "stints", [STINT])
    first = store.path("openf1", 2024, "20", "stints").read_bytes()
    store.write("openf1", 2024, "20", "stints", [STINT])
    assert store.path("openf1", 2024, "20", "stints").read_bytes() == first
    assert json.loads(json.dumps(store.read("openf1", 2024, "20", "stints"))) == [STINT]
