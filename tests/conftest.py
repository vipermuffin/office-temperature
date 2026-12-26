import os
from datetime import datetime

os.environ["QT_QPA_PLATFORM"] = "offscreen"  # must be set before Qt is loaded

import pytest  # noqa: E402
from PyQt5.QtCore import QEvent  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from office_monitor.history import History  # noqa: E402
from office_monitor.sensor import SimulatedSensor  # noqa: E402
from office_monitor.window import HEIGHT, WIDTH, MainWindow  # noqa: E402


class FakeClock:
    """Wall and monotonic time that only move when a test says so."""

    def __init__(self, start: float) -> None:
        self.wall = start
        self.mono = 1000.0

    def time(self) -> float:
        return self.wall

    def monotonic(self) -> float:
        return self.mono

    def tick(self, seconds: float = 10) -> None:
        self.wall += seconds
        self.mono += seconds


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def clock():
    return FakeClock(datetime(2027, 3, 18, 9, 0, 5).timestamp())


@pytest.fixture
def make_window(qapp, clock, tmp_path):
    """A shown MainWindow that samples only when the test calls step() or sample()."""
    windows = []

    def make(sensor=None, history=None, **options):
        options.setdefault("autostart", False)
        options.setdefault("linux", True)
        window = MainWindow(
            sensor or SimulatedSensor(clock=clock.time),
            history or History(tmp_path / "history.db"), tmp_path,
            clock=clock.time, monotonic=clock.monotonic, **options)

        def step(count=1, seconds=10):
            for _ in range(count):
                clock.tick(seconds)
                window.sample()

        window.step = step
        window.resize(WIDTH, HEIGHT)
        window.show()
        windows.append(window)
        return window

    yield make
    for window in windows:
        window.close()
        window.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
