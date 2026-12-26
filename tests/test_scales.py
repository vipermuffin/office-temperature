import os
import random
import time

import pytest

from office_monitor.scales import Axis, choose_axes, time_ticks

TEMP_STEPS = {0.5, 1, 2, 5, 10}
HUMIDITY_STEPS = {1, 2, 5, 10, 20}


def covers(axis, low, high):
    return axis.low <= low + 1e-9 and axis.high >= high - 1e-9


def check(axes, temp, humidity):
    t, h = axes
    assert t.intervals == h.intervals
    assert 4 <= t.intervals <= 7
    assert t.step in TEMP_STEPS and h.step in HUMIDITY_STEPS
    for axis in axes:
        assert (axis.low / axis.step).is_integer()
        assert len(axis.ticks()) == axis.intervals + 1
    assert covers(t, temp[0] - 0.5, temp[1] + 0.5)
    assert covers(h, max(0, humidity[0] - 1), min(100, humidity[1] + 1))
    assert h.low >= 0


def test_d11_example():
    t, h = choose_axes((77.6, 79.4), (40.0, 43.0))
    assert (t.low, t.high, t.step) == (77.0, 80.0, 0.5)
    check((t, h), (77.6, 79.4), (40.0, 43.0))


@pytest.mark.parametrize("temp,humidity", [
    ((72.0, 72.0), (40.0, 40.0)),      # flat
    ((45.0, 100.0), (5.0, 95.0)),      # wide
    ((70.0, 71.0), (0.0, 0.0)),
    ((70.0, 71.0), (0.0, 3.0)),
    ((70.0, 71.0), (100.0, 100.0)),
    ((70.0, 71.0), (97.0, 99.5)),
    ((70.0, 71.0), (0.0, 100.0)),
])
def test_edges(temp, humidity):
    check(choose_axes(temp, humidity), temp, humidity)


@pytest.mark.parametrize("humidity", [(100.0, 100.0), (97.0, 99.5)])
def test_stays_within_100_when_possible(humidity):
    assert choose_axes((70.0, 71.0), humidity)[1].high <= 100


def test_flat_data_is_centred():
    t, h = choose_axes((72.0, 72.0), (40.0, 40.0))
    assert (t.low + t.high) / 2 == pytest.approx(72.0, abs=t.step / 2)
    assert (h.low + h.high) / 2 == pytest.approx(40.0, abs=h.step / 2)


def test_absurd_data_extends_steps():
    t, h = choose_axes((-500.0, 5000.0), (-50.0, 200.0))
    assert t.intervals == h.intervals
    assert covers(t, -500.5, 5000.5) and covers(h, 0, 100)


def test_random_ranges():
    rng = random.Random(1234)
    previous = None
    for _ in range(3000):
        low = rng.uniform(40, 90)
        temp = (low, low + rng.choice([0, rng.random(), rng.uniform(0, 30)]))
        base = rng.uniform(0, 100)
        humidity = (base, min(100, base + rng.choice([0, rng.random() * 3, rng.uniform(0, 60)])))
        check(choose_axes(temp, humidity), temp, humidity)
        previous = choose_axes(temp, humidity, previous)
        t, h = previous
        assert t.intervals == h.intervals
        assert covers(t, *temp) and covers(h, *humidity)


def test_small_wobble_does_not_flicker():
    first = choose_axes((77.6, 79.4), (40.0, 43.0))
    axes = first
    for i in range(20):
        delta = 0.1 if i % 2 else -0.1
        axes = choose_axes((77.6 + delta, 79.5 + delta), (40.0 + delta, 43.0 + delta), axes)
        assert axes == first


def test_outgrowing_rescales():
    first = choose_axes((77.6, 79.4), (40.0, 43.0))
    temp = (77.6, 82.0)
    axes = choose_axes(temp, (40.0, 43.0), first)
    assert axes != first
    check(axes, temp, (40.0, 43.0))


def test_much_tighter_data_rescales():
    wide = choose_axes((60.0, 85.0), (20.0, 70.0))
    axes = choose_axes((72.0, 72.5), (40.0, 41.0), wide)
    assert axes == choose_axes((72.0, 72.5), (40.0, 41.0))
    assert axes != wide


def test_unequal_previous_is_replaced():
    bad = (Axis(70.0, 1.0, 4), Axis(30.0, 5.0, 5))
    t, h = choose_axes((71.0, 72.0), (40.0, 42.0), bad)
    assert t.intervals == h.intervals


def test_no_data():
    t, h = choose_axes(None, None)
    assert (t.low, t.high, h.low, h.high) == (68, 76, 20, 60)
    assert t.intervals == h.intervals
    assert choose_axes((70, 71), None) == (t, h)
    previous = choose_axes((50, 55), (60, 65))
    assert choose_axes(None, None, previous) == previous
    assert choose_axes(None, (40, 41), previous) == previous


def test_no_data_for_dew_point():
    t, d = choose_axes(None, None, dew_point=True)
    assert (t, d) == (Axis(68.0, 2.0, 4), Axis(30.0, 5.0, 4))
    previous = choose_axes((50, 55), (30, 35), dew_point=True)
    assert choose_axes(None, None, previous, True) == previous


@pytest.mark.parametrize("dew", [(-30.0, -28.0), (-0.3, 0.2), (99.8, 101.0),
                                 (-70.0, 60.0)])
def test_dew_point_axis_has_no_percent_limits(dew):
    t, d = choose_axes((72.0, 73.0), dew, dew_point=True)
    assert t.intervals == d.intervals
    assert covers(d, dew[0] - 0.5, dew[1] + 0.5)
    assert (d.low / d.step).is_integer()


def test_dew_point_follows_the_temperature_rules():
    """The same data gets the same axis on either side."""
    rng = random.Random(99)
    previous = None
    for _ in range(500):
        low = rng.uniform(-20, 110)
        data = (low, low + rng.choice([0, rng.random(), rng.uniform(0, 30)]))
        t, d = choose_axes(data, data, dew_point=True)
        assert t == d and t.step in TEMP_STEPS
        previous = choose_axes(data, data, previous, True)
        assert previous[0] == previous[1]


def test_dew_point_hysteresis_uses_half_the_temperature_cushion():
    first = choose_axes((72.0, 73.0), (40.0, 41.0), dew_point=True)
    assert (first[1].low, first[1].high) == (39.5, 41.5)
    assert choose_axes((72.0, 73.0), (40.0, 41.25), first, True) == first
    assert choose_axes((72.0, 73.0), (40.0, 41.3), first, True) != first


@pytest.fixture(autouse=True)
def chicago():
    old = os.environ.get("TZ")
    os.environ["TZ"] = "America/Chicago"
    time.tzset()
    yield
    if old is None:
        del os.environ["TZ"]
    else:
        os.environ["TZ"] = old
    time.tzset()


def at(month, day, hour, minute=0, second=0):
    return time.mktime((2027, month, day, hour, minute, second, 0, 0, -1))


def labels(ticks):
    times = [t for t, _ in ticks]
    assert times == sorted(set(times))
    assert len(ticks) <= 9
    return [label for _, label in ticks]


def test_one_minute():
    assert labels(time_ticks(at(1, 5, 8, 4, 30), at(1, 5, 8, 5, 30))) == ["8:05"]
    assert labels(time_ticks(at(1, 5, 8, 4), at(1, 5, 8, 5))) == ["8:04", "8:05"]


def test_25_minutes():
    ticks = time_ticks(at(1, 5, 8, 2), at(1, 5, 8, 27))
    assert labels(ticks) == ["8:05", "8:10", "8:15", "8:20", "8:25"]
    assert ticks[0][0] == at(1, 5, 8, 5)


def test_8_hours():
    assert labels(time_ticks(at(1, 5, 8), at(1, 5, 16))) == [
        "8 AM", "9 AM", "10 AM", "11 AM", "12 PM", "1 PM", "2 PM", "3 PM", "4 PM"]


def test_long_span():
    assert labels(time_ticks(at(1, 5, 0), at(1, 5, 12))) == [
        "12 AM", "2 AM", "4 AM", "6 AM", "8 AM", "10 AM", "12 PM"]


def test_midnight_and_noon():
    assert labels(time_ticks(at(1, 5, 23, 48), at(1, 6, 0, 12))) == [
        "11:50", "11:55", "12:00", "12:05", "12:10"]
    assert labels(time_ticks(at(1, 5, 20), at(1, 6, 4))) == [
        "8 PM", "9 PM", "10 PM", "11 PM", "12 AM", "1 AM", "2 AM", "3 AM", "4 AM"]
    assert labels(time_ticks(at(1, 5, 11, 48), at(1, 5, 12, 12))) == [
        "11:50", "11:55", "12:00", "12:05", "12:10"]


def test_spring_forward():
    start = at(3, 14, 0)
    ticks = time_ticks(start, start + 8 * 3600)
    assert labels(ticks) == ["12 AM", "1 AM", "3 AM", "4 AM", "5 AM", "6 AM",
                             "7 AM", "8 AM", "9 AM"]
    assert [t - start for t, _ in ticks] == [3600 * i for i in range(9)]


def test_fall_back():
    start = at(11, 7, 0)
    ticks = time_ticks(start, start + 8 * 3600)
    assert labels(ticks) == ["12 AM", "1 AM", "1 AM", "2 AM", "3 AM", "4 AM",
                             "5 AM", "6 AM", "7 AM"]
    assert [t - start for t, _ in ticks] == [3600 * i for i in range(9)]


@pytest.mark.parametrize("month,day", [(3, 14), (11, 7)])
def test_short_span_across_dst(month, day):
    start = at(month, day, 0, 30)
    ticks = time_ticks(start, start + 2 * 3600)
    labels(ticks)
    assert [t - start for t, _ in ticks] == [900 * i for i in range(9)]
