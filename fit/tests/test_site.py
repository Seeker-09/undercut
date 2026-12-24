"""The page's prose is written by hand; every number and claim in it must be what the data says."""

import json
import re
from collections import Counter
from typing import Any

import pytest

from undercut_fit import stamp
from undercut_fit.cache import REPO

SITE = REPO / "site"
PAGE = (SITE / "index.html").read_text(encoding="utf-8")


def read(name: str) -> dict[str, Any]:
    answer: dict[str, Any] = json.loads((SITE / "data" / f"{name}.json").read_text("utf-8"))
    return answer


CALLS, GAPS, BACKTEST = read("2026-01.calls"), read("2026-01.gaps"), read("backtest")
STAY, SOFT, MEDIUM, HARD = range(4)
MEAN, LOW, HIGH = 4, 5, 6
NINE_IN_TEN = 0.9
MOMENTS = len(BACKTEST["scores"]["moments"])


def lap(code: str, number: int) -> dict[str, Any]:
    car = next(c for c in CALLS["cars"] if c["code"] == code)
    answer: dict[str, Any] = car["laps"][number - 1]
    return answer


def asked(code: str, number: int) -> dict[str, Any]:
    """What the gap finder found better for this car on this lap."""
    found: list[dict[str, Any]] = [
        q for q in GAPS["questions"] if (q["code"], q["lap"]) == (code, number)
    ]
    assert len(found) == 1, (code, number)
    return found[0]


def signed(x: float) -> str:
    return f"{x:+.1f}".replace("-", "\N{MINUS SIGN}")


def percent(x: float) -> str:
    return f"{100 * x:.0f}%"


def numbers() -> dict[str, str]:
    """What each `data-from` in the page must say."""
    hard = lap("LEC", 12)["options"][HARD]
    late = asked("LEC", 18)
    missed = asked("LIN", 33)
    tyres = BACKTEST["tyres"]
    saved = BACKTEST["scores"]["all"]["better_than_past"]
    long_shot = BACKTEST["calibration"]["points"][0]
    return {
        "futures": f"{CALLS['futures']:,}",
        "hard": signed(hard[MEAN]) + " points",
        "hard-low": signed(hard[LOW]),
        "hard-high": signed(hard[HIGH]),
        "notice-lec": f"{lap('LEC', 18)['notice_s']:.0f}",
        "notice-ham": f"{lap('HAM', 18)['notice_s']:.0f}",
        "late": f"{late['points']:.1f}",
        "late-low": signed(late["range"][0]),
        "late-high": signed(late["range"][1]),
        "lindblad": f"{missed['points']:.1f}",
        "lindblad-low": f"{missed['range'][0]:.1f}",
        "lindblad-high": f"{missed['range'][1]:.1f}",
        "notice-lin": f"{lap('LIN', 33)['notice_s']:.0f}",
        "judged": str(GAPS["judged"]),
        "named": str(sum(q["gap"] for q in GAPS["questions"])),
        "cannot": str(GAPS["cannot_tell"]),
        "races": str(BACKTEST["races"]),
        "saved": f"{saved['mean']:.2f}",
        "saved-low": f"{saved['low']:.2f}",
        "saved-high": f"{saved['high']:.2f}",
        "stop-engine": f"{BACKTEST['pirelli']['engine_laps_out']:.1f}",
        "stop-pirelli": f"{BACKTEST['pirelli']['pirelli_laps_out']:.1f}",
        "long-said": percent(long_shot["said"]),
        "long-happened": percent(long_shot["happened"]),
        "tyre-races": str(tyres["races"]),
        "tyre-held": percent(tyres["held"]["mean"]),
        "tyre-held-2026": percent(tyres["seasons"]["2026"]["held"]),
    }


def test_every_number_in_the_prose_is_the_datas() -> None:
    written = dict(re.findall(r'data-from="([\w-]+)">([^<]*)<', PAGE))
    assert written == numbers()


def test_the_page_shows_the_backtest_in_the_repository() -> None:
    kept = json.loads((REPO / "docs" / "reports" / "backtest.json").read_text("utf-8"))
    assert kept == BACKTEST


@pytest.mark.parametrize("number", [12, 18])
def test_neither_lap_was_clearly_a_stop(number: int) -> None:
    options = lap("LEC", number)["options"]
    assert options[HARD][LOW] < 0 < options[HARD][HIGH]
    assert all(options[tyre][LOW] <= 0 for tyre in (SOFT, MEDIUM))


def test_there_was_no_stop_to_make_on_lap_19() -> None:
    assert "no stop to make" in lap("LEC", 19)["options"]
    assert "no stop to make" in lap("HAM", 19)["options"]


def test_no_ferrari_call_is_named() -> None:
    late = asked("LEC", 18)
    assert "pitted on lap 25" in late["words"]
    assert late["range"][0] < 0 < late["range"][1]
    assert not [q for q in GAPS["questions"] if q["gap"] and q["code"] in {"LEC", "HAM"}]
    assert "names no missed chance for Ferrari" in PAGE


def test_what_the_page_shows_came_from_this_engine_and_these_parameters() -> None:
    again = "what it was made from has changed: run `undercut_fit backtest`, then `page`"
    assert BACKTEST["made_from"] == stamp.backtest(BACKTEST["season"]), again
    assert read("2026-01.stamp")["made_from"] == stamp.page("2026-01"), again


def test_the_ranges_behind_beyond_chance_hold_as_often_as_they_say() -> None:
    # Named calls rest on these ranges. They once held 58% of the time and nothing noticed.
    held = BACKTEST["tyres"]["held"]
    assert held["high"] >= NINE_IN_TEN, "clearly too sure: nothing may be named on such ranges"
    assert held["mean"] >= NINE_IN_TEN - 0.05


def test_every_named_call_held_each_time_it_was_asked_again() -> None:
    named = [q for q in GAPS["questions"] if q["gap"]]
    assert named
    for q in named:
        assert [a["laps_believed"] for a in q["again"]] == [0.5, 1.0, 2.0], q["words"]
        for a in q["again"]:
            assert a["range"][0] > 0, q["words"]
            assert a["points"] >= GAPS["smallest"], q["words"]


def test_the_ranges_missed_where_the_page_says() -> None:
    worst = {race for race in BACKTEST["tyres"]["worst"] if race.startswith("2026")}
    assert worst == {"2026-04", "2026-06"}
    assert "missing mostly in Miami and Monaco" in PAGE


def test_the_story_ran_as_told() -> None:
    assert lap("LEC", 12)["place"] == 1
    assert (lap("RUS", 12)["in"], lap("ANT", 12)["in"]) == (True, True)
    assert (lap("LEC", 12)["in"], lap("HAM", 12)["in"]) == (False, False)
    assert [lap(code, 58)["place"] for code in ("RUS", "ANT", "LEC", "HAM")] == [1, 2, 3, 4]


def test_the_one_named_and_those_like_it() -> None:
    named = [q for q in GAPS["questions"] if q["gap"]]
    assert [(q["code"], q["lap"], q["did"]["call"], q["better"]["call"]) for q in named] == [
        ("LIN", 33, "stay out", "pit for medium")
    ]
    assert (lap("LIN", 33)["place"], lap("LIN", 57)["place"]) == (7, 8)
    for code in ("GAS", "OCO", "BEA", "BOR"):
        alike = asked(code, 33)
        assert alike["better"]["call"] == "pit for medium"
        assert 0.6 < alike["points"] < 1.4
    assert "Gasly, Ocon, Bearman and Bortoleto look alike" in PAGE


def test_the_video_counts_what_the_data_counts() -> None:
    video = (REPO / "video" / "cut.mjs").read_text(encoding="utf-8")
    words = {1: "One call", 30: "On thirty others"}
    for count in (sum(q["gap"] for q in GAPS["questions"]), GAPS["cannot_tell"]):
        assert words[count] in video


def test_what_the_video_says_of_ferrari_is_what_the_data_says() -> None:
    video = (REPO / "video" / "cut.mjs").read_text(encoding="utf-8")
    first, second = (lap("LEC", number)["options"][HARD] for number in (12, 18))
    assert "Stopping for hard tyres comes out level with staying out" in video
    assert -0.25 < first[MEAN] < 0.25
    assert "from points lost to points gained" in video
    assert first[LOW] < -1 < 1 < first[HIGH]
    assert "Stopping looks a little better, and again it is too close to call" in video
    assert 0 < second[MEAN] < 0.75
    assert second[LOW] < 0 < second[HIGH]
    assert "worth nearly a point" in video
    assert 0.75 < asked("LIN", 33)["points"] < 1
    assert "on twenty races" in video
    assert BACKTEST["races"] == 20


def test_what_is_said_of_the_simpler_guesses_is_what_the_backtest_found() -> None:
    video = (REPO / "video" / "cut.mjs").read_text(encoding="utf-8")
    assert "It beats a simple guess at where cars finish" in video
    assert "It beat a simple guess" in PAGE
    assert BACKTEST["scores"]["all"]["better_than_past"]["low"] > 0
    assert "It does not beat Pirelli on when they stop" in video
    assert "No better than the window Pirelli publishes" in PAGE
    assert BACKTEST["pirelli"]["better_than_pirelli"]["mean"] < 0


def test_the_races_it_refuses_are_counted() -> None:
    moments = Counter(r["race"] for r in BACKTEST["refused"])
    assert sum(refused == MOMENTS for refused in moments.values()) == 3
    assert "in three of the season's races it refuses to answer" in PAGE


def test_the_verdict_speaks_the_engines_words() -> None:
    script = (SITE / "app.js").read_text(encoding="utf-8")
    calls = re.search(r"const CALLS = (\[.*?\]);", script)
    assert calls
    assert json.loads(calls[1]) == ["stay out", "pit for soft", "pit for medium", "pit for hard"]
    said = {q["better"]["call"] for q in GAPS["questions"]}
    assert {call for call in said if not call.startswith("lap ")} <= set(json.loads(calls[1]))


def test_the_seconds_written_as_words_are_the_datas() -> None:
    video = (REPO / "video" / "cut.mjs").read_text(encoding="utf-8")
    assert f"{lap('LEC', 18)['notice_s']:.0f}" == "8"
    assert "lasted eight seconds" in PAGE
    assert "eight seconds before Leclerc" in video


def test_the_page_judges_by_the_gap_finders_own_bars() -> None:
    script = (SITE / "app.js").read_text(encoding="utf-8")
    for name, home in (("GUESS", "decide.rs"), ("SMALLEST", "gaps.rs")):
        rust = (REPO / "crates/engine/src" / home).read_text(encoding="utf-8")
        ours, theirs = (
            re.search(rf"const {name}[^=]*= ([\d.]+);", text) for text in (script, rust)
        )
        assert ours, name
        assert theirs, name
        assert float(ours[1]) == float(theirs[1]), name


def test_a_late_font_never_moves_the_page() -> None:
    style = (SITE / "style.css").read_text(encoding="utf-8")
    assert re.findall(r"font-display: (\w+)", style) == ["optional"]


def test_a_dragged_slider_never_writes_the_address() -> None:
    # Safari throws at the 100th replaceState in ten seconds, and the answer stopped following.
    script = (SITE / "app.js").read_text(encoding="utf-8")
    asks = re.search(r"^function ask\(.*?^}", script, re.DOTALL | re.MULTILINE)
    assert asks
    writes = [line for line in script.splitlines() if "replaceState(" in line]
    assert len(writes) == 1
    assert "address = setTimeout(" in writes[0]
    assert writes[0] in asks[0]
    assert "clearTimeout(address)" in asks[0]


def test_an_address_is_followed_when_the_page_is_already_open() -> None:
    script = (SITE / "app.js").read_text(encoding="utf-8")
    assert 'addEventListener("hashchange", follow)' in script
    follows = re.search(r"^function follow\(.*?^}", script, re.DOTALL | re.MULTILINE)
    assert follows
    assert "location.hash" in follows[0]
    assert "clearTimeout(address)" in follows[0]


def test_a_race_that_is_slow_to_come_is_said_in_words() -> None:
    script = (SITE / "app.js").read_text(encoding="utf-8")
    start = re.search(r"^async function start\(.*?^}", script, re.DOTALL | re.MULTILINE)
    assert start
    waits, reads, stops = (start[0].index(x) for x in ("setTimeout(", "read(", "clearTimeout("))
    assert waits < reads < stops
    assert "still loading" in start[0]


def test_the_readme_says_what_the_page_says() -> None:
    readme = " ".join((REPO / "README.md").read_text(encoding="utf-8").split())
    n = numbers()
    for said in (
        f"it judged {n['judged']} calls and named one",
        f"foretells {n['races']} races of 2026: {n['saved']} places a car better",
        f"(90% range {n['saved-low']} to {n['saved-high']})",
        f"in {n['tyre-races']} races",
        f"held {n['tyre-held']} of the time",
        "Lindblad staying out on lap 33",
        "**too close to call**",
        f"{futures_of_a_call():,} race futures for one call",
        "Pirelli's published window is as good at foretelling the first stop",
    ):
        assert said in readme, said
    assert n["named"] == "1"
    pirelli = BACKTEST["pirelli"]["better_than_pirelli"]
    assert pirelli["low"] < 0 < pirelli["high"], "neither is clearly better"


def futures_of_a_call() -> int:
    """Four options, each played this many times."""
    rust = (REPO / "crates/engine/src/decide.rs").read_text(encoding="utf-8")
    sizes = [re.search(rf"const {name}: \w+ = (\d+);", rust) for name in ("BLOCKS", "FUTURES")]
    blocks, each = (int(size[1]) for size in sizes if size)
    return 4 * blocks * each


def test_the_command_that_proves_the_page_is_the_one_run_every_week() -> None:
    command = "docker run --rm $(docker build -q https://github.com/Seeker-09/undercut.git)"
    assert command in PAGE
    for place in ("README.md", ".github/workflows/replay.yml"):
        assert command in (REPO / place).read_text(encoding="utf-8"), place


def test_nothing_on_the_page_comes_from_another_site() -> None:
    script = (SITE / "app.js").read_text(encoding="utf-8")
    style = (SITE / "style.css").read_text(encoding="utf-8")
    assert not re.search(r'(?:src|href)="https?://[^"]+\.(?:js|css|woff2?)"', PAGE)
    assert "http" not in script.replace("http://www.w3.org/2000/svg", "")
    assert "http" not in style
