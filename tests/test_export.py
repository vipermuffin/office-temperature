import csv
import errno
import sqlite3
from datetime import date, datetime

import pytest
from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import QLabel, QPushButton

from office_monitor.history import History
from office_monitor.readings import Reading


@pytest.fixture
def history(tmp_path):
    """One record on each of 1 to 10 March 2027, and one on 20 March."""
    history = History(tmp_path / "history.db")
    for day in list(range(1, 11)) + [20]:
        history.add(Reading(datetime(2027, 3, day, 12).timestamp(), 72.0, 31.0))
    history.flush()
    return history


@pytest.fixture
def window(make_window, history):
    return make_window(history=history)


def open_dialog(window):
    window.export_button.click()
    return window.dialog


def words(dialog):
    return " ".join(label.text() for label in dialog.panel.findChildren(QLabel))


def test_defaults_to_the_last_seven_days(window):
    dialog = open_dialog(window)
    assert dialog.from_edit.date().toPyDate() == date(2027, 3, 14)
    assert dialog.to_edit.date().toPyDate() == date(2027, 3, 20)
    assert dialog.from_edit.minimumDate().toPyDate() == date(2027, 3, 1)
    assert dialog.to_edit.maximumDate().toPyDate() == date(2027, 3, 20)
    assert "1 record." in dialog.note.text()


def test_export_succeeds(window, tmp_path):
    dialog = open_dialog(window)
    dialog.from_edit.setDate(QDate(2027, 3, 8))
    assert "4 records." in dialog.note.text()
    dialog.export_button.click()
    assert "Export complete" in words(dialog) and "4 records saved to" in words(dialog)
    assert dialog.path_text == "exports/office_2027-03-08_to_2027-03-20.csv"
    assert "shut down the Pi" in words(dialog)
    with open(str(tmp_path / dialog.path_text)) as file:
        assert len(list(csv.reader(file))) == 5
    dialog.panel.findChild(QPushButton, "primary").click()
    assert window.dialog is None and window.export_button.isEnabled()


def test_full_path_and_no_card_advice_off_linux(make_window, history, tmp_path):
    dialog = open_dialog(make_window(history=history, linux=False))
    assert "SD card" not in dialog.note.text()
    dialog.export_button.click()
    assert dialog.path_text.startswith(str(tmp_path))
    assert "SD card" not in words(dialog)


@pytest.mark.parametrize("start, end, reason", [
    (QDate(2027, 3, 9), QDate(2027, 3, 2), "From date is after"),
    (QDate(2027, 3, 12), QDate(2027, 3, 18), "no records between"),
])
def test_bad_range_disables_export(window, start, end, reason):
    dialog = open_dialog(window)
    dialog.from_edit.setDate(start)
    dialog.to_edit.setDate(end)
    assert not dialog.export_button.isEnabled()
    assert reason in dialog.note.text()


def test_empty_history_offers_only_close(make_window):
    dialog = open_dialog(make_window())
    assert "no records yet" in words(dialog)
    assert [b.text() for b in dialog.panel.findChildren(QPushButton)] == ["Close"]


@pytest.mark.parametrize("error, message", [
    (OSError(errno.ENOSPC, "No space"), "SD card is full"),
    (OSError(errno.EACCES, "Denied"), "No permission"),
    (OSError(errno.EIO, "Input/output error"), "Input/output error"),
    (sqlite3.DatabaseError("malformed"), "history could not be read: malformed"),
])
def test_write_failure_is_explained_and_can_be_retried(window, history, monkeypatch,
                                                       error, message):
    def fail(*args):
        raise error

    dialog = open_dialog(window)
    with monkeypatch.context() as patch:
        patch.setattr(history, "export_csv", fail)
        dialog.export_button.click()
    assert message in dialog.note.text()
    assert dialog.export_button.isEnabled()
    dialog.export_button.click()
    assert "Export complete" in words(dialog)


def test_sampling_carries_on_while_the_dialog_is_open(window):
    dialog = open_dialog(window)
    before = window.header
    window.step(3)
    assert window.dialog is dialog and dialog.isVisible()
    assert len(window.window_data.readings) == 3
    assert window.header != before
    assert not window.export_button.isEnabled()
    window.grab()
    dialog.reject()
    assert window.dialog is None


def test_export_does_not_save_the_unfinished_period(window, history):
    window.step(3)
    open_dialog(window).export_button.click()
    assert history.count(date(2027, 3, 18), date(2027, 3, 18)) == 0
