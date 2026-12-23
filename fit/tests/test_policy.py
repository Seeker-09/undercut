"""Teams' habits come back from calls made by known habits."""

import numpy as np
import pytest

from undercut_fit import policy

TRUE = np.array([-2.7, 0.2, 1.6, 0.7, -0.3, 2.0, -1.0])


def calls(count: int = 40_000) -> str:
    rng = np.random.default_rng(5)
    known = np.column_stack(
        [
            rng.uniform(-10, 5, count),
            rng.random(count) < 0.1,
            rng.random(count) < 0.1,
            rng.integers(0, 3, count),
            rng.random(count),
            rng.random(count),
        ]
    )
    odds = 1 / (1 + np.exp(-(TRUE[0] + known @ TRUE[1:])))
    stopped = rng.random(count) < odds
    rows = (
        f"2026-{1 + i % 2:02d} 4 9 " + " ".join(f"{v:.3f}" for v in k) + f" {int(s)}"
        for i, (k, s) in enumerate(zip(known, stopped, strict=True))
    )
    return "\n".join(rows) + "\n\n"


def test_habits_come_back() -> None:
    fitted = policy.fit(policy.read(calls()), {"2026-01", "2026-02"})
    assert list(fitted.values()) == pytest.approx(TRUE, abs=0.15)


def test_only_the_races_named_are_learnt_from() -> None:
    seen = policy.read(calls())
    first = policy.fit(seen, {"2026-01"})
    spoilt = policy.Calls(
        seen.race,
        seen.known,
        np.where([r == "2026-02" for r in seen.race], 1 - seen.stopped, seen.stopped),
    )
    assert policy.fit(spoilt, {"2026-01"}) == first
    assert policy.fit(spoilt, {"2026-02"}) != policy.fit(seen, {"2026-02"})


def test_with_nothing_read_the_starting_guess_stands() -> None:
    assert list(policy.fit(policy.read(""), set()).values()) == list(policy.BEFORE_ANY)
