"""Readings, dew point, the live 8-hour window, and clock-change detection."""
import math
import time
from collections import deque
from dataclasses import dataclass, field, replace
from typing import Callable, List, Optional, Tuple

WINDOW_SECONDS = 8 * 60 * 60
SAMPLE_SECONDS = 10

_MIN_AXIS_SECONDS = 60
_MIN_JUMP_SECONDS = 2.0
_MAGNUS_A = 17.62
_MAGNUS_B = 243.12


def dew_point_f(temp_f: float, humidity: float) -> float:
    """Dew point in deg F (Magnus, a=17.62, b=243.12 C). Must not fail at 0% humidity."""
    temp_c = (temp_f - 32) * 5 / 9
    # The logarithm of 0 is undefined, so treat very dry air as 0.1%.
    gamma = (math.log(max(humidity, 0.1) / 100)
             + _MAGNUS_A * temp_c / (_MAGNUS_B + temp_c))
    return _MAGNUS_B * gamma / (_MAGNUS_A - gamma) * 9 / 5 + 32


@dataclass(frozen=True)
class Reading:
    """One sample. Both values are None when the sensor could not be read."""

    time: float  # Unix seconds
    temp_f: Optional[float] = None
    humidity: Optional[float] = None
    # Worked out once here, because every screen update looks at thousands of them.
    dew_point_f: Optional[float] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "dew_point_f",
                           dew_point_f(self.temp_f, self.humidity) if self.ok else None)

    @property
    def ok(self) -> bool:
        return self.temp_f is not None and self.humidity is not None


def _min_max(values: List[float]) -> Optional[Tuple[float, float]]:
    return (min(values), max(values)) if values else None


class Window:
    """The most recent readings, oldest first, including failed ones."""

    def __init__(self, span: float = WINDOW_SECONDS) -> None:
        self._span = span
        self._readings = deque()

    @property
    def readings(self) -> List[Reading]:
        return list(self._readings)

    def add(self, reading: Reading) -> None:
        """Append a reading and drop those older than span before it."""
        self._readings.append(reading)
        cutoff = reading.time - self._span
        while self._readings[0].time < cutoff:
            self._readings.popleft()

    def shift(self, seconds: float) -> None:
        """Move every reading in time, after the OS clock was changed."""
        self._readings = deque(replace(r, time=r.time + seconds)
                               for r in self._readings)

    def time_range(self, now: float) -> Tuple[float, float]:
        """(start, end) of the time axis. end is now. At least 60 s, at most span."""
        oldest = self._readings[0].time if self._readings else now
        length = max(_MIN_AXIS_SECONDS, min(now - oldest, self._span))
        return now - length, now

    def temp_range(self) -> Optional[Tuple[float, float]]:
        """(min, max) of good readings, or None if there are none."""
        return _min_max([r.temp_f for r in self._readings if r.ok])

    def humidity_range(self) -> Optional[Tuple[float, float]]:
        return _min_max([r.humidity for r in self._readings if r.ok])

    def dew_point_range(self) -> Optional[Tuple[float, float]]:
        return _min_max([r.dew_point_f for r in self._readings if r.ok])

    def last_good(self) -> Optional[Reading]:
        return next((r for r in reversed(self._readings) if r.ok), None)


class ClockWatch:
    """Detects changes to the OS clock by comparing it with the monotonic clock."""

    def __init__(self, wall: Callable[[], float] = time.time,
                 mono: Callable[[], float] = time.monotonic) -> None:
        self._wall = wall
        self._mono = mono
        self._offset = wall() - mono()

    def jump(self) -> float:
        """Seconds the wall clock jumped since the last call; 0.0 if under 2 s."""
        offset = self._wall() - self._mono()
        difference = offset - self._offset
        # Keep the old baseline for small differences so that they add up.
        if abs(difference) < _MIN_JUMP_SECONDS:
            return 0.0
        self._offset = offset
        return difference
