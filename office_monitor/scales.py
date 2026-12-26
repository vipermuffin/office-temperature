"""Axis ranges and tick marks. No UI code."""
import math
import time
from dataclasses import dataclass, replace
from typing import List, Optional, Tuple

Range = Optional[Tuple[float, float]]

_INTERVALS = (4, 5, 6, 7)
_KEEP_RATIO = 1.5  # how much fuller a new scale must be to replace one that still fits
_EPS = 1e-9
_TICK_MINUTES = (1, 2, 5, 10, 15, 30, 60)
_MAX_TICKS = 9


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


@dataclass(frozen=True)
class _Rules:
    """How one measurement's axis is chosen."""

    cushion: float
    steps: Tuple[float, ...]
    default: Axis  # shown when there is no data
    floor: Optional[float] = None
    ceiling: Optional[float] = None

    def limit(self, value: float) -> float:
        """value, kept within what the measurement can be."""
        if self.floor is not None:
            value = max(self.floor, value)
        if self.ceiling is not None:
            value = min(self.ceiling, value)
        return value

    def padded(self, data: Tuple[float, float], cushion: float) -> Tuple[float, float]:
        return (self.limit(self.limit(data[0]) - cushion),
                self.limit(self.limit(data[1]) + cushion))


_TEMPERATURE = _Rules(0.5, (0.5, 1.0, 2.0, 5.0, 10.0), Axis(68.0, 2.0, 4))
_HUMIDITY = _Rules(1.0, (1.0, 2.0, 5.0, 10.0, 20.0), Axis(20.0, 10.0, 4),
                   floor=0.0, ceiling=100.0)
_DEW_POINT = replace(_TEMPERATURE, default=Axis(30.0, 5.0, 4))


def choose_axes(temp: Range, second: Range,
                previous: Optional[Tuple[Axis, Axis]] = None,
                dew_point: bool = False) -> Tuple[Axis, Axis]:
    """(temperature axis, second axis) with equal interval counts. The second is for
    humidity, or for dew point if dew_point is true; previous must be for the same one.

    temp and second are the visible data (min, max) before the cushion. With no data
    (None), keep previous, or use a sensible default. Keeps previous unless data plus
    cushion no longer fits or a new choice is clearly tighter.
    """
    rules = (_TEMPERATURE, _DEW_POINT if dew_point else _HUMIDITY)
    if temp is None or second is None:
        return previous or (rules[0].default, rules[1].default)

    data = (temp, second)
    cushioned = [r.padded(d, r.cushion) for r, d in zip(rules, data)]
    fresh = _fresh_axes(cushioned, rules)

    if previous is not None and previous[0].intervals == previous[1].intervals:
        # Half of each cushion may be used up before rescaling, to avoid flicker.
        fits = all(_covers(axis, *r.padded(d, r.cushion / 2))
                   for axis, r, d in zip(previous, rules, data))
        if fits:
            old = _fill(previous, cushioned)
            if _fill(fresh, cushioned) < old * _KEEP_RATIO - _EPS:
                return previous
    return fresh


def _covers(axis: Axis, low: float, high: float) -> bool:
    return axis.low <= low + _EPS and axis.high >= high - _EPS


def _fill(axes: Tuple[Axis, Axis], data: list) -> float:
    """Product over both axes of the fraction of the axis the cushioned data fills."""
    result = 1.0
    for axis, (low, high) in zip(axes, data):
        result *= (high - low) / (axis.high - axis.low)
    return result


def _fresh_axes(data: list, rules: Tuple[_Rules, _Rules]) -> Tuple[Axis, Axis]:
    steps = [list(r.steps) for r in rules]
    while True:
        best, best_key = None, (0.0, False)
        for intervals in _INTERVALS:
            axes = tuple(_fit(d, s, intervals, r.floor, r.ceiling)
                         for d, s, r in zip(data, steps, rules))
            if None in axes:
                continue
            # Rounding makes equal fills compare equal; then prefer staying under
            # the ceiling.
            key = (round(_fill(axes, data), 9),
                   all(r.ceiling is None or a.high <= r.ceiling + _EPS
                       for a, r in zip(axes, rules)))
            if key > best_key:  # strict, so ties go to fewer intervals
                best, best_key = axes, key
        if best is not None:
            return best
        for s in steps:
            s.append(_next_step(s[-1]))


def _next_step(step: float) -> float:
    """The next number in the 1, 2, 5, 10, 20, 50... series."""
    scale = 10.0 ** math.floor(math.log10(step) + _EPS)
    for factor in (2, 5):
        if factor * scale > step * (1 + _EPS):
            return factor * scale
    return 10 * scale


def _fit(data: Tuple[float, float], steps: List[float], intervals: int,
         floor: Optional[float] = None,
         ceiling: Optional[float] = None) -> Optional[Axis]:
    """The axis with the smallest step that covers data, centred as well as it can be."""
    low, high = data
    for step in steps:
        first = math.ceil((high - step * intervals) / step - _EPS)
        last = math.floor(low / step + _EPS)
        if first > last:
            continue
        if floor is not None:
            first = max(first, math.ceil(floor / step - _EPS))
        if ceiling is not None:
            # If the ceiling cannot be honoured, overshoot it as little as possible.
            top = math.floor((ceiling - step * intervals) / step + _EPS)
            last = max(first, min(last, top))
        ideal = ((low + high) / 2 - step * intervals / 2) / step
        index = min(last, max(first, math.ceil(ideal - 0.5 - _EPS)))
        return Axis(float(index * step), step, intervals)
    return None


def time_ticks(start: float, end: float) -> List[Tuple[float, str]]:
    """(Unix time, label) at round local clock times within start..end, at most 9.

    Hourly labels look like '9 AM'; finer ones like '8:05'.
    """
    # Walking real time minute by minute stays correct across daylight saving changes.
    minutes = []
    for t in range(math.ceil((start - 1e-6) / 60) * 60, math.floor(end + 1e-6) + 1, 60):
        local = time.localtime(t)
        minutes.append((float(t), local.tm_hour, local.tm_min))

    spacing = _TICK_MINUTES[0]
    while True:
        ticks = [m for m in minutes if (m[1] * 60 + m[2]) % spacing == 0]
        if len(ticks) <= _MAX_TICKS or spacing >= 24 * 60:
            break
        spacing = next((s for s in _TICK_MINUTES if s > spacing), spacing + 60)

    result = []
    for t, hour, minute in ticks[-_MAX_TICKS:]:
        hour12 = hour % 12 or 12
        if spacing >= 60:
            label = "%d %s" % (hour12, "AM" if hour < 12 else "PM")
        else:
            label = "%d:%02d" % (hour12, minute)
        result.append((t, label))
    return result
