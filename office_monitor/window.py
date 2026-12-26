"""The main window: samples the sensor, shows current values, the graph and faults."""
import logging
import sqlite3
import sys
import time
from pathlib import Path
from typing import NamedTuple

from PyQt5.QtCore import QPointF, QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PyQt5.QtWidgets import QPushButton, QWidget

from . import config, scales
from .export import ExportDialog
from .graph import (BACKGROUND, GREY, HUMIDITY, TEMPERATURE, TEXT, GraphWidget,
                    fitted_font, font)
from .history import PERIOD_SECONDS
from .readings import SAMPLE_SECONDS, ClockWatch, Reading, Window
from .sensor import SensorError

_log = logging.getLogger(__name__)

WIDTH, HEIGHT = 1920, 1006  # the client area that the layout is designed for
_GRAPH_TOP = 360
_BANNER = QColor("#4a1f1f")
_HISTORY_ERROR = QColor("#ff8a80")
_DASHES = "--.-"


class Text(NamedTuple):
    """One piece of header text, placed by its left edge and baseline."""

    name: str
    text: str
    x: float
    baseline: float
    font: QFont
    colour: QColor


class MainWindow(QWidget):
    closed = pyqtSignal()

    def __init__(self, sensor, history, app_dir: Path, *, export_dir: Path = None,
                 screen_off=None, clock=time.time, monotonic=time.monotonic,
                 interval: float = SAMPLE_SECONDS, advance=None,
                 autostart: bool = True, linux: bool = None,
                 graph_file: Path = None) -> None:
        """interval is the real time between samples; advance, if given, is called
        before each timed sample to move a simulated clock on. With autostart False
        the caller takes the samples itself. graph_file remembers whether dew point
        or humidity is graphed; None means it is not remembered."""
        super().__init__()
        self.setWindowTitle("Office Monitor")
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.sensor = sensor
        self.history = history
        self._app_dir = Path(app_dir)
        self._export_dir = Path(export_dir or self._app_dir / "exports")
        self._screen_off = screen_off
        self._clock = clock
        self._monotonic = monotonic
        self._advance = advance
        self._autostart = autostart
        self._linux = sys.platform.startswith("linux") if linux is None else linux
        self._graph_file = graph_file
        self.dew_point = (graph_file is not None
                          and config.load_graph_choice(graph_file))

        self.window_data = Window()
        self._clock_watch = ClockWatch(clock, monotonic)
        self._axes = None
        self._latest = None  # the newest Reading
        self._last_good_time = None
        self.history_error = None  # the line shown while history is not being saved
        self._period = None  # the history period of the newest reading
        self._period_has_good = False
        self._retries_logged = 0
        self._retries_logged_at = None
        self._paint_started = None
        self._timed_updates = 0
        self._slow_logged_at = None
        self._shut_down = False
        self.dialog = None

        self.header = []  # Text items
        self.banner = None  # (QRectF, scale) while the banner shows
        self._scale = 1.0
        self.graph = GraphWidget(self)
        self.graph.on_painted = self._painted
        self.graph_button = QPushButton(self._graph_button_text(), self)
        # So that it never takes Space or Enter away from anything else.
        self.graph_button.setFocusPolicy(Qt.NoFocus)
        self.graph_button.clicked.connect(self.toggle_graph)
        self.export_button = QPushButton("Export…", self)
        self.export_button.clicked.connect(self.open_export)

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(max(1, int(round(interval * 1000))))
        self._timer.timeout.connect(self._tick)
        self._started = False
        self.resize(WIDTH, HEIGHT)
        self._lay_out()

    # Sampling

    def showEvent(self, event) -> None:
        if self._autostart and not self._started and not self._shut_down:
            self._started = True
            self._timer.start()
            QTimer.singleShot(0, self.sample)

    def _tick(self) -> None:
        if self._advance:
            self._advance()
        self.sample()

    def sample(self) -> None:
        """Read the sensor once, store the reading and refresh the screen."""
        if self._shut_down:
            return
        started = time.perf_counter()
        jump = self._clock_watch.jump()
        if jump:
            _log.info("The clock changed by %.0f seconds", jump)
            self.window_data.shift(jump)
            if self._last_good_time is not None:
                self._last_good_time += jump
        now = self._clock()
        failure = None
        try:
            temp_f, humidity = self.sensor.read()
            reading = Reading(now, temp_f, humidity)
        except Exception as error:  # anything else would leave old values on screen
            failure = error
            reading = Reading(now)
        was_failing = self._latest is not None and not self._latest.ok
        self._latest = reading
        if reading.ok:
            self._last_good_time = now
        self.window_data.add(reading)
        self._save(reading)
        self._log_sensor(was_failing, failure)
        # A minimized window is not painted, so there is nothing to time.
        self._paint_started = None if self.isMinimized() else started
        self._refresh(now)

    def _save(self, reading: Reading) -> None:
        period = int(reading.time // PERIOD_SECONDS)
        saving = period != self._period and self._period_has_good
        if period != self._period:
            self._period, self._period_has_good = period, False
        self._period_has_good = self._period_has_good or reading.ok
        try:
            self.history.add(reading)
        except (sqlite3.Error, OSError) as error:
            _log.error("History is not being saved: %s", error)
            self._set_history_error("History is not being saved: %s" % error)
        else:
            if saving and self.history_error:
                _log.info("History is being saved again")
                self._set_history_error(None)

    def _set_history_error(self, message) -> None:
        self.history_error = message
        self.update()

    def _log_sensor(self, was_failing: bool, failure) -> None:
        retries = self.sensor.retries
        now = self._monotonic()
        if failure is not None:
            if not was_failing:
                unexpected = not isinstance(failure, SensorError)
                _log.warning("Sensor failed: %s", failure,
                             exc_info=failure if unexpected else None)
        elif was_failing:
            _log.info("Sensor readings resumed (%d retries so far)", retries)
            self._retries_logged, self._retries_logged_at = retries, now
        if retries > self._retries_logged and (
                self._retries_logged_at is None
                or now - self._retries_logged_at >= 3600):
            _log.info("Sensor retries so far: %d", retries)
            self._retries_logged, self._retries_logged_at = retries, now

    def _painted(self) -> None:
        started, self._paint_started = self._paint_started, None
        if started is not None:
            # After the paint returns, so that sending it to the screen is included.
            QTimer.singleShot(0, lambda: self._log_update_time(
                time.perf_counter() - started))

    def _log_update_time(self, seconds: float) -> None:
        self._timed_updates += 1
        if self._timed_updates > 3:
            now = self._monotonic()
            if seconds <= 1 or (self._slow_logged_at is not None
                                and now - self._slow_logged_at < 3600):
                return
            self._slow_logged_at = now
        _log.info("Sample to painted screen took %.3f s", seconds)

    # Screen

    def toggle_graph(self) -> None:
        """Switch the graph's second line between humidity and dew point."""
        self.dew_point = not self.dew_point
        self.graph_button.setText(self._graph_button_text())
        self._axes = None  # they were for the other measurement
        self._paint_started = None  # the next paint is not a sample reaching the screen
        # As of the newest reading, in case the clock has changed since.
        self._refresh(self._latest.time if self._latest else self._clock())
        if self._graph_file is not None:
            try:
                config.save_graph_choice(self._graph_file, self.dew_point)
            except OSError as error:
                _log.error("The graph choice could not be saved: %s", error)

    def _graph_button_text(self) -> str:
        return "Graph humidity" if self.dew_point else "Graph dew point"

    def _second_range(self):
        data = self.window_data
        return data.dew_point_range() if self.dew_point else data.humidity_range()

    def _refresh(self, now: float) -> None:
        temp = self.window_data.temp_range()
        axes = scales.choose_axes(temp, self._second_range(), self._axes,
                                  self.dew_point)
        if temp is not None:
            self._axes = axes
        self.graph.set_data(self.window_data.readings,
                            self.window_data.time_range(now), axes, self.dew_point)
        self._update_header()

    def _logical_size(self):
        """(scale, width, height) with width and height in design pixels."""
        s = max(0.01, min(self.width() / WIDTH, self.height() / HEIGHT))
        return s, self.width() / s, self.height() / s

    def resizeEvent(self, event) -> None:
        self._lay_out()

    def _lay_out(self) -> None:
        s, width, height = self._logical_size()
        self._scale = s
        top, bottom = _GRAPH_TOP * s, (height - 42) * s
        self.graph.setGeometry(0, int(round(top)), self.width(), int(round(bottom - top)))
        self.graph.set_layout(QRectF(170 * s, (406 - _GRAPH_TOP) * s,
                                     (width - 340) * s, (height - 526) * s), s)
        style = (
            "QPushButton { background: #303030; color: #efefef; border: %dpx solid #5a5a5a;"
            " border-radius: %dpx; font-family: '%s'; font-size: %dpx; }"
            "QPushButton:pressed { background: #454545; }"
            % (max(1, round(2 * s)), round(8 * s), font(10).family(),
               max(1, round(26 * s))))
        for button, left, wide in ((self.graph_button, width - 500, 250),
                                   (self.export_button, width - 230, 170)):
            button.setGeometry(QRect(int(round(left * s)), int(round(294 * s)),
                                     int(round(wide * s)), int(round(54 * s))))
            button.setStyleSheet(style)
        self._update_header()

    def _update_header(self) -> None:
        """Work out the header text; repaint only if it differs from what is shown."""
        s, width, _ = self._logical_size()
        items = []

        def add(name, text, x, baseline, pixels, colour, room, weight=QFont.Normal):
            items.append(Text(name, text, x * s, baseline * s,
                              fitted_font(text, pixels * s, room * s, weight), colour))

        columns = [x * width / WIDTH for x in (60, 740, 1420)]
        rooms = [columns[1] - columns[0] - 20, columns[2] - columns[1] - 20,
                 width - 40 - columns[2]]
        reading = self._latest
        good = reading is not None and reading.ok
        temperature = ("temperature", "Temperature", "%.1f°F",
                       reading.temp_f if good else None)
        humidity = ("humidity", "Humidity", "%.1f%%",
                    reading.humidity if good else None)
        dew = ("dew", "Dew point", "%.1f°F", reading.dew_point_f if good else None)
        # The graphed one of the two is the large blue value in the middle.
        second, third = (dew, humidity) if self.dew_point else (humidity, dew)
        values = (temperature + (212, TEMPERATURE), second + (212, HUMIDITY),
                  third + (110, TEXT))
        for x, room, (name, label, form, value, pixels, colour) in zip(columns, rooms,
                                                                       values):
            add(name + "_label", label, x, 66, 46, GREY, room)
            text = _DASHES if value is None else form % (round(value, 1) + 0.0)
            add(name, text, x, 266, pixels, GREY if value is None else colour, room,
                QFont.Medium)

        banner = None
        if reading is not None and not reading.ok:
            banner = (QRectF(60 * s, 292 * s, 1240 * s, 62 * s), s)
            if self._last_good_time is None:
                message = "No reading from the sensor"
            else:
                when = time.localtime(self._last_good_time)
                message = "No reading from sensor since %d:%02d %s" % (
                    when.tm_hour % 12 or 12, when.tm_min,
                    "AM" if when.tm_hour < 12 else "PM")
            add("banner", message, 84, 338, 46, QColor("white"), 1192, QFont.Medium)
        else:
            ranges = (self.window_data.temp_range(), self._second_range())
            for x, name, limits in zip(columns, ("temperature", second[0]), ranges):
                if limits is not None:
                    for offset, word, value in ((0, "Low", limits[0]),
                                                (260, "High", limits[1])):
                        add("%s_%s" % (name, word.lower()),
                            "%s %.1f" % (word, round(value, 1) + 0.0),
                            x + offset, 338, 46, TEXT, 250)

        if items != self.header or banner != self.banner:
            self.header, self.banner = items, banner
            self.update(0, 0, self.width(), int(_GRAPH_TOP * s) + 1)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), BACKGROUND)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.TextAntialiasing)
        if self.banner:
            rect, s = self.banner
            painter.setPen(Qt.NoPen)
            painter.setBrush(_BANNER)
            painter.drawRoundedRect(rect, 8 * s, 8 * s)
        for item in self.header:
            painter.setFont(item.font)
            painter.setPen(item.colour)
            painter.drawText(QPointF(item.x, item.baseline), item.text)
        if self.history_error:
            s = self._scale
            small = font(28 * s)
            painter.setFont(small)
            painter.setPen(_HISTORY_ERROR)
            text = QFontMetricsF(small).elidedText(
                " ".join(self.history_error.split()), Qt.ElideRight,
                self.width() - 120 * s)
            painter.drawText(QPointF(60 * s, self.height() - 12 * s), text)

    # Export

    def open_export(self) -> None:
        if self.dialog is not None:
            return
        self.graph_button.setEnabled(False)
        self.export_button.setEnabled(False)
        self.dialog = ExportDialog(self, self.history, self._export_dir, self._app_dir,
                                   self._scale, self._linux)
        self.dialog.finished.connect(self._export_closed)
        self.dialog.show()
        self.dialog.focus_default()

    def _export_closed(self) -> None:
        self.dialog.deleteLater()
        self.dialog = None
        self.graph_button.setEnabled(True)
        self.export_button.setEnabled(True)

    # Shutting down

    def closeEvent(self, event) -> None:
        self.shutdown()
        event.accept()
        self.closed.emit()

    def shutdown(self) -> None:
        """Stop sampling and release everything. Runs once; a failing step is logged
        and the others still run."""
        if self._shut_down:
            return
        self._shut_down = True
        steps = [("stop the timer", self._timer.stop),
                 ("save the history", self.history.close),
                 ("close the sensor", self.sensor.close)]
        if self._screen_off is not None:
            steps.append(("stop the screen shutoff", self._screen_off.stop))
        for what, step in steps:
            try:
                step()
            except Exception:
                _log.exception("Could not %s", what)
