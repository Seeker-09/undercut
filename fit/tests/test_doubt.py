"""How far a race's own laps are to be believed, and whether a stated range holds."""

import json

import numpy as np
import pytest

from undercut_fit import doubt

RACES = [f"2024-{i:02d}" for i in range(1, 41)]

type Fact = tuple[float, float, float, float]


def said(race: str, share: float, fact: Fact, moment: int = 30) -> str:
    line = {"race": race, "moment": moment, "learning": share}
    return json.dumps(line | dict.fromkeys(doubt.FACTS, fact))


def a_past(true_sd: float) -> str:
    """Races whose part-way beliefs were really out by about `true_sd`."""
    rng = np.random.default_rng(3)
    lines = []
    for race in RACES:
        out = rng.normal() * true_sd
        # A tenth of the laps' worth is an error bar about three times as wide.
        lines += [said(race, s, (out, 0.1 / np.sqrt(s), 0, 0.001)) for s in doubt.SHARES]
    return "\n".join(lines) + "\n"


def test_the_share_is_the_one_whose_error_bars_match_the_errors() -> None:
    assert doubt.choose(doubt.read(a_past(0.1)), set(RACES)) == pytest.approx(1.0, abs=0.31)
    assert doubt.choose(doubt.read(a_past(0.3)), set(RACES)) == pytest.approx(0.11, abs=0.03)


def test_the_share_is_chosen_on_the_races_named_and_no_others() -> None:
    looks = doubt.read(a_past(0.3))
    mine = set(RACES[:20])
    spoilt = [
        look if look.race in mine else doubt.Look(look.race, look.share, 0, look.sd, 0, 0.001)
        for look in looks
    ]
    assert doubt.choose(spoilt, mine) == doubt.choose(looks, mine)
    assert doubt.choose(spoilt, set(RACES)) != doubt.choose(looks, set(RACES))


def test_a_handful_of_races_leaves_the_wary_share() -> None:
    looks = doubt.read(a_past(0.1))
    assert doubt.choose(looks, set(RACES[:4])) == doubt.WARY
    assert doubt.choose(looks, set(RACES[:5])) != doubt.WARY


def test_a_moment_the_later_laps_cannot_speak_to_is_left_out() -> None:
    lines = [
        said("2024-01", 1.0, (0, 1, 0, 0.36)),
        said("2024-01", 0.12, (0, 1, 0, 0.9)),
        said("2024-01", 1.0, (0, 1, 0, 0.35), moment=45),
        said("2024-01", 0.12, (0, 1, 0, 0.9), moment=45),
    ]
    looks = doubt.read("\n".join(lines))
    assert sorted((look.share, look.later_sd) for look in looks) == [
        (0.12, 0.9),
        (0.12, 0.9),
        (1.0, 0.35),
        (1.0, 0.35),
    ]


def test_a_range_allows_for_the_doubt_on_both_sides() -> None:
    # Out by 0.8: 1.645 times the 0.5 that 0.3 and 0.4 make together reaches that far.
    assert doubt.Look("a", 1.0, 0.8, 0.3, 0.0, 0.4).held
    assert not doubt.Look("a", 1.0, 0.8, 0.3, 0.0, 0.3).held
    assert not doubt.Look("a", 1.0, 0.0, 0.3, 0.8, 0.3).held


def test_the_check_reads_each_race_by_its_own_share() -> None:
    looks = doubt.read(a_past(0.3))
    found = doubt.check(looks, dict.fromkeys(RACES, 0.12))
    assert (found["races"], found["ranges"]) == (40, 80)
    assert found["held"]["low"] < 0.9 < found["held"]["high"]
    assert found["held_if_every_lap_counted_in_full"]["high"] < 0.7
    assert found["seasons"] == {
        "2024": {"races": 40, "held": pytest.approx(found["held"]["mean"])},
    }
    missed = {look.race for look in looks if look.share == 0.12 and not look.held}
    assert set(found["worst"]) == missed


def test_a_rough_later_answer_misses_an_honest_range_as_often_as_it_should() -> None:
    rng = np.random.default_rng(5)
    looks = [
        doubt.Look(f"2024-{i}", 1.0, rng.normal() * 0.3, 0.3, rng.normal() * 0.3, 0.3)
        for i in range(4000)
    ]
    found = doubt.alone(looks)
    # As rough as the belief itself: 1.645 is 1.163 of the two together, 75.5% of the time.
    assert found["expected"] == pytest.approx(0.755, abs=0.001)
    assert found["held"] == pytest.approx(0.755, abs=0.02)


def test_a_race_never_asked_at_its_own_share_is_no_silent_gap() -> None:
    looks = doubt.read(a_past(0.3))
    with pytest.raises(ValueError, match="2024-07"):
        doubt.check(looks, dict.fromkeys(RACES, 0.12) | {"2024-07": 0.11})
