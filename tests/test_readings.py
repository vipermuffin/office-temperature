from dataclasses import FrozenInstanceError, replace

import pytest

from office_monitor import readings
from office_monitor.readings import (ClockWatch, Reading, Window,
                                     WINDOW_SECONDS, dew_point_f)


def test_dew_point_known_value():
    assert dew_point_f(77, 50) == pytest.approx(56.9, abs=0.1)
    assert dew_point_f(70, 100) == pytest.approx(70)


def test_dew_point_at_zero_humidity():
    assert dew_point_f(72, 0) < -20


def test_reading_ok_and_dew_point():
    good = Reading(0, 77.0, 50.0)
    assert good.ok
    assert good.dew_point_f == dew_point_f(77, 50)
    missing = Reading(0)
    assert not missing.ok
    assert missing.dew_point_f is None
    assert Reading(0, 72.0, 0.0).ok


def test_window_trims_old_readings():
    window = Window(span=100)
    for t in range(0, 201, 10):
        window.add(Reading(t, 70, 30))
    times = [r.time for r in window.readings]
    assert times[0] == 100 and times[-1] == 200


def test_window_holds_eight_hours():
    window = Window()
    for i in range(4000):
        window.add(Reading(i * 10))
    readings = window.readings
    assert readings[-1].time - readings[0].time == WINDOW_SECONDS


def test_readings_is_a_copy():
    window = Window()
    window.add(Reading(0))
    window.readings.clear()
    assert len(window.readings) == 1


def test_time_range_grows_then_stops_at_span():
    window = Window(span=600)
    assert window.time_range(1000) == (940, 1000)
    window.add(Reading(1000))
    assert window.time_range(1000) == (940, 1000)
    assert window.time_range(1030) == (970, 1030)
    assert window.time_range(1300) == (1000, 1300)
    assert window.time_range(2000) == (1400, 2000)


def test_shift_moves_every_reading():
    window = Window()
    window.add(Reading(100, 70, 30))
    window.add(Reading(110))
    window.shift(-50)
    assert window.readings == [Reading(50, 70, 30), Reading(60)]


def test_ranges_skip_missing_readings():
    window = Window()
    assert window.temp_range() is None
    assert window.humidity_range() is None
    assert window.last_good() is None
    window.add(Reading(0))
    assert window.temp_range() is None
    assert window.last_good() is None
    window.add(Reading(10, 70, 35))
    window.add(Reading(20, 74, 31))
    window.add(Reading(30))
    assert window.temp_range() == (70, 74)
    assert window.humidity_range() == (31, 35)
    assert window.last_good() == Reading(20, 74, 31)


class Clocks:
    def __init__(self):
        self.wall = 10000.0
        self.mono = 50.0

    def tick(self, seconds, jump=0.0):
        self.mono += seconds
        self.wall += seconds + jump


@pytest.mark.parametrize("jump", [3600.0, -3600.0, 2.0, -2.0])
def test_clock_jump_is_reported_once(jump):
    clocks = Clocks()
    watch = ClockWatch(lambda: clocks.wall, lambda: clocks.mono)
    clocks.tick(10)
    assert watch.jump() == 0.0
    clocks.tick(10, jump)
    assert watch.jump() == pytest.approx(jump)
    clocks.tick(10)
    assert watch.jump() == 0.0


@pytest.mark.parametrize("step", [0.75, -0.75])
def test_small_clock_differences_accumulate(step):
    clocks = Clocks()
    watch = ClockWatch(lambda: clocks.wall, lambda: clocks.mono)
    results = []
    for _ in range(3):
        clocks.tick(10, step)
        results.append(watch.jump())
    assert results == [0.0, 0.0, pytest.approx(3 * step)]


def test_dew_point_is_worked_out_once_and_follows_replace(monkeypatch):
    reading = Reading(0, 77.0, 50.0)
    moved = replace(reading, time=5)
    assert moved.dew_point_f == reading.dew_point_f
    assert replace(reading, humidity=None).dew_point_f is None
    assert Reading(0, 77.0, 50.0) == reading
    assert hash(Reading(0, 77.0, 50.0)) == hash(reading)
    with pytest.raises(FrozenInstanceError):
        reading.dew_point_f = 1.0
    monkeypatch.setattr(readings, "dew_point_f", None)  # reading it computes nothing
    assert reading.dew_point_f == pytest.approx(56.9, abs=0.1)


def test_dew_point_range():
    window = Window()
    assert window.dew_point_range() is None
    window.add(Reading(0))
    assert window.dew_point_range() is None
    window.add(Reading(10, 70, 35))
    window.add(Reading(20, 74, 31))
    low, high = sorted((dew_point_f(70, 35), dew_point_f(74, 31)))
    assert window.dew_point_range() == (low, high)
