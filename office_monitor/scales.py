"""Axis ranges and tick marks. No UI code."""
import math
import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

Range = Optional[Tuple[float, float]]

_TEMP_CUSHION = 0.5
_HUMIDITY_CUSHION = 1.0
_TEMP_STEPS = (0.5, 1.0, 2.0, 5.0, 10.0)
_HUMIDITY_STEPS = (1.0, 2.0, 5.0, 10.0, 20.0)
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


def choose_axes(temp: Range, humidity: Range,
                previous: Optional[Tuple[Axis, Axis]] = None) -> Tuple[Axis, Axis]:
    """(temperature axis, humidity axis) with equal interval counts.

    temp and humidity are the visible data (min, max) before the cushion. With no data
    (None), keep previous, or use a sensible default. Keeps previous unless data plus
    cushion no longer fits or a new choice is clearly tighter.
    """
    if temp is None or humidity is None:
        return previous or (Axis(68.0, 2.0, 4), Axis(20.0, 10.0, 4))

    humidity = (_percent(humidity[0]), _percent(humidity[1]))
    temp_range = (temp[0] - _TEMP_CUSHION, temp[1] + _TEMP_CUSHION)
    humidity_range = (_percent(humidity[0] - _HUMIDITY_CUSHION),
                      _percent(humidity[1] + _HUMIDITY_CUSHION))
    fresh = _fresh_axes(temp_range, humidity_range)

    if previous is not None and previous[0].intervals == previous[1].intervals:
        # Half of each cushion may be used up before rescaling, to avoid flicker.
        half_t, half_h = _TEMP_CUSHION / 2, _HUMIDITY_CUSHION / 2
        fits = (_covers(previous[0], temp[0] - half_t, temp[1] + half_t)
                and _covers(previous[1], _percent(humidity[0] - half_h),
                            _percent(humidity[1] + half_h)))
        if fits:
            old = _fill(previous, temp_range, humidity_range)
            if _fill(fresh, temp_range, humidity_range) < old * _KEEP_RATIO - _EPS:
                return previous
    return fresh


def _percent(value: float) -> float:
    return min(100.0, max(0.0, value))


def _covers(axis: Axis, low: float, high: float) -> bool:
    return axis.low <= low + _EPS and axis.high >= high - _EPS


def _fill(axes: Tuple[Axis, Axis], temp: Tuple[float, float],
          humidity: Tuple[float, float]) -> float:
    """Product over both axes of the fraction of the axis the cushioned data fills."""
    result = 1.0
    for axis, (low, high) in zip(axes, (temp, humidity)):
        result *= (high - low) / (axis.high - axis.low)
    return result


def _fresh_axes(temp: Tuple[float, float],
                humidity: Tuple[float, float]) -> Tuple[Axis, Axis]:
    temp_steps = list(_TEMP_STEPS)
    humidity_steps = list(_HUMIDITY_STEPS)
    while True:
        best, best_key = None, (0.0, False)
        for intervals in _INTERVALS:
            t = _fit(temp, temp_steps, intervals)
            h = _fit(humidity, humidity_steps, intervals, floor=0.0, ceiling=100.0)
            if t is None or h is None:
                continue
            # Rounding makes equal fills compare equal; then prefer staying within 100%.
            key = (round(_fill((t, h), temp, humidity), 9), h.high <= 100.0 + _EPS)
            if key > best_key:  # strict, so ties go to fewer intervals
                best, best_key = (t, h), key
        if best is not None:
            return best
        temp_steps.append(_next_step(temp_steps[-1]))
        humidity_steps.append(_next_step(humidity_steps[-1]))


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
