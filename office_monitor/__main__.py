"""Start-up: python -m office_monitor [--simulate [--speed N]] [--data-dir DIR]"""
import argparse
import logging
import logging.handlers
import signal
import socket
import sqlite3
import sys
import time
from pathlib import Path

from PyQt5.QtCore import QLockFile, QSocketNotifier, Qt, QTimer
from PyQt5.QtWidgets import QApplication, QMessageBox

from . import config
from .display import ScreenShutoff
from .history import History
from .readings import SAMPLE_SECONDS
from .sensor import Si7021, SimulatedSensor
from .window import MainWindow

_log = logging.getLogger("office_monitor")

APP_DIR = Path(__file__).resolve().parent.parent
_TITLE = "Office Monitor"


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m office_monitor")
    parser.add_argument("--simulate", action="store_true",
                        help="use a simulated sensor")
    parser.add_argument("--speed", type=float, metavar="N",
                        help="with --simulate: run the simulated clock N times faster")
    parser.add_argument("--data-dir", type=Path, metavar="DIR",
                        help="where the history and log are kept")
    args = parser.parse_args(argv)
    if args.speed is not None:
        if not args.simulate:
            parser.error("--speed needs --simulate")
        if not 0 < args.speed <= 10000:
            parser.error("--speed must be above 0 and at most 10000")
    return args


def data_folder(simulate: bool, chosen: Path = None) -> Path:
    """Simulated data never goes in the folder that holds the real records."""
    real = Path.home() / "office-monitor"
    folder = Path(chosen).expanduser() if chosen else real
    if simulate and folder.resolve() == real.resolve():
        folder = folder / "simulated"
    return folder


class SteppedClock:
    """Simulated time: moves on by one sample period each time it is advanced, so
    the readings stay 10 s apart however fast or slow the computer is."""

    def __init__(self, start: float) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self) -> None:
        self.now += SAMPLE_SECONDS


def acquire_lock(path: Path):
    """A held QLockFile, or None if another copy of the app is running."""
    lock = QLockFile(str(path))
    lock.setStaleLockTime(0)  # only a dead process makes a lock stale
    if lock.tryLock(100):
        return lock
    # A power cut can leave an empty lock file, which Qt would honour for ever.
    if (lock.error() == QLockFile.LockFailedError and not lock.getLockInfo()[0]
            and lock.removeStaleLockFile() and lock.tryLock(100)):
        return lock
    return None


def set_up_logging(folder: Path) -> None:
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    handlers = [logging.StreamHandler()]
    problem = None
    try:
        handlers.append(logging.handlers.RotatingFileHandler(
            str(folder / "monitor.log"), maxBytes=500000, backupCount=1,
            encoding="utf-8"))
    except OSError as error:
        problem = error
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in handlers:
        handler.setFormatter(formatter)
        root.addHandler(handler)
    if problem:
        _log.error("Cannot write the log file: %s", problem)


def message_box(icon, text: str, parent=None) -> QMessageBox:
    box = QMessageBox(icon, _TITLE, text, QMessageBox.Ok, parent)
    box.setTextFormat(Qt.PlainText)
    return box


class ErrorReporter:
    """A sys.excepthook that logs, and shows a box for each new kind of error but
    never more than one at a time."""

    def __init__(self) -> None:
        self._seen = set()
        self.box = None

    def __call__(self, kind, value, trace) -> None:
        if issubclass(kind, KeyboardInterrupt):
            return
        _log.critical("Unexpected error", exc_info=(kind, value, trace))
        while trace is not None and trace.tb_next is not None:
            trace = trace.tb_next
        where = (kind, trace and (trace.tb_frame.f_code.co_filename, trace.tb_lineno))
        if where in self._seen or (self.box is not None and self.box.isVisible()):
            return
        self._seen.add(where)
        text = ("Something went wrong: %s: %s\n\nThe details are in monitor.log."
                % (kind.__name__, value))
        if QApplication.instance() is not None:
            # Later, because this can be called from inside a paint.
            QTimer.singleShot(0, lambda: self._show(text))

    def _show(self, text: str) -> None:
        self.box = message_box(QMessageBox.Warning, text)
        self.box.show()


def watch_signals(callback):
    """Call callback from the Qt loop on SIGTERM or SIGINT, without polling."""
    reader, writer = socket.socketpair()
    reader.setblocking(False)
    writer.setblocking(False)
    signal.set_wakeup_fd(writer.fileno())
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, lambda *_: None)
    notifier = QSocketNotifier(reader.fileno(), QSocketNotifier.Read)

    def woken() -> None:
        reader.recv(64)
        callback()

    notifier.activated.connect(woken)
    return notifier, reader, writer  # the caller must keep these alive


def main(argv=None) -> int:
    args = parse_args(argv)
    app = QApplication(sys.argv[:1])
    app.setApplicationName(_TITLE)
    folder = data_folder(args.simulate, args.data_dir)
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        message_box(QMessageBox.Critical,
                    "Cannot create the data folder %s:\n%s" % (folder, error)).exec_()
        return 1
    set_up_logging(folder)
    sys.excepthook = ErrorReporter()

    lock = acquire_lock(folder / "monitor.lock")
    if lock is None:
        _log.warning("Not starting: the monitor is already running")
        message_box(QMessageBox.Information,
                    "The office monitor is already running.\n\n"
                    "Look for it in the taskbar.").exec_()
        return 1

    settings, problems = config.load(APP_DIR / "settings.ini")
    try:
        history = History(folder / "history.db")
    except (sqlite3.Error, OSError) as error:
        _log.error("Cannot open the history: %s", error)
        message_box(QMessageBox.Critical,
                    "The history database could not be opened, so the monitor cannot "
                    "start.\n\n%s\n%s" % (folder / "history.db", error)).exec_()
        lock.unlock()
        return 1

    options = {}
    export_dir = APP_DIR / "exports"
    if args.simulate:
        speed = args.speed or 1.0
        export_dir = export_dir / "simulated"  # never overwrite a real export
        clock = time.time
        if args.speed:
            clock = SteppedClock(time.time())
            options = dict(clock=clock, monotonic=clock, advance=clock.advance,
                           interval=SAMPLE_SECONDS / speed)
        sensor = SimulatedSensor(settings.temperature_offset_f,
                                 settings.humidity_offset, clock=clock)
    else:
        sensor = Si7021(settings.temperature_offset_f, settings.humidity_offset)

    screen_off = ScreenShutoff(settings.screen_off_minutes)
    window = MainWindow(sensor, history, APP_DIR, export_dir=export_dir,
                        screen_off=screen_off, graph_file=folder / "graph.txt",
                        **options)
    try:
        if not screen_off.start():
            problems.append("The screen cannot be turned off automatically, because "
                            "swayidle and wlopm could not be started. It stays on.")
        for problem in problems:
            _log.warning("%s", problem)
        window.closed.connect(app.quit)
        signals = watch_signals(window.close)
        app.aboutToQuit.connect(window.shutdown)
        _log.info("Started%s", " with a simulated sensor" if args.simulate else "")
        window.showMaximized()
        if problems:
            box = message_box(QMessageBox.Warning, "\n\n".join(problems), window)
            box.setModal(False)
            QTimer.singleShot(0, box.show)
        app.exec_()
        signal.set_wakeup_fd(-1)
        del signals
    finally:
        window.shutdown()
        _log.info("Stopped")
        lock.unlock()
    return 0


if __name__ == "__main__":
    sys.exit(main())
