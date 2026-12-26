"""Readings, dew point, the live 8-hour window, and clock-change detection."""
import time
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

WINDOW_SECONDS = 8 * 60 * 60
SAMPLE_SECONDS = 10


def dew_point_f(temp_f: float, humidity: float) -> float:
    """Dew point in deg F (Magnus, a=17.62, b=243.12 C). Must not fail at 0% humidity."""
    raise NotImplementedError


@dataclass(frozen=True)
class Reading:
    """One sample. Both values are None when the sensor could not be read."""

    time: float  # Unix seconds
    temp_f: Optional[float] = None
    humidity: Optional[float] = None

    @property
    def ok(self) -> bool:
        return self.temp_f is not None and self.humidity is not None

    @property
    def dew_point_f(self) -> Optional[float]:
        raise NotImplementedError


class Window:
    """The most recent readings, oldest first, including failed ones."""

    def __init__(self, span: float = WINDOW_SECONDS) -> None:
        raise NotImplementedError

    @property
    def readings(self) -> List[Reading]:
        raise NotImplementedError

    def add(self, reading: Reading) -> None:
        """Append a reading and drop those older than span before it."""
        raise NotImplementedError

    def shift(self, seconds: float) -> None:
        """Move every reading in time, after the OS clock was changed."""
        raise NotImplementedError

    def time_range(self, now: float) -> Tuple[float, float]:
        """(start, end) of the time axis. end is now. At least 60 s, at most span."""
        raise NotImplementedError

    def temp_range(self) -> Optional[Tuple[float, float]]:
        """(min, max) of good readings, or None if there are none."""
        raise NotImplementedError

    def humidity_range(self) -> Optional[Tuple[float, float]]:
        raise NotImplementedError

    def last_good(self) -> Optional[Reading]:
        raise NotImplementedError


class ClockWatch:
    """Detects changes to the OS clock by comparing it with the monotonic clock."""

    def __init__(self, wall: Callable[[], float] = time.time,
                 mono: Callable[[], float] = time.monotonic) -> None:
        raise NotImplementedError

    def jump(self) -> float:
        """Seconds the wall clock jumped since the last call; 0.0 if under 2 s."""
        raise NotImplementedError
