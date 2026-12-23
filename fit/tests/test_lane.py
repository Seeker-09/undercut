"""Where a circuit's pit lane sits against the timing line, and stops whose clock is off it."""

from test_race import at, laps_of, one_stopper

from undercut_fit import lane, race

AFTER = lane.Lane(fixed="in", in_ms=2_700, out_ms=19_500, pass_ms=900)
"""The boxes are after the line, as at most circuits."""
BEFORE = lane.Lane(fixed="out", in_ms=16_100, out_ms=2_200, pass_ms=4_100)
"""The boxes are before it, as in Melbourne."""


def stopper(exit_s: float, lane_s: float | None) -> race.Race:
    """One car whose lap 3 ends at 275 s and whose pit row says this."""
    rows = [{"driver_number": 63, "lap_number": 3, "date": at(exit_s), "lane_duration": lane_s}]
    return race.assemble(one_stopper(pit=rows))[0]


def stop(built: race.Race) -> tuple[int | None, int | None]:
    lap = built.cars[0].laps[2]
    return lap.entry_ms, lap.exit_ms


def test_a_stop_that_fits_its_circuit_is_left_alone() -> None:
    built = stopper(277, 18.5)
    assert lane.settle(built, BEFORE) == []
    assert stop(built) == (258_500, 277_000)


def test_a_late_pit_clock_is_put_back_by_the_exit_where_the_boxes_are_before_the_line() -> None:
    # Melbourne 2026: Antonelli's row has him enter the lane 20 s after he had left it.
    built = stopper(316, 21)
    assert [i.kind for i in lane.settle(built, BEFORE)] == ["pit clock off the line"]
    assert stop(built) == (277_200 - 21_000, 277_200)


def test_a_late_pit_clock_is_put_back_by_the_entry_where_they_are_after_it() -> None:
    built = stopper(300, 22)
    assert len(lane.settle(built, AFTER)) == 1
    assert stop(built) == (272_300, 294_300)


def test_a_long_stop_is_no_fault() -> None:
    # Ten seconds more in the box, before the line: the car still leaves 2.2 s after crossing it.
    built = stopper(277.2, 28.5)
    assert lane.settle(built, BEFORE) == []


def test_a_wait_under_a_red_flag_is_left_alone() -> None:
    rows = laps_of(63, [90, 90, 95, 1700, 90, 90], out_laps=(4,))
    pit = [{"driver_number": 63, "lap_number": 3, "date": at(1850), "lane_duration": 1580.0}]
    built, _ = race.assemble(one_stopper(laps=rows, pit=pit))
    assert lane.settle(built, BEFORE) == []


def test_a_stop_nobody_timed_still_enters_the_lane_before_the_line() -> None:
    built, _ = race.assemble(one_stopper(pit=[]))
    assert lane.settle(built, BEFORE) == []  # the missing row is already reported
    assert stop(built) == (275_000 - 16_100, None)


def visits(count: int, in_ms: int, out_ms: int) -> list[lane.Visit]:
    """Stops with the boxes before the line: how long each stood varies, the way out does not."""
    return [lane.Visit(in_ms + 300 * (i - count // 2), out_ms, None) for i in range(count)]


def test_the_steady_side_of_the_lane_says_where_the_boxes_are() -> None:
    # Before the line, the time to it holds the stop itself, which varies; the way out does not.
    found = lane.measure({("Melbourne", 2024): visits(9, 16_100, 2_200)})
    assert found["Melbourne", 2024].fixed == "out"
    assert found["Melbourne", 2024].in_ms == 16_100
    found = lane.measure(
        {("Baku", 2024): [lane.Visit(1_200, 19_000 + 300 * i, None) for i in range(9)]}
    )
    assert found["Baku", 2024].fixed == "in"


def test_a_season_whose_clock_wanders_is_not_measured() -> None:
    good = visits(9, 16_100, 2_200)
    wild = [lane.Visit(16_100 - 4_000 * i, 2_200 + 4_000 * i, None) for i in range(9)]
    found = lane.measure({("Melbourne", 2024): good, ("Melbourne", 2026): wild})
    assert set(found) == {("Melbourne", 2024)}


def test_a_car_staying_out_covers_the_lane_at_racing_speed() -> None:
    # 16.1 s in the lane is 2.5 s in the box and 13.6 s at the limit, about 0.3 of racing speed.
    found = lane.measure({("Melbourne", 2024): visits(9, 16_100, 2_200)})
    assert found["Melbourne", 2024].pass_ms == round(0.3 * (16_100 - 2_500))


def test_a_lane_that_cuts_a_corner_is_told_by_the_lap_times() -> None:
    # Silverstone: 6 s in the lane to the line, yet an in-lap is no slower than a lap past it.
    cut = [lane.Visit(6_000, 23_000 + 300 * i, 5_900) for i in range(9)]
    assert lane.measure({("Silverstone", 2025): cut})["Silverstone", 2025].pass_ms == 5_900


def test_a_race_takes_the_nearest_season_that_could_be_measured() -> None:
    lanes = {("Melbourne", 2024): AFTER, ("Melbourne", 2025): BEFORE, ("Baku", 2026): AFTER}
    assert lane.nearest(lanes, "Melbourne", 2026) is BEFORE
    assert lane.nearest(lanes, "Melbourne", 2023) is AFTER
    assert lane.nearest(lanes, "Imola", 2025) is None


def test_the_file_reads_back_as_it_was_written() -> None:
    lanes = {("Mexico City", 2024): AFTER, ("Melbourne", 2024): BEFORE}
    assert lane.from_toml(lane.to_toml(lanes)) == lanes
