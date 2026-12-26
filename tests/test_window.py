import logging
import sqlite3
import time

from PyQt5.QtCore import QLockFile, Qt
from PyQt5.QtGui import QFontMetricsF
from PyQt5.QtWidgets import QApplication

from office_monitor import __main__ as main_module
from office_monitor import scales
from office_monitor.graph import HUMIDITY, TEMPERATURE, TEXT
from office_monitor.sensor import SimulatedSensor


def texts(window):
    return {item.name: item.text for item in window.header}


def test_dashes_without_banner_before_first_sample(make_window):
    window = make_window()
    assert texts(window)["temperature"] == "--.-"
    assert texts(window)["dew"] == "--.-"
    assert window.banner is None


def test_values_and_range_are_shown(make_window):
    window = make_window()
    window.step(5)
    shown = texts(window)
    assert shown["temperature"].endswith("°F") and shown["humidity"].endswith("%")
    assert shown["temperature_low"].startswith("Low ")
    assert shown["humidity_high"].startswith("High ")
    assert window.banner is None


def test_fault_and_recovery(make_window, clock, caplog):
    caplog.set_level(logging.INFO)
    sensor = SimulatedSensor(clock=clock.time)
    window = make_window(sensor)
    window.step(3)
    last_good = time.localtime(clock.wall)
    sensor.failing = True
    window.step(4)

    shown = texts(window)
    assert shown["temperature"] == shown["humidity"] == shown["dew"] == "--.-"
    assert window.banner is not None
    assert shown["banner"] == "No reading from sensor since %d:%02d AM" % (
        last_good.tm_hour, last_good.tm_min)
    assert "temperature_low" not in shown
    assert window.graph.isVisible() and len(window.window_data.readings) == 7

    sensor.failing = False
    window.step(2)
    assert window.banner is None and "banner" not in texts(window)
    assert texts(window)["temperature"] != "--.-"
    messages = [record.getMessage() for record in caplog.records]
    assert sum(m.startswith("Sensor failed") for m in messages) == 1
    assert sum(m.startswith("Sensor readings resumed") for m in messages) == 1


def test_fault_with_no_good_reading_ever(make_window, clock):
    sensor = SimulatedSensor(clock=clock.time)
    sensor.failing = True
    window = make_window(sensor)
    window.step()
    assert texts(window)["banner"] == "No reading from the sensor"


def test_unexpected_sensor_error_does_not_leave_old_values(make_window):
    window = make_window()
    window.step()
    window.sensor.read = lambda: 1 / 0
    window.step()
    assert texts(window)["temperature"] == "--.-"


def test_retries_are_logged_at_most_hourly(make_window, caplog):
    caplog.set_level(logging.INFO)
    window = make_window()

    class Flaky(SimulatedSensor):
        @property
        def retries(self):
            self._retries += 1
            return self._retries

    window.sensor = Flaky()
    window.step(400)  # a little over an hour
    assert caplog.text.count("Sensor retries so far") == 2


def test_clock_jump_shifts_readings_and_remembered_time(make_window, clock):
    sensor = SimulatedSensor(clock=clock.time)
    window = make_window(sensor)
    window.step(3)
    sensor.failing = True
    before = [r.time for r in window.window_data.readings]
    clock.wall += 3600
    window.step()
    after = [r.time for r in window.window_data.readings]
    assert after[:3] == [t + 3600 for t in before]
    assert after[3] - after[2] == 10
    when = time.localtime(before[-1] + 3600)
    assert texts(window)["banner"].endswith(
        "%d:%02d AM" % (when.tm_hour, when.tm_min))


class BrokenHistory:
    def __init__(self):
        self.broken = False
        self.added = 0

    def add(self, reading):
        self.added += 1
        period = int(reading.time // 600)
        changed, self.period = period != getattr(self, "period", period), period
        if self.broken and changed:
            raise sqlite3.OperationalError("disk I/O error")

    def close(self):
        pass


def test_history_error_is_shown_and_cleared_by_a_later_save(make_window):
    history = BrokenHistory()
    window = make_window(history=history)
    window.step(2)
    history.broken = True
    window.step(60)  # into the next period, where saving fails
    assert window.history_error == "History is not being saved: disk I/O error"
    history.broken = False
    window.step(2)  # nothing has been saved yet
    assert window.history_error
    window.step(60)
    assert window.history_error is None
    assert history.added == 124  # sampling never stopped
    window.grab()


class Recorder:
    def __init__(self, calls, name, fail=False):
        self.calls, self.name, self.fail = calls, name, fail

    def __call__(self):
        self.calls.append(self.name)
        if self.fail:
            raise RuntimeError(self.name)


def test_shutdown_runs_every_step_once_even_if_one_fails(make_window):
    calls = []
    history, sensor, screen = BrokenHistory(), SimulatedSensor(), BrokenHistory()
    history.close = Recorder(calls, "history", fail=True)
    sensor.close = Recorder(calls, "sensor", fail=True)
    screen.stop = Recorder(calls, "screen")
    window = make_window(sensor, history, screen_off=screen)
    closed = []
    window.closed.connect(lambda: closed.append(True))
    window.close()
    window.shutdown()
    assert calls == ["history", "sensor", "screen"]
    assert closed and not window._timer.isActive()
    window.sample()  # a late timer event does nothing
    assert history.added == 0


def test_shutdown_saves_the_partial_period(make_window, tmp_path):
    window = make_window()
    window.step(3)
    window.close()
    with sqlite3.connect(str(tmp_path / "history.db")) as db:
        assert db.execute("SELECT readings FROM records").fetchall() == [(3,)]


def test_showing_starts_the_timer_and_takes_a_first_sample(make_window, qapp):
    window = make_window(autostart=True, interval=10)
    qapp.processEvents()
    assert window._timer.isActive()
    assert len(window.window_data.readings) == 1


def test_only_the_first_three_and_slow_updates_are_logged(make_window, clock, caplog):
    caplog.set_level(logging.INFO)
    window = make_window()
    for seconds in (0.1, 0.1, 0.1, 0.1, 2.0, 2.0):
        window._log_update_time(seconds)
    clock.tick(3600)
    window._log_update_time(2.0)
    assert caplog.text.count("Sample to painted screen") == 5


def test_header_fits_extreme_values(make_window):
    class Extreme:
        retries = 0

        def read(self):
            return -10.0, 100.0

        def close(self):
            pass

    window = make_window(Extreme())
    window.step()
    boxes = {}
    for item in window.header:
        width = QFontMetricsF(item.font).horizontalAdvance(item.text)
        boxes[item.name] = (item.x, item.x + width)
    assert boxes["temperature"][1] < boxes["humidity"][0]
    assert boxes["humidity"][1] < boxes["dew"][0]
    assert boxes["dew"][1] <= window.width() - 40


def test_simulated_data_folder_is_separate():
    real = main_module.data_folder(False)
    simulated = main_module.data_folder(True)
    assert real.name == "office-monitor" and simulated == real / "simulated"
    assert main_module.data_folder(True, real) == simulated
    assert main_module.data_folder(True, real / "x" / "..") != real


def test_speed_needs_simulate(capsys):
    assert main_module.parse_args(["--simulate", "--speed", "60"]).speed == 60
    for bad in (["--speed", "2"], ["--simulate", "--speed", "0"]):
        try:
            main_module.parse_args(bad)
        except SystemExit:
            continue
        raise AssertionError(bad)


def test_second_copy_is_refused_and_an_empty_lock_is_recovered(qapp, tmp_path):
    path = tmp_path / "monitor.lock"
    path.write_bytes(b"")  # what a power cut can leave behind
    lock = main_module.acquire_lock(path)
    assert lock is not None
    assert main_module.acquire_lock(path) is None
    lock.unlock()
    assert QLockFile(str(path)).tryLock(0)


def test_repeating_errors_show_one_box(qapp):
    reporter = main_module.ErrorReporter()

    def fail():
        try:
            raise ValueError("boom")
        except ValueError as error:
            reporter(type(error), error, error.__traceback__)
        qapp.processEvents()

    fail()
    first = reporter.box
    assert first.isVisible()
    first.close()
    fail()
    assert reporter.box is first and not first.isVisible()


def items(window):
    return {item.name: item for item in window.header}


def right_labels(window):
    window.graph.rebuild()
    return [text for _, _, text, colour in window.graph.axis_labels
            if colour == HUMIDITY]


def test_humidity_view_is_the_default(make_window):
    window = make_window()
    window.step(5)
    shown = items(window)
    assert window.graph_button.text() == "Graph dew point"
    assert shown["humidity"].colour == HUMIDITY and shown["dew"].colour == TEXT
    assert shown["humidity"].x < shown["dew"].x
    assert "humidity_low" in shown and "dew_low" not in shown
    assert all(text.endswith("%") for text in right_labels(window))


def test_toggle_swaps_the_columns_and_back(make_window):
    window = make_window()
    window.step(30)
    before = list(window.header)
    window.graph_button.click()
    shown = items(window)
    assert window.graph_button.text() == "Graph humidity"
    assert shown["dew"].colour == HUMIDITY and shown["humidity"].colour == TEXT
    assert shown["temperature"].colour == TEMPERATURE
    assert shown["dew"].x < shown["humidity"].x
    assert shown["dew"].font.pixelSize() > shown["humidity"].font.pixelSize()
    assert shown["dew_label"].text == "Dew point" and shown["dew"].text.endswith("°F")
    assert shown["humidity"].text.endswith("%")
    low, high = window.window_data.dew_point_range()
    assert shown["dew_low"].text == "Low %.1f" % low
    assert shown["dew_high"].text == "High %.1f" % high
    assert "humidity_low" not in shown
    assert all(text.endswith("°") for text in right_labels(window))
    assert window._axes == scales.choose_axes(
        window.window_data.temp_range(), (low, high), dew_point=True)
    assert len(window.graph.segments["second"][0]) == 30

    window.graph_button.click()
    assert window.header == before
    assert window._axes == scales.choose_axes(  # picked afresh
        window.window_data.temp_range(), window.window_data.humidity_range())


def test_toggle_takes_no_sample_and_leaves_the_timing_and_history(make_window, caplog):
    caplog.set_level(logging.INFO)
    history = BrokenHistory()
    window = make_window(history=history)
    window.step(3)
    window.grab()
    QApplication.processEvents()
    logged = window._timed_updates
    window._paint_started = 0.0  # as if a paint had been missed
    window.graph_button.click()
    window.grab()
    QApplication.processEvents()
    assert window._timed_updates == logged
    assert history.added == 3 and len(window.window_data.readings) == 3


def test_toggle_during_a_fault(make_window, clock):
    sensor = SimulatedSensor(clock=clock.time)
    window = make_window(sensor)
    window.step(3)
    sensor.failing = True
    window.step(2)
    banner, message = window.banner, texts(window)["banner"]
    span = window.graph._data[1]
    window.graph_button.click()
    assert window.banner == banner and texts(window)["banner"] == message
    assert texts(window)["dew"] == texts(window)["humidity"] == "--.-"
    assert "dew_low" not in texts(window)
    assert window.graph._data[1] == span
    assert right_labels(window)[0].endswith("°")


def test_toggle_before_any_reading_and_with_no_good_data(make_window, clock):
    sensor = SimulatedSensor(clock=clock.time)
    sensor.failing = True
    window = make_window(sensor)
    window.graph_button.click()
    assert window.banner is None and texts(window)["dew_label"] == "Dew point"
    assert right_labels(window) == ["30°", "35°", "40°", "45°", "50°"]
    window.step()
    window.graph_button.click()
    assert right_labels(window) == ["20%", "30%", "40%", "50%", "60%"]
    window.graph_button.click()
    assert right_labels(window) == ["30°", "35°", "40°", "45°", "50°"]
    assert texts(window)["banner"] == "No reading from the sensor"


def test_choice_survives_a_restart(make_window, tmp_path):
    path = tmp_path / "graph.txt"
    window = make_window(graph_file=path)
    assert not window.dew_point and not path.exists()
    window.graph_button.click()
    window.close()
    again = make_window(graph_file=path)
    assert again.graph_button.text() == "Graph humidity"
    again.step(2)
    assert "dew_low" in texts(again)
    again.graph_button.click()
    again.close()
    assert not make_window(graph_file=path).dew_point


def test_corrupt_choice_file_is_ignored(make_window, tmp_path):
    path = tmp_path / "graph.txt"
    path.write_bytes(b"\xff\x00")
    assert not make_window(graph_file=path).dew_point


def test_unwritable_choice_file_is_logged_and_ignored(make_window, tmp_path, caplog):
    window = make_window(graph_file=tmp_path / "missing" / "graph.txt")
    window.step()
    window.graph_button.click()
    assert window.dew_point and "dew_low" in texts(window)
    assert "The graph choice could not be saved" in caplog.text
    window.step()
    assert window.history_error is None


def test_graph_button_stays_out_of_the_way_of_the_export_dialog(make_window):
    window = make_window()
    window.step()
    assert window.graph_button.focusPolicy() == Qt.NoFocus
    assert window.graph_button.geometry().getRect() == (1420, 294, 250, 54)
    window.export_button.click()
    assert not window.graph_button.isEnabled()
    window.graph_button.click()
    assert not window.dew_point
    window.dialog.reject()
    assert window.graph_button.isEnabled()
