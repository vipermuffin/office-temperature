"""Renders the real window and export dialog offscreen into docs/screenshots/.

Run with: .venv/bin/python tools/screenshots.py
"""
import math
import os
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt5.QtCore import QDate  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from office_monitor.history import History  # noqa: E402
from office_monitor.readings import Reading  # noqa: E402
from office_monitor.sensor import SimulatedSensor  # noqa: E402
from office_monitor.window import HEIGHT, WIDTH, MainWindow  # noqa: E402

OUTPUT = ROOT / "docs" / "screenshots"
NOW = datetime(2027, 3, 18, 16, 12).timestamp()


class Clock:
    now = NOW

    def __call__(self):
        return self.now


class ExtremeSensor:
    """The widest values the header has to fit."""

    retries = 0

    def __init__(self, clock):
        self.clock = clock

    def read(self):
        wave = math.sin((self.clock() - NOW) / 200)
        return -10.0 + 0.4 * wave, min(100.0, 100.0 + 3 * wave)

    def close(self):
        pass


def make_window(folder, history, sensor_class=SimulatedSensor):
    clock = Clock()
    sensor = sensor_class(clock=clock)
    window = MainWindow(sensor, history, folder, clock=clock, monotonic=clock,
                        autostart=False, linux=True)
    window.show()
    window.resize(WIDTH, HEIGHT)
    return window, clock, sensor


def feed(window, clock, seconds, end):
    """Take the samples the timer would have taken in the seconds up to end."""
    for step in range(int(seconds // 10), -1, -1):
        clock.now = end - 10 * step
        window.sample()


def save(window, name):
    QApplication.processEvents()
    image = window.grab()
    assert (image.width(), image.height()) == (WIDTH, HEIGHT), image.size()
    image.save(str(OUTPUT / (name + ".png")))
    print("wrote", name)


def main():
    started = time.perf_counter()
    app = QApplication([])
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)

        def history(name):
            return History(folder / (name + ".db"))

        window, clock, _ = make_window(folder, history("day"))
        feed(window, clock, 8 * 3600, NOW)
        save(window, "full-day")
        window.graph_button.click()
        save(window, "dew-point")
        window.close()

        window, clock, _ = make_window(folder, history("launch"))
        feed(window, clock, 25 * 60, NOW)
        save(window, "just-launched")
        window.close()

        window, clock, sensor = make_window(folder, history("fault"))
        lost = NOW - 25 * 60
        feed(window, clock, 8 * 3600 - 25 * 60, lost)
        sensor.failing = True
        feed(window, clock, 25 * 60 - 10, NOW)
        save(window, "sensor-fault")
        window.graph_button.click()
        save(window, "dew-point-fault")
        window.close()

        window, clock, _ = make_window(folder, history("extreme"), ExtremeSensor)
        feed(window, clock, 25 * 60, NOW)
        save(window, "extreme")
        window.close()

        # Records from January to this morning, one per 10-minute period.
        records = history("export")
        records.add(Reading(datetime(2027, 1, 4, 12).timestamp(), 70.0, 30.0))
        moment = datetime.combine(date(2027, 3, 1), datetime.min.time())
        while moment < datetime.fromtimestamp(NOW - 8 * 3600 - 600):
            records.add(Reading(moment.timestamp(), 72.0, 31.0))
            moment += timedelta(minutes=10)
        window, clock, _ = make_window(folder, records)
        feed(window, clock, 8 * 3600, NOW)
        window.export_button.click()
        window.dialog.from_edit.setDate(QDate(2027, 3, 1))
        save(window, "export")
        window.dialog.export_button.click()
        save(window, "export-done")
        window.close()
    print("done in %.0f s" % (time.perf_counter() - started))
    app.quit()


if __name__ == "__main__":
    main()
