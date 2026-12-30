import subprocess
import sys
from pathlib import Path

import pytest

from office_monitor import sensor
from office_monitor.sensor import SensorError, Si7021, SimulatedSensor


def reply(raw):
    data = bytes([raw >> 8, raw & 0xFF])
    return data + bytes([sensor._crc8(data)])


# 0x6000 -> 40.875 %RH; 0x6600 -> 23.1634375 C = 73.6941875 F
RH = reply(0x6000)
TEMP = reply(0x6600)
TEMP_F = 73.6941875


class FakeBus:
    """Stands in for the transport; serves scripted replies or raises them."""

    def __init__(self, *replies, open_errors=()):
        self.replies = list(replies)
        self.open_errors = list(open_errors)
        self.written = []
        self.sleeps = []
        self.opened = 0
        self.closed = 0

    def __call__(self, path):
        if self.open_errors:
            raise self.open_errors.pop(0)
        self.opened += 1
        return self

    def write(self, data):
        self.written.append(data)

    def read(self, count):
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        self.closed += 1


def make(bus, **kwargs):
    return Si7021(transport=bus, sleep=bus.sleeps.append, **kwargs)


@pytest.mark.parametrize("data, crc", [(b"\x68\x3a", 0x7C), (b"\xdc", 0x79),
                                       (b"\x00\x00", 0x00)])
def test_crc(data, crc):
    assert sensor._crc8(data) == crc


def test_conversion_and_protocol():
    bus = FakeBus(RH, TEMP)
    temp_f, humidity = make(bus).read()
    assert temp_f == pytest.approx(TEMP_F)
    assert humidity == pytest.approx(40.875)
    assert bus.written == [b"\xf5", b"\xf3"]
    assert bus.sleeps == [0.03, 0.03]


def test_status_bits_are_ignored():
    bus = FakeBus(reply(0x6003), reply(0x6602))
    assert make(bus).read() == pytest.approx((TEMP_F, 40.875))


@pytest.mark.parametrize("replies", [
    [RH[:2] + bytes([RH[2] ^ 1])],          # bad checksum on humidity
    [RH, TEMP[:2] + bytes([TEMP[2] ^ 1])],  # bad checksum on temperature
    [b"\x00\x00\x00"],
    [RH, b"\x00\x00\x00"],
    [reply(0x0002)],                        # only status bits set
    [RH, reply(0x0800)],                    # below -40 C
    [RH, reply(0xFFFC)],                    # above 125 C
    [RH[:2]],
    [RH, b""],
    [OSError("bus error")],
])
def test_rejected_attempt_is_retried(replies):
    bus = FakeBus(*replies, RH, TEMP)
    device = make(bus)
    assert device.read() == pytest.approx((TEMP_F, 40.875))
    assert device.retries == 1
    assert (bus.opened, bus.closed) == (2, 1)
    assert 0.05 in bus.sleeps


def test_three_failures_then_recovery():
    bus = FakeBus(*[OSError("no ack")] * 3, RH, TEMP)
    device = make(bus)
    with pytest.raises(SensorError, match="3 attempts.*no ack"):
        device.read()
    assert device.retries == 3
    assert bus.opened == bus.closed == 3
    assert device.read() == pytest.approx((TEMP_F, 40.875))
    assert bus.opened == 4
    assert device.retries == 3


def test_device_appearing_late():
    bus = FakeBus(RH, TEMP, open_errors=[FileNotFoundError("gone")] * 3)
    device = make(bus)
    with pytest.raises(SensorError):
        device.read()
    assert device.read() == pytest.approx((TEMP_F, 40.875))


def test_missing_device_does_not_raise_until_read():
    device = Si7021(device="/nonexistent/i2c", sleep=lambda s: None)
    with pytest.raises(SensorError):
        device.read()
    assert device.retries == 3
    device.close()


def test_close_twice():
    bus = FakeBus(RH, TEMP)
    device = make(bus)
    device.read()
    device.close()
    device.close()
    assert bus.closed == 1


def test_offsets():
    bus = FakeBus(RH, TEMP)
    result = make(bus, temp_offset_f=-1.5, humidity_offset=2.0).read()
    assert result == pytest.approx((TEMP_F - 1.5, 42.875))


@pytest.mark.parametrize("raw, offset, expected", [
    (0x0400, 0.0, 0.0),     # computes below 0
    (0x0400, 3.0, 3.0),     # clamped before the offset
    (0xE000, 0.0, 100.0),   # computes above 100
    (0xE000, -3.0, 97.0),
    (0x6000, 90.0, 100.0),  # clamped after the offset
    (0x6000, -90.0, 0.0),
])
def test_humidity_clamping(raw, offset, expected):
    bus = FakeBus(reply(raw), TEMP)
    assert make(bus, humidity_offset=offset).read()[1] == expected


def simulate(seconds, **kwargs):
    now = [1_700_000_000.0]
    device = SimulatedSensor(clock=lambda: now[0], **kwargs)
    values = []
    for _ in range(0, seconds, 10):
        values.append(device.read())
        now[0] += 10
    return values


def test_simulation_is_deterministic():
    assert simulate(600) == simulate(600)
    assert simulate(600) != simulate(600, seed=1)


def test_simulation_cycles():
    temps, humidities = zip(*simulate(5 * 60 * 60))
    assert 70 < min(temps) < 71.6 and 72.4 < max(temps) < 74
    assert 28 < min(humidities) < max(humidities) < 34
    first_cycle = temps[:132]
    assert 0.8 < max(first_cycle) - min(first_cycle) < 1.6
    assert max(abs(a - b) for a, b in zip(temps, temps[1:])) < 0.15


def test_simulation_offsets():
    plain = simulate(10)[0]
    shifted = simulate(10, temp_offset_f=1.0, humidity_offset=-2.0)[0]
    assert shifted == pytest.approx((plain[0] + 1.0, plain[1] - 2.0))


def test_simulated_failure_and_recovery():
    device = SimulatedSensor(clock=lambda: 0.0)
    device.failing = True
    with pytest.raises(SensorError):
        device.read()
    assert device.retries == 3
    device.failing = False
    device.read()
    device.close()


def test_app_loads_without_fcntl():
    """Windows has no fcntl; the simulated sensor must still work there."""
    code = ("import sys; sys.modules['fcntl'] = None\n"
            "import office_monitor.__main__\n"
            "from office_monitor.sensor import SimulatedSensor\n"
            "SimulatedSensor().read()")
    subprocess.run([sys.executable, "-c", code], check=True,
                   cwd=str(Path(__file__).resolve().parent.parent))
