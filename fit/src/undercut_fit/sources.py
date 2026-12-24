"""The two public sources: their addresses, rate limits and the shape their rows must have.

OpenF1 (https://openf1.org) is the main one: laps, stints, stops, race control, weather, gaps.
Jolpica (https://github.com/jolpica/jolpica-f1) is the second opinion: the official results, lap
positions and stop times. F1's own archive (which FastF1 reads) has asked for an F1 TV login since
October 2026, so nothing here depends on it and anyone can rerun the pull.
"""

import http.client
import json
import time
import urllib.error
import urllib.request
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from undercut_fit.cache import Row

OPENF1 = "https://api.openf1.org/v1"
JOLPICA = "https://api.jolpi.ca/ergast/f1"

type Fetch = Callable[[str], object]

NUMBER = (int, float)
MAYBE_NUMBER = (int, float, type(None))
MAYBE_INT = (int, type(None))
MAYBE_TEXT = (str, type(None))


class SourceError(Exception):
    """Nothing usable came from a source."""


class SchemaError(SourceError):
    """A source's rows no longer have the shape the code reads."""


class FetchError(SourceError):
    """A source would not answer."""


@dataclass(frozen=True)
class Table:
    """One OpenF1 endpoint: its fields, and the kinds of session that have it."""

    name: str
    fields: dict[str, tuple[type, ...]]
    sessions: frozenset[str] = frozenset({"Practice", "Qualifying", "Race"})
    unread: frozenset[str] = frozenset()
    """Fields that exist and are kept, but that nothing reads, so their type is not checked."""


_RACE = frozenset({"Race"})
_KEYS: dict[str, tuple[type, ...]] = {"session_key": (int,), "meeting_key": (int,)}

OPENF1_TABLES = (
    Table(
        "drivers",
        _KEYS | {"driver_number": (int,), "name_acronym": MAYBE_TEXT, "team_name": MAYBE_TEXT},
        unread=frozenset(
            {
                "broadcast_name",
                "country_code",
                "first_name",
                "full_name",
                "headshot_url",
                "last_name",
                "team_colour",
            }
        ),
    ),
    Table(
        "laps",
        _KEYS
        | {
            "driver_number": (int,),
            "lap_number": (int,),
            "date_start": MAYBE_TEXT,
            "lap_duration": MAYBE_NUMBER,
            "duration_sector_1": MAYBE_NUMBER,
            "duration_sector_2": MAYBE_NUMBER,
            "duration_sector_3": MAYBE_NUMBER,
            "is_pit_out_lap": (bool,),
        },
        unread=frozenset(
            {
                "i1_speed",
                "i2_speed",
                "st_speed",
                "segments_sector_1",
                "segments_sector_2",
                "segments_sector_3",
            }
        ),
    ),
    Table(
        "stints",
        _KEYS
        | {
            "driver_number": (int,),
            "stint_number": (int,),
            "lap_start": MAYBE_INT,
            "lap_end": MAYBE_INT,
            "compound": MAYBE_TEXT,
            "tyre_age_at_start": MAYBE_INT,
        },
    ),
    Table(
        "race_control",
        _KEYS
        | {
            "date": (str,),
            "category": MAYBE_TEXT,
            "flag": MAYBE_TEXT,
            "scope": MAYBE_TEXT,
            "message": MAYBE_TEXT,
            "lap_number": MAYBE_INT,
            "driver_number": MAYBE_INT,
        },
        unread=frozenset({"sector", "qualifying_phase"}),
    ),
    Table(
        "weather",
        _KEYS
        | {
            "date": (str,),
            "air_temperature": NUMBER,
            "track_temperature": NUMBER,
            "rainfall": NUMBER,
        },
        unread=frozenset({"humidity", "pressure", "wind_direction", "wind_speed"}),
    ),
    Table(
        "position",
        _KEYS | {"date": (str,), "driver_number": (int,), "position": (int,)},
    ),
    Table(
        "session_result",
        _KEYS
        | {
            "driver_number": (int,),
            "position": (int, str, type(None)),  # "RT" for a car that retired from qualifying
            "number_of_laps": MAYBE_INT,
            "dnf": (bool,),
            "dns": (bool,),
            "dsq": (bool,),
        },
        unread=frozenset({"duration", "gap_to_leader", "points"}),
    ),
    Table(
        "starting_grid",
        _KEYS | {"driver_number": (int,), "position": (int,)},
        unread=frozenset({"lap_duration"}),
    ),
    Table(
        "pit",
        _KEYS
        | {
            "date": (str,),
            "driver_number": (int,),
            "lap_number": MAYBE_INT,
            "lane_duration": MAYBE_NUMBER,
        },
        sessions=_RACE,
        unread=frozenset({"pit_duration", "stop_duration"}),
    ),
    Table(
        "intervals",
        _KEYS
        | {
            "date": (str,),
            "driver_number": (int,),
            "gap_to_leader": (int, float, str, type(None)),
            "interval": (int, float, str, type(None)),
        },
        sessions=_RACE,
    ),
    Table(
        "overtakes",
        _KEYS
        | {
            "date": (str,),
            "overtaking_driver_number": (int,),
            "overtaken_driver_number": (int,),
            "position": (int,),
        },
        sessions=_RACE,
    ),
)


def check_shape(table: Table, rows: list[Row]) -> set[str]:
    """Refuse rows with a missing field or a wrong type; return any field nobody listed."""
    new = set()
    for row in rows:
        for name, types in table.fields.items():
            if name not in row:
                msg = f"{table.name}.{name} is missing from {row}"
                raise SchemaError(msg)
            # A bool is an int to isinstance; a lap number of True is still a break.
            if type(row[name]) not in types:
                msg = f"{table.name}.{name} is {type(row[name]).__name__} in {row}"
                raise SchemaError(msg)
        new |= row.keys() - table.fields.keys() - table.unread
    return {f"{table.name}.{name}" for name in new}


@dataclass
class Limiter:
    """Holds calls to `per_window` in any `window_s` seconds."""

    per_window: int
    window_s: float
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    _calls: deque[float] = field(default_factory=deque)

    def wait(self) -> None:
        """Return once another call fits in the window."""
        if len(self._calls) == self.per_window:
            free_at = self._calls.popleft() + self.window_s
            if (left := free_at - self.clock()) > 0:
                self.sleep(left)
        self._calls.append(self.clock())


@dataclass
class Http:
    """Fetches JSON inside a source's published rate limits, waiting out its refusals."""

    limiters: tuple[Limiter, ...]
    tries: int = 6

    def __call__(self, url: str) -> object:
        """Return the parsed body, or None where the source says it holds nothing (404)."""
        for attempt in range(self.tries):
            for limiter in self.limiters:
                limiter.wait()
            request = urllib.request.Request(url, headers={"User-Agent": "undercut-fit"})  # noqa: S310 (both bases are https constants)
            try:
                with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
                    answer: object = json.load(response)
                    return answer
            except urllib.error.HTTPError as e:
                if e.code == 404:  # noqa: PLR2004
                    return None
                if e.code not in {429, 500, 502, 503, 504}:
                    msg = f"{url}: HTTP {e.code}"
                    raise FetchError(msg) from e
            except (OSError, http.client.HTTPException, ValueError):
                pass  # no connection, one cut off part way, or half a JSON body
            time.sleep(min(60, 5 * 2**attempt))
        msg = f"{url}: no answer after {self.tries} tries"
        raise FetchError(msg)


def openf1() -> Http:
    """OpenF1's free tier: 3 requests a second, 30 a minute."""
    return Http((Limiter(3, 1.1), Limiter(30, 61.0)))


def jolpica() -> Http:
    """Jolpica: 4 requests a second, 500 an hour (we stay under it)."""
    return Http((Limiter(1, 0.5), Limiter(480, 3600.0)))
