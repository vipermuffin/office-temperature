"""The export dialog: a dark panel over the dimmed main window.

It is a child of the main window rather than a window of its own, so it is placed
exactly (Wayland does not let a program position windows) and sampling carries on.
"""
import errno
import logging
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from PyQt5.QtCore import QDate, QEvent, QLocale, QPointF, Qt
from PyQt5.QtGui import QColor, QFontMetricsF, QPainter, QPolygonF, QTextCharFormat
from PyQt5.QtWidgets import (QDateEdit, QDialog, QFrame, QLabel, QPushButton, QWidget)

from .graph import TEXT, font, font_family

_log = logging.getLogger(__name__)

_LOCALE = QLocale(QLocale.English, QLocale.UnitedStates)
_STYLE = """
QWidget { color: #efefef; font-family: '@family'; }
QFrame#panel { background: #2b2b2b; border: @2px solid #5a5a5a; border-radius: @10px; }
QLabel { background: transparent; border: none; font-size: @26px; }
QLabel#title { font-size: @34px; font-weight: bold; }
QLabel#grey { color: #9c9c9c; font-size: @22px; }
QLabel#problem { color: #ff8a80; font-size: @22px; }
QLabel#path { background: #1c1c1c; border-radius: @6px; padding: 0 @20px; }
QPushButton { background: #3a3a3a; border: none; border-radius: @6px; font-size: @26px; }
QPushButton:focus { border: @2px solid #9c9c9c; }
QPushButton#primary { background: #267de0; font-weight: bold; }
QPushButton#primary:focus { border: none; }
QPushButton#primary:disabled { background: #3a3a3a; color: #777777; }
QDateEdit { background: #1c1c1c; border: @2px solid #6a6a6a; border-radius: @8px;
            padding-left: @18px; font-size: @26px; selection-background-color: #267de0; }
QDateEdit:focus { border-color: #338ced; }
QDateEdit::drop-down { border: none; width: @60px; }
QDateEdit::down-arrow { image: none; }
QCalendarWidget QWidget { background: #2b2b2b; alternate-background-color: #1c1c1c;
                          font-size: @22px; }
QCalendarWidget QToolButton { border: none; padding: @6px @10px; }
QCalendarWidget QAbstractItemView { selection-background-color: #267de0;
                                    selection-color: white; }
QCalendarWidget QAbstractItemView:disabled { color: #666666; }
"""


def _style(scale: float) -> str:
    """_STYLE with every @<number> multiplied by scale."""
    parts = _STYLE.replace("@family", font_family()).split("@")
    result = parts[0]
    for part in parts[1:]:
        digits = len(part) - len(part.lstrip("0123456789"))
        result += str(max(1, round(int(part[:digits]) * scale))) + part[digits:]
    return result


class _DateEdit(QDateEdit):
    def __init__(self, parent: QWidget, scale: float) -> None:
        super().__init__(parent)
        self._scale = scale
        self.setLocale(_LOCALE)
        self.setDisplayFormat("MMM d, yyyy")
        self.setCalendarPopup(True)
        calendar = self.calendarWidget()
        calendar.setLocale(_LOCALE)
        calendar.setVerticalHeaderFormat(calendar.NoVerticalHeader)
        plain = QTextCharFormat()
        plain.setForeground(TEXT)
        for day in range(1, 8):  # no red weekends
            calendar.setWeekdayTextFormat(day, plain)
        calendar.setMinimumSize(round(440 * scale), round(330 * scale))

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        s = self._scale
        x, y = self.width() - 28 * s, self.height() / 2
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(TEXT)
        painter.drawPolygon(QPolygonF([QPointF(x - 8 * s, y - 3 * s),
                                       QPointF(x + 8 * s, y - 3 * s),
                                       QPointF(x, y + 5 * s)]))


def _qdate(day: date) -> QDate:
    return QDate(day.year, day.month, day.day)


def _words(day: date) -> str:
    return _LOCALE.toString(_qdate(day), "MMM d, yyyy")


def _records(count: int) -> str:
    return "{:,} record{}".format(count, "" if count == 1 else "s")


def _explain(error: Exception, linux: bool) -> str:
    """Why an export failed, in plain words."""
    code = getattr(error, "errno", None)
    drive = "SD card" if linux else "disk"
    if code in (errno.ENOSPC, errno.EDQUOT) or (
            isinstance(error, sqlite3.Error) and "full" in str(error)):
        return ("The %s is full. Delete old files in the exports folder, "
                "then try again." % drive)
    if code in (errno.EACCES, errno.EPERM):
        return ("No permission to write to the exports folder."
                + (" Run setup.sh on the Pi again, then try again." if linux else ""))
    if code == errno.EROFS:
        return "The %s is read-only, so nothing can be saved. Restart and try again." % drive
    if isinstance(error, sqlite3.Error):
        return "The history could not be read: %s" % error
    return "The file could not be saved: %s" % (error.strerror or error)


class ExportDialog(QDialog):
    def __init__(self, parent: QWidget, history, export_dir: Path, app_dir: Path,
                 scale: float, linux: bool) -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.Widget)
        self._history = history
        self._export_dir = Path(export_dir)
        self._app_dir = Path(app_dir)
        self._scale = scale
        self._linux = linux
        self.setStyleSheet(_style(scale))
        self.panel = None
        self.export_button = self.from_edit = self.to_edit = None
        parent.installEventFilter(self)
        self.resize(parent.size())

        try:
            available = history.date_range()
        except (sqlite3.Error, OSError) as error:
            _log.error("Export: %s", error)
            self._show_message("Export history", _explain(error, linux))
            return
        if available is None:
            self._show_message(
                "Export history",
                "There are no records yet. A record is saved every 10 minutes, "
                "so try again later.")
        else:
            self._show_choice(*available)

    # Pages

    def _new_page(self, title: str) -> None:
        if self.panel is not None:
            self.panel.hide()
            self.panel.deleteLater()
        self.panel = QFrame(self)
        self.panel.setObjectName("panel")
        self._centre()
        self._label(title, "title", 40, 24, 720, 48)

    def _place(self, widget: QWidget, x, y, width, height) -> None:
        s = self._scale
        widget.setGeometry(round(x * s), round(y * s), round(width * s), round(height * s))

    def _label(self, text, name, x, y, width, height) -> QLabel:
        label = QLabel(text, self.panel)
        label.setObjectName(name)
        label.setTextFormat(Qt.PlainText)
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._place(label, x, y, width, height)
        return label

    def _button(self, text, x, width, action, primary=False) -> QPushButton:
        button = QPushButton(text, self.panel)
        if primary:
            button.setObjectName("primary")
        button.setAutoDefault(True)
        button.setDefault(primary)
        button.clicked.connect(action)
        self._place(button, x, 390, width, 52)
        return button

    def _show_message(self, title: str, message: str) -> None:
        self._new_page(title)
        self.message = self._label(message, "plain", 40, 96, 720, 120)
        self._button("Close", 590, 170, self.reject, primary=True)
        self.panel.show()

    def _show_choice(self, first: date, last: date) -> None:
        self._new_page("Export history")
        self._label("Records available: %s to %s" % (_words(first), _words(last)),
                    "grey", 40, 78, 720, 32)
        self._label("From", "plain", 40, 139, 110, 58)
        self.from_edit = _DateEdit(self.panel, self._scale)
        self._place(self.from_edit, 160, 139, 420, 58)
        self._label("To", "plain", 40, 219, 110, 58)
        self.to_edit = _DateEdit(self.panel, self._scale)
        self._place(self.to_edit, 160, 219, 420, 58)
        for edit, day in ((self.from_edit, max(first, last - timedelta(days=6))),
                          (self.to_edit, last)):
            edit.setDateRange(_qdate(first), _qdate(last))
            edit.setDate(_qdate(day))
            edit.dateChanged.connect(self._dates_changed)
        self.note = self._label("", "grey", 40, 296, 560, 82)
        self._button("Cancel", 420, 150, self.reject)
        self.export_button = self._button("Export", 590, 170, self.export, primary=True)
        self._dates_changed()
        self.panel.show()

    def _show_done(self, path: Path, count: int) -> None:
        self._new_page("Export complete")
        self._label("%s saved to" % _records(count), "plain", 40, 102, 720, 40)
        if self._linux:
            try:
                shown = str(path.relative_to(self._app_dir))
            except ValueError:
                shown = str(path)
            advice = ("To copy it, shut down the Pi, then put the SD card in your computer.\n"
                      "It is on the “bootfs” drive.")
        else:
            shown = str(path)
            advice = "The file is on this computer."
        self.path_text = shown
        self._path_label(shown)
        self._label(advice, "grey", 40, 246, 720, 68)
        self._button("Done", 590, 170, self.accept, primary=True).setFocus()
        self.panel.show()

    def _path_label(self, text: str) -> None:
        """A long path gets a smaller font, then is broken over lines."""
        s = self._scale
        room = 680 * s
        small = font(26 * s)
        while (small.pixelSize() > 18 * s
               and QFontMetricsF(small).horizontalAdvance(text) > room):
            small.setPixelSize(small.pixelSize() - 1)
        metrics = QFontMetricsF(small)
        lines = [""]
        for character in text:
            if lines[-1] and metrics.horizontalAdvance(lines[-1] + character) > room:
                lines.append("")
            lines[-1] += character
        height = max(60, len(lines) * 28 + 16)
        label = self._label("\n".join(lines), "path", 40, 156, 720, min(height, 88))
        label.setWordWrap(False)
        label.setStyleSheet("font-size: %dpx;" % small.pixelSize())

    # Actions

    def _selected(self):
        return self.from_edit.date().toPyDate(), self.to_edit.date().toPyDate()

    def _set_note(self, text: str, problem: bool = False) -> None:
        self.note.setText(text)
        self.note.setObjectName("problem" if problem else "grey")
        self.note.style().unpolish(self.note)
        self.note.style().polish(self.note)

    def _dates_changed(self) -> None:
        start, end = self._selected()
        count, problem = 0, None
        if start > end:
            problem = "The From date is after the To date."
        else:
            try:
                count = self._history.count(start, end)
            except (sqlite3.Error, OSError) as error:
                _log.error("Export: %s", error)
                problem = _explain(error, self._linux)
            else:
                if not count:
                    problem = "There are no records between these dates."
        self.export_button.setEnabled(problem is None)
        if problem:
            self._set_note(problem, problem=True)
        elif self._linux:
            self._set_note("%s. Saves to the SD card’s boot partition,\n"
                           "which your computer can read." % _records(count))
        else:
            self._set_note("%s. Saves to the exports folder." % _records(count))

    def export(self) -> None:
        if not self.export_button.isEnabled():
            return
        start, end = self._selected()
        self._set_note("Exporting…")
        self.note.repaint()  # a long export blocks the screen, so say so first
        try:
            path, count = self._history.export_csv(start, end, self._export_dir)
        except (OSError, sqlite3.Error) as error:
            _log.error("Export failed: %s", error)
            self._set_note(_explain(error, self._linux), problem=True)
        else:
            _log.info("Exported %d records to %s", count, path)
            self._show_done(path, count)

    def focus_default(self) -> None:
        button = self.panel.findChild(QPushButton, "primary")
        (button if button.isEnabled() else self).setFocus()

    # Placement

    def _centre(self) -> None:
        s = self._scale
        width, height = round(800 * s), round(470 * s)
        self.panel.setGeometry((self.width() - width) // 2,
                               max(0, round(226 * s + (self.height() - 1006 * s) / 2)),
                               width, height)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Resize and watched is self.parentWidget():
            self.resize(watched.size())
            if self.panel is not None:
                self._centre()
        return False

    def paintEvent(self, event) -> None:
        QPainter(self).fillRect(self.rect(), QColor(0, 0, 0, 150))
