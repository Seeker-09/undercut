"""The engine's running order against the official lap chart."""

from undercut_fit import order


def test_the_engines_lines_are_read() -> None:
    assert order.read("1 63 1\n1 12 2\n") == {(1, 63): 1, (1, 12): 2}


def test_only_laps_both_have_are_compared() -> None:
    official = {(1, 63): 1, (1, 12): 2, (2, 63): 1}
    ours = {(1, 63): 1, (1, 12): 3, (3, 63): 1}
    assert order.agree(ours, official) == (1, 2)
