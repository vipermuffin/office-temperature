import os
import signal
import sqlite3
import subprocess
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from office_monitor.history import History
from office_monitor.readings import Reading, dew_point_f

ROOT = Path(__file__).resolve().parents[1]
HEADER = ("start_local,start_utc,readings,temp_avg_f,temp_min_f,temp_max_f,"
          "rh_avg,rh_min,rh_max,dew_avg_f,dew_min_f,dew_max_f")
DAY = date(2027, 3, 1)


@pytest.fixture(autouse=True)
def chicago():
    old = os.environ.get("TZ")
    os.environ["TZ"] = "America/Chicago"
    time.tzset()
    yield
    if old is None:
        del os.environ["TZ"]
    else:
        os.environ["TZ"] = old
    time.tzset()


@pytest.fixture
def history(tmp_path):
    h = History(tmp_path / "data" / "history.db")
    yield h
    h.close()


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc).timestamp()


BASE = utc(2027, 3, 1, 15, 10)  # 09:10 local, on a period boundary


def rows(history, tmp_path, start=DAY, end=DAY):
    path, count = history.export_csv(start, end, tmp_path / "out")
    lines = path.read_text().splitlines()
    assert lines[0] == HEADER
    assert count == len(lines) - 1 == history.count(start, end)
    return [line.split(",") for line in lines[1:]]


def test_exact_csv_content(history, tmp_path):
    values = [(70, 40), (71, 41), (74, 45.5)]
    dew = [dew_point_f(temp, rh) for temp, rh in values]
    for i, (temp, rh) in enumerate(values):
        history.add(Reading(BASE + 10 * i, temp, rh))
    history.flush()
    path, count = history.export_csv(DAY, DAY, tmp_path / "a" / "b")
    assert path.name == "office_2027-03-01_to_2027-03-01.csv"
    assert count == 1
    assert path.read_bytes() == (
        HEADER + "\r\n2027-03-01 09:10:00,2027-03-01T15:10:00Z,3,"
        "71.67,70.00,74.00,42.17,40.00,45.50,%.2f,%.2f,%.2f\r\n"
        % (sum(dew) / 3, min(dew), max(dew))).encode()
    assert os.listdir(str(path.parent)) == [path.name]


def test_period_boundaries(history, tmp_path):
    for offset in (-0.001, 0, 599.999, 600):
        history.add(Reading(BASE + offset, 70, 40))
    history.flush()
    assert [(r[0][11:], r[2]) for r in rows(history, tmp_path)] == [
        ("09:00:00", "1"), ("09:10:00", "2"), ("09:20:00", "1")]


def test_failed_readings_ignored_but_end_the_period(history, tmp_path):
    history.add(Reading(BASE, 70, 40))
    history.add(Reading(BASE + 10))
    history.add(Reading(BASE + 600))
    assert history.count(DAY, DAY) == 1
    history.flush()  # the second period had no good reading
    result = rows(history, tmp_path)
    assert [(r[2], r[3], r[6]) for r in result] == [("1", "70.00", "40.00")]


def test_empty(history, tmp_path):
    history.add(Reading(BASE))
    history.flush()
    assert history.date_range() is None
    assert rows(history, tmp_path) == []


def test_reversed_range(history, tmp_path):
    later = date(2027, 3, 2)
    with pytest.raises(ValueError):
        history.count(later, DAY)
    with pytest.raises(ValueError):
        history.export_csv(later, DAY, tmp_path / "out")


def test_close_twice_and_reopen(tmp_path):
    database = tmp_path / "history.db"
    h = History(database)
    h.add(Reading(BASE, 70, 40))
    h.flush()
    h.flush()
    h.add(Reading(BASE + 10, 72, 42))
    h.close()
    h.close()
    h = History(database)
    assert h.date_range() == (DAY, DAY)
    assert [r[3] for r in rows(h, tmp_path)] == ["70.00", "72.00"]
    h.close()


def test_clock_set_back(history, tmp_path):
    history.add(Reading(BASE, 70, 40))
    history.add(Reading(BASE - 3600, 71, 40))
    history.add(Reading(BASE, 72, 40))
    history.flush()
    assert [(r[0][11:16], r[3]) for r in rows(history, tmp_path)] == [
        ("08:10", "71.00"), ("09:10", "70.00"), ("09:10", "72.00")]


@pytest.mark.parametrize("day, first, last", [
    # Spring forward: a 23 hour day.
    (date(2027, 3, 14), utc(2027, 3, 14, 6), utc(2027, 3, 15, 4, 50)),
    # Fall back: a 25 hour day.
    (date(2027, 11, 7), utc(2027, 11, 7, 5), utc(2027, 11, 8, 5, 50)),
])
def test_dst_days(history, tmp_path, day, first, last):
    for when in (first - 600, first, last, last + 600):
        history.add(Reading(when, 70, 40))
    history.flush()
    assert history.count(day, day) == 2
    result = rows(history, tmp_path, day, day)
    assert [r[0][:10] for r in result] == [day.isoformat()] * 2
    assert [r[0][11:16] for r in result] == ["00:00", "23:50"]


class FailingDb:
    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db.__enter__()

    def __exit__(self, *args):
        return self.db.__exit__(*args)

    def execute(self, *args):
        raise sqlite3.OperationalError("disk is full")


def test_failed_save_keeps_new_reading(history, tmp_path):
    history.add(Reading(BASE, 70, 40))
    real = history._db
    history._db = FailingDb(real)
    with pytest.raises(sqlite3.OperationalError):
        history.add(Reading(BASE + 600, 75, 50))
    history._db = real
    history.add(Reading(BASE + 610, 77, 50))
    history.add(Reading(BASE + 1200, 80, 50))
    assert [(r[0][11:16], r[2], r[3]) for r in rows(history, tmp_path)] == [
        ("09:20", "2", "76.00")]


@pytest.mark.parametrize("broken", ["fsync", "replace"])
def test_failed_export_leaves_nothing(history, tmp_path, monkeypatch, broken):
    history.add(Reading(BASE, 70, 40))
    history.flush()

    def fail(*args):
        raise OSError("no space")

    monkeypatch.setattr(os, broken, fail)
    with pytest.raises(OSError):
        history.export_csv(DAY, DAY, tmp_path / "out")
    assert os.listdir(str(tmp_path / "out")) == []


def test_records_survive_sigkill(tmp_path):
    database = tmp_path / "history.db"
    script = (
        "import itertools, sys\n"
        "from office_monitor.history import History\n"
        "from office_monitor.readings import Reading\n"
        "h = History(sys.argv[1])\n"
        "for i in itertools.count():\n"
        "    h.add(Reading(float(sys.argv[2]) + i * 600, 70, 40))\n"
        "    print(i, flush=True)  # periods 0..i-1 are now saved\n")
    child = subprocess.Popen(
        [sys.executable, "-c", script, str(database), str(BASE)],
        cwd=str(ROOT), stdout=subprocess.PIPE, universal_newlines=True)
    try:
        for line in child.stdout:
            if int(line) >= 20:
                break
    finally:
        child.send_signal(signal.SIGKILL)
        child.wait()
        child.stdout.close()
    assert child.returncode == -signal.SIGKILL

    History(database).close()  # recovers any interrupted transaction
    db = sqlite3.connect(str(database))
    assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    starts = [r[0] for r in db.execute("SELECT start FROM records ORDER BY start")]
    db.close()
    assert len(starts) >= 20
    assert starts == [int(BASE) + i * 600 for i in range(len(starts))]


OLD_COLUMNS = ("start INTEGER NOT NULL, readings INTEGER NOT NULL, "
               "temp_avg_f REAL NOT NULL, temp_min_f REAL NOT NULL, "
               "temp_max_f REAL NOT NULL, rh_avg REAL NOT NULL, "
               "rh_min REAL NOT NULL, rh_max REAL NOT NULL")
DEW = ["dew_avg_f", "dew_min_f", "dew_max_f"]


def old_database(path, added=()):
    """A database from before dew point was stored, with one record."""
    db = sqlite3.connect(str(path))
    with db:
        db.execute("CREATE TABLE records (%s)" % OLD_COLUMNS)
        db.execute("CREATE INDEX records_start ON records (start)")
        db.execute("INSERT INTO records VALUES (?, 60, 70, 69, 71, 40, 39, 41)",
                   (int(BASE),))
        for name in added:
            db.execute("ALTER TABLE records ADD COLUMN %s REAL" % name)
    db.close()


def columns(path):
    db = sqlite3.connect(str(path))
    result = [row[1] for row in db.execute("PRAGMA table_info(records)")]
    db.close()
    return result


@pytest.mark.parametrize("added", [(), DEW[:1], DEW[:2], DEW])
def test_older_database_is_upgraded(tmp_path, added):
    path = tmp_path / "history.db"
    old_database(path, added)
    History(path).close()
    h = History(path)  # opening again changes nothing
    h.add(Reading(BASE + 600, 70, 40))
    h.flush()
    old, new = rows(h, tmp_path)
    h.close()
    assert old[2:] == ["60", "70.00", "69.00", "71.00", "40.00", "39.00", "41.00",
                       "", "", ""]
    assert new[-3:] == ["%.2f" % dew_point_f(70, 40)] * 3
    History(tmp_path / "new.db").close()
    assert columns(path) == columns(tmp_path / "new.db")
    assert columns(path)[-3:] == DEW


def test_interrupted_upgrade_changes_nothing_and_finishes_later(tmp_path, monkeypatch):
    path = tmp_path / "history.db"
    old_database(path)
    before = columns(path)
    real = sqlite3.connect

    class Interrupted:
        def __init__(self, db):
            self.db = db

        def __enter__(self):
            return self.db.__enter__()

        def __exit__(self, *args):
            return self.db.__exit__(*args)

        def execute(self, sql, *args):
            if "ADD COLUMN dew_max_f" in sql:
                raise sqlite3.OperationalError("interrupted")
            return self.db.execute(sql, *args)

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", lambda *a: Interrupted(real(*a)))
        with pytest.raises(sqlite3.OperationalError):
            History(path)
    assert columns(path) == before
    History(path).close()
    assert columns(path) == before + DEW
