"""The page's prose is written by hand; every number and claim in it must be what the data says."""

import json
import re
from typing import Any

import pytest

from undercut_fit.cache import REPO

SITE = REPO / "site"
PAGE = (SITE / "index.html").read_text(encoding="utf-8")


def read(name: str) -> dict[str, Any]:
    answer: dict[str, Any] = json.loads((SITE / "data" / f"{name}.json").read_text("utf-8"))
    return answer


CALLS, GAPS, BACKTEST = read("2026-01.calls"), read("2026-01.gaps"), read("backtest")
STAY, SOFT, MEDIUM, HARD = range(4)
MEAN, LOW, HIGH = 4, 5, 6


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
        "late-low": f"{late['range'][0]:.1f}",
        "late-high": f"{late['range'][1]:.1f}",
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


def test_lap_18_only_just_clears_the_bar() -> None:
    late = asked("LEC", 18)
    assert "pitted on lap 25" in late["words"]
    assert late["gap"]
    named = [q["chance"] for q in GAPS["questions"] if q["gap"]]
    assert late["chance"] == max(named)
    assert late["chance"] > 0.5 * GAPS["false_share"] * len(named) / GAPS["judged"]


def test_the_story_ran_as_told() -> None:
    assert lap("LEC", 12)["place"] == 1
    assert (lap("RUS", 12)["in"], lap("ANT", 12)["in"]) == (True, True)
    assert (lap("LEC", 12)["in"], lap("HAM", 12)["in"]) == (False, False)
    assert [lap(code, 58)["place"] for code in ("RUS", "ANT", "LEC", "HAM")] == [1, 2, 3, 4]


def test_the_other_gaps_come_down_to_one_moment() -> None:
    others = [q for q in GAPS["questions"] if q["gap"] and q["code"] != "LEC"]
    assert {q["better"]["call"] for q in others} == {"pit for medium"}
    assert sorted((q["lap"], q["code"], q["did"]["call"]) for q in others) == [
        (31, "BOR", "stay out"),
        (33, "BEA", "stay out"),
        (33, "BOR", "pit for hard"),
        (33, "GAS", "stay out"),
        (33, "LIN", "stay out"),
    ]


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


def test_nothing_on_the_page_comes_from_another_site() -> None:
    script = (SITE / "app.js").read_text(encoding="utf-8")
    style = (SITE / "style.css").read_text(encoding="utf-8")
    assert not re.search(r'(?:src|href)="https?://[^"]+\.(?:js|css|woff2?)"', PAGE)
    assert "http" not in script.replace("http://www.w3.org/2000/svg", "")
    assert "http" not in style
