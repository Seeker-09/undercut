"""The parameter file: no hindsight in it, and readable back as it was meant."""

import tomllib
from pathlib import Path
from typing import Any

import pytest
from test_pace import made_up_race

from undercut_fit import cache, doubt, params, policy
from undercut_fit.export import rules


def season(count: int = 6) -> list[dict[str, Any]]:
    races = []
    for i in range(1, count + 1):
        race = made_up_race(seed=i)
        race |= {"date": f"2026-0{i}-01", "name": f"Race {i}", "circuit": f"c{i}", "inputs": {}}
        race["result"] = [
            {"number": c["number"], "laps": 57, "status": "Finished"} for c in race["cars"]
        ]
        races.append(race)
    return races


def test_a_race_never_learns_from_itself_or_a_later_one() -> None:
    races = season()
    past = params.before(races, races[3])
    assert [r["id"] for r in past] == ["2026-01", "2026-02", "2026-03"]
    with pytest.raises(ValueError, match="2026-04, 2026-05"):
        params.fit(races[3], races[:5], rules(2026))


def test_changing_the_race_judged_changes_nothing_it_was_fitted_on() -> None:
    races = season()
    before = params.fit(races[5], params.before(races, races[5]), rules(2026))
    for car in races[5]["cars"]:
        for lap in car["laps"]:
            lap["time_ms"] += 9_000
    after = params.fit(races[5], params.before(races, races[5]), rules(2026))
    assert before == after


def test_the_file_reads_back_as_it_was_fitted() -> None:
    races = season()
    fitted = params.fit(races[5], params.before(races, races[5]), rules(2026))
    read = tomllib.loads(params.to_toml(fitted))
    assert read["fitted_through"] == "2026-05-01"
    assert read["pace"]["trend"]["mean"] == pytest.approx(fitted["pace"]["trend"]["mean"], rel=1e-5)
    assert read["pace"]["trend"]["mean"] == pytest.approx(0.05, abs=0.01)
    assert read["rules"]["points"][:3] == [25, 18, 15]


@pytest.mark.parametrize(
    ("value", "text"),
    [(1.0, "1.0"), (0.1234567, "0.123457"), (1e-9, "1e-09"), (True, "true"), ([1, 2], "[1, 2]")],
)
def test_values_are_toml(value: object, text: str) -> None:
    assert params._value(value) == text  # noqa: SLF001
    assert tomllib.loads(f"x = {text}")["x"] == pytest.approx(value, rel=1e-5)


def test_fitting_one_race_touches_no_other_races_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Earlier races are fitted on the way, to weigh their calls; their own files are not half-done
    # copies of that.
    races = season()
    asked: list[str] = []

    def engine(_: object, race_ids: list[str], folder: Path) -> policy.Calls:
        asked.extend(race_ids)
        # Teams' habits are weighed by an engine that already doubts a race's laps as it will.
        drafts = [(folder / f"{race}.toml").read_text(encoding="utf-8") for race in race_ids]
        assert all(f"learning = {doubt.WARY}" in draft for draft in drafts)
        return policy.read("")

    monkeypatch.setattr(params, "races", lambda _: races)
    monkeypatch.setattr(params, "path_for", lambda race: tmp_path / f"{race}.toml")

    def believed(_: object, race_ids: list[str], folder: Path) -> list[doubt.Look]:
        assert race_ids == ["2026-01", "2026-02", "2026-03"]
        assert all((folder / f"{race}.toml").exists() for race in race_ids)
        return []

    monkeypatch.setattr(doubt, "ask_engine", believed)
    monkeypatch.setattr(policy, "ask_engine", engine)
    assert params.write(cache.Store(), ["2026-04"]) == ["2026-04"]
    assert asked == ["2026-01", "2026-02", "2026-03"]
    assert [p.name for p in tmp_path.iterdir()] == ["2026-04.toml"]
    written = (tmp_path / "2026-04.toml").read_text(encoding="utf-8")
    assert "[policy]" in written
    assert f"learning = {doubt.WARY}" in written


def test_each_race_takes_the_share_its_own_past_chose(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    races = season()
    monkeypatch.setattr(params, "races", lambda _: races)
    monkeypatch.setattr(params, "path_for", lambda race: tmp_path / f"{race}.toml")
    monkeypatch.setattr(policy, "ask_engine", lambda *_: policy.read(""))
    monkeypatch.setattr(doubt, "ask_engine", lambda *_: [])
    monkeypatch.setattr(doubt, "choose", lambda _, past: len(past) / 100)
    params.write(cache.Store(), ["2026-03", "2026-05"])
    learning = {
        path.stem: tomllib.loads(path.read_text(encoding="utf-8"))["pace"]["learning"]
        for path in tmp_path.iterdir()
    }
    assert learning == {"2026-03": 0.02, "2026-05": 0.04}
