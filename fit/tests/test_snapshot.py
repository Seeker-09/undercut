"""A snapshot's hash names exactly what was pulled, whatever order it arrived in."""

import math

import pytest

from undercut_fit.snapshot import canonical_bytes, snapshot_hash


def test_key_order_does_not_change_the_hash() -> None:
    assert snapshot_hash({"lap": 12, "compound": "SOFT"}) == snapshot_hash(
        {"compound": "SOFT", "lap": 12},
    )


def test_a_changed_value_changes_the_hash() -> None:
    assert snapshot_hash({"lap": 12, "time": 92.481}) != snapshot_hash({"lap": 12, "time": 92.482})


def test_list_order_is_kept() -> None:
    assert snapshot_hash([1, 2]) != snapshot_hash([2, 1])


def test_floats_are_written_exactly() -> None:
    # Shortest round-trip form: 0.1 + 0.2 is not 0.3, and the hash must see the difference.
    assert canonical_bytes(0.1 + 0.2) == b"0.30000000000000004"
    assert snapshot_hash(0.1 + 0.2) != snapshot_hash(0.3)


def test_the_bytes_are_compact_sorted_json() -> None:
    assert canonical_bytes({"b": [1, None], "a": "é"}) == '{"a":"é","b":[1,null]}'.encode()


def test_the_hash_is_sha256_hex() -> None:
    # sha256 of b"{}", so the hash can be checked with any other tool.
    assert snapshot_hash({}) == "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a"


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_a_non_finite_number_is_refused(bad: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        snapshot_hash({"time": bad})


@pytest.mark.parametrize("key", [1, 2.5, None, True])
def test_a_key_that_is_not_text_is_refused(key: object) -> None:
    # JSON keys are text: a number key sorts as a number here and as text once read back from
    # JSON, so the same data would hash two ways.
    with pytest.raises(TypeError, match="text"):
        snapshot_hash({"laps": {key: 92.4}})


def test_a_key_inside_a_list_is_checked_too() -> None:
    with pytest.raises(TypeError, match="text"):
        snapshot_hash({"stints": [{1: "SOFT"}]})


def test_a_snapshot_that_holds_itself_is_refused() -> None:
    laps: list[object] = []
    laps.append(laps)
    with pytest.raises(ValueError, match="circular"):
        snapshot_hash({"laps": laps})


def test_the_same_list_twice_is_not_circular() -> None:
    stint = [1, 2, 3]
    assert snapshot_hash({"a": stint, "b": stint}) == snapshot_hash(
        {"a": [1, 2, 3], "b": [1, 2, 3]}
    )
