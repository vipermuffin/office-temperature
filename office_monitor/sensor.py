"""The Si7021 sensor over /dev/i2c-1, and a simulated sensor."""
import math
import os
import random
import time
from typing import Callable, Tuple

_I2C_SLAVE = 0x0703  # ioctl request that selects the device address
_ADDRESS = 0x40
_MEASURE_HUMIDITY = 0xF5  # "no hold" commands
_MEASURE_TEMPERATURE = 0xF3
_CONVERSION_SECONDS = 0.03
_ATTEMPTS = 3
_RETRY_PAUSE_SECONDS = 0.05


class SensorError(Exception):
    """The sensor could not be read."""


def _crc8(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x31 if crc & 0x80 else crc << 1) & 0xFF
    return crc


def _apply_offsets(temp_f: float, humidity: float, temp_offset_f: float,
                   humidity_offset: float) -> Tuple[float, float]:
    humidity = min(100.0, max(0.0, humidity)) + humidity_offset
    return temp_f + temp_offset_f, min(100.0, max(0.0, humidity))


class _I2CDevice:
    """The raw bus connection to the sensor."""

    def __init__(self, path: str) -> None:
        import fcntl  # not on Windows, where only the simulated sensor is used
        self._fd = os.open(path, os.O_RDWR)
        try:
            fcntl.ioctl(self._fd, _I2C_SLAVE, _ADDRESS)
        except OSError:
            os.close(self._fd)
            raise

    def write(self, data: bytes) -> None:
        os.write(self._fd, data)

    def read(self, count: int) -> bytes:
        return os.read(self._fd, count)

    def close(self) -> None:
        os.close(self._fd)


class Si7021:
    def __init__(self, temp_offset_f: float = 0.0, humidity_offset: float = 0.0,
                 device: str = "/dev/i2c-1", *,
                 transport: Callable = _I2CDevice,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        """Must not raise if the device or sensor is absent; read() reports that."""
        self._temp_offset_f = temp_offset_f
        self._humidity_offset = humidity_offset
        self._path = device
        self._transport = transport
        self._sleep = sleep
        self._device = None  # opened by read(), so it can appear late
        self._retries = 0

    @property
    def retries(self) -> int:
        """Total failed attempts so far, including ones a later attempt recovered."""
        return self._retries

    def read(self) -> Tuple[float, float]:
        """(temp_f, humidity) with offsets applied. Raises SensorError after 3 tries."""
        for attempt in range(_ATTEMPTS):
            if attempt:
                self._sleep(_RETRY_PAUSE_SECONDS)
            try:
                temp_f, humidity = self._measure()
            except (OSError, SensorError) as error:
                failure = error
                self._retries += 1
                self.close()
            else:
                return _apply_offsets(temp_f, humidity, self._temp_offset_f,
                                      self._humidity_offset)
        raise SensorError("No reading from the Si7021 on %s after %d attempts: %s"
                          % (self._path, _ATTEMPTS, failure)) from failure

    def close(self) -> None:
        device, self._device = self._device, None
        if device is not None:
            try:
                device.close()
            except OSError:
                pass  # nothing useful can be done, and the next read reopens

    def _measure(self) -> Tuple[float, float]:
        if self._device is None:
            self._device = self._transport(self._path)

        humidity = 125 * self._raw(_MEASURE_HUMIDITY) / 65536 - 6
        if not -6 < humidity < 119:
            raise SensorError("impossible humidity %.1f%%" % humidity)

        temp_c = 175.72 * self._raw(_MEASURE_TEMPERATURE) / 65536 - 46.85
        if not -40 <= temp_c <= 125:
            raise SensorError("impossible temperature %.1f C" % temp_c)
        return temp_c * 9 / 5 + 32, humidity

    def _raw(self, command: int) -> int:
        self._device.write(bytes([command]))
        self._sleep(_CONVERSION_SECONDS)
        reply = self._device.read(3)
        if len(reply) != 3:
            raise SensorError("short reply (%d of 3 bytes)" % len(reply))
        if _crc8(reply[:2]) != reply[2]:
            raise SensorError("checksum mismatch")
        raw = (reply[0] << 8 | reply[1]) & 0xFFFC  # low 2 bits are status
        if raw == 0:  # an all-zero reply passes the checksum
            raise SensorError("all-zero reply")
        return raw


class SimulatedSensor:
    """HVAC-like cycles, driven by the given clock so simulations can run fast."""

    _CYCLE_SECONDS = 22 * 60
    _DRIFT_SECONDS = 5 * 60 * 60

    def __init__(self, temp_offset_f: float = 0.0, humidity_offset: float = 0.0,
                 clock: Callable[[], float] = time.time, seed: int = 0) -> None:
        self.failing = False  # set True to make read() raise SensorError
        self._temp_offset_f = temp_offset_f
        self._humidity_offset = humidity_offset
        self._clock = clock
        self._seed = seed
        self._retries = 0

    @property
    def retries(self) -> int:
        return self._retries

    def read(self) -> Tuple[float, float]:
        if self.failing:
            self._retries += _ATTEMPTS
            raise SensorError("Simulated sensor failure")
        now = self._clock()
        phase = 2 * math.pi * now / self._CYCLE_SECONDS
        # The harmonic makes cooling and warming take different times.
        cycle = 0.5 * math.sin(phase) + 0.08 * math.sin(2 * phase)
        drift = math.sin(2 * math.pi * now / self._DRIFT_SECONDS)
        # Seeded by time, so a value does not depend on how often it was read.
        noise = random.Random("%d:%d" % (self._seed, int(now)))
        temp_f = 72 + cycle + 0.5 * drift + noise.uniform(-0.03, 0.03)
        humidity = 31 - 2 * cycle - 0.8 * drift + noise.uniform(-0.15, 0.15)
        return _apply_offsets(temp_f, humidity, self._temp_offset_f,
                              self._humidity_offset)

    def close(self) -> None:
        pass
