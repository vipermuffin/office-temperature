"""The Si7021 sensor over /dev/i2c-1, and a simulated sensor."""
import time
from typing import Callable, Tuple


class SensorError(Exception):
    """The sensor could not be read."""


class Si7021:
    def __init__(self, temp_offset_f: float = 0.0, humidity_offset: float = 0.0,
                 device: str = "/dev/i2c-1") -> None:
        """Must not raise if the device or sensor is absent; read() reports that."""
        raise NotImplementedError

    @property
    def retries(self) -> int:
        """Total failed attempts so far, including ones a later attempt recovered."""
        raise NotImplementedError

    def read(self) -> Tuple[float, float]:
        """(temp_f, humidity) with offsets applied. Raises SensorError after 3 tries."""
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError


class SimulatedSensor:
    """HVAC-like cycles, driven by the given clock so simulations can run fast."""

    def __init__(self, temp_offset_f: float = 0.0, humidity_offset: float = 0.0,
                 clock: Callable[[], float] = time.time, seed: int = 0) -> None:
        self.failing = False  # set True to make read() raise SensorError
        raise NotImplementedError

    @property
    def retries(self) -> int:
        raise NotImplementedError

    def read(self) -> Tuple[float, float]:
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError
