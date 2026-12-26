"""Axis ranges and tick marks. No UI code."""
from dataclasses import dataclass
from typing import List, Optional, Tuple

Range = Optional[Tuple[float, float]]


@dataclass(frozen=True)
class Axis:
    low: float
    step: float
    intervals: int

    @property
    def high(self) -> float:
        return self.low + self.step * self.intervals

    def ticks(self) -> List[float]:
        """intervals + 1 values from low to high."""
        return [self.low + self.step * i for i in range(self.intervals + 1)]


def choose_axes(temp: Range, humidity: Range,
                previous: Optional[Tuple[Axis, Axis]] = None) -> Tuple[Axis, Axis]:
    """(temperature axis, humidity axis) with equal interval counts.

    temp and humidity are the visible data (min, max) before the cushion. With no data
    (None), keep previous, or use a sensible default. Keeps previous unless data plus
    cushion no longer fits or a new choice is clearly tighter.
    """
    raise NotImplementedError


def time_ticks(start: float, end: float) -> List[Tuple[float, str]]:
    """(Unix time, label) at round local clock times within start..end, at most 9.

    Hourly labels look like '9 AM'; finer ones like '8:05'.
    """
    raise NotImplementedError
