"""Permanent 10-minute records in SQLite, and CSV export."""
import csv
import os
import sqlite3
import tempfile
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Optional, Tuple

from .readings import Reading

PERIOD_SECONDS = 600

# Added later, so older databases lack them and their old records leave them empty.
_DEW_COLUMNS = ("dew_avg_f", "dew_min_f", "dew_max_f")
_VALUES = ("temp_avg_f, temp_min_f, temp_max_f, rh_avg, rh_min, rh_max, "
           + ", ".join(_DEW_COLUMNS))
_CSV_HEADER = ["start_local", "start_utc", "readings"] + _VALUES.split(", ")


class _Stats:
    def __init__(self) -> None:
        self.count = 0
        self.total = 0.0
        self.low = float("inf")
        self.high = float("-inf")

    def add(self, value: float) -> None:
        self.count += 1
        self.total += value
        self.low = min(self.low, value)
        self.high = max(self.high, value)

    def summary(self) -> Tuple[float, float, float]:
        return self.total / self.count, self.low, self.high


def _midnight(day: date) -> float:
    """Unix time of local midnight; mktime applies the DST rules for that day."""
    return datetime.combine(day, time()).timestamp()


def _bounds(start: date, end: date) -> Tuple[float, float]:
    if start > end:
        raise ValueError("start date is after end date")
    return _midnight(start), _midnight(end + timedelta(days=1))


class History:
    """sqlite3.Error and OSError are allowed to propagate; the window reports them."""

    def __init__(self, path: Path) -> None:
        """Open or create the database, creating parent folders."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path))
        self._closed = False
        self._start_period(None)
        # Survives power loss. EXTRA also syncs the folder after the journal is deleted,
        # so a committed record cannot be rolled back on the next open.
        self._db.execute("PRAGMA journal_mode=DELETE")
        self._db.execute("PRAGMA synchronous=EXTRA")
        with self._db:
            # Explicit, because sqlite3 would otherwise commit each change to the
            # layout by itself. An interrupted upgrade is redone at the next open.
            self._db.execute("BEGIN")
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS records ("
                "start INTEGER NOT NULL, readings INTEGER NOT NULL, "
                "temp_avg_f REAL NOT NULL, temp_min_f REAL NOT NULL, "
                "temp_max_f REAL NOT NULL, rh_avg REAL NOT NULL, "
                "rh_min REAL NOT NULL, rh_max REAL NOT NULL, "
                + ", ".join(name + " REAL" for name in _DEW_COLUMNS) + ")")
            have = {row[1] for row in self._db.execute("PRAGMA table_info(records)")}
            for name in _DEW_COLUMNS:
                if name not in have:
                    self._db.execute("ALTER TABLE records ADD COLUMN %s REAL" % name)
            self._db.execute(
                "CREATE INDEX IF NOT EXISTS records_start ON records (start)")

    def _start_period(self, start: Optional[int]) -> None:
        self._period = start
        self._temp = _Stats()
        self._humidity = _Stats()
        self._dew = _Stats()

    def add(self, reading: Reading) -> None:
        """Add to the current period. Saves the previous period when the period changes,
        in either direction (the OS clock can be set back)."""
        start = int(reading.time // PERIOD_SECONDS) * PERIOD_SECONDS
        try:
            if start != self._period:
                self.flush()
        finally:
            # Runs even if saving failed, so this reading is not lost with it.
            if start != self._period:
                self._start_period(start)
            if reading.ok:
                self._temp.add(reading.temp_f)
                self._humidity.add(reading.humidity)
                self._dew.add(reading.dew_point_f)

    def flush(self) -> None:
        """Save the current partial period, if it has good readings, and start afresh."""
        period, temp, humidity, dew = (self._period, self._temp, self._humidity,
                                       self._dew)
        # Reset first: a failed save is dropped, not retried on every later reading.
        self._start_period(None)
        if not temp.count:
            return
        with self._db:
            self._db.execute(
                "INSERT INTO records (start, readings, " + _VALUES + ") "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (period, temp.count) + temp.summary() + humidity.summary()
                + dew.summary())

    def close(self) -> None:
        """Flush, then close. Safe to call twice."""
        if self._closed:
            return
        try:
            self.flush()
        finally:
            self._db.close()
            self._closed = True

    def date_range(self) -> Optional[Tuple[date, date]]:
        """Local dates of the earliest and latest saved records, or None."""
        first, last = self._db.execute(
            "SELECT MIN(start), MAX(start) FROM records").fetchone()
        if first is None:
            return None
        return date.fromtimestamp(first), date.fromtimestamp(last)

    def count(self, start: date, end: date) -> int:
        """Records whose period starts on local dates start..end inclusive."""
        return self._db.execute(
            "SELECT COUNT(*) FROM records WHERE start >= ? AND start < ?",
            _bounds(start, end)).fetchone()[0]

    def export_csv(self, start: date, end: date, folder: Path) -> Tuple[Path, int]:
        """Write office_<start>_to_<end>.csv in folder; returns (path, record count)."""
        bounds = _bounds(start, end)
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "office_{}_to_{}.csv".format(start.isoformat(), end.isoformat())
        handle, temporary = tempfile.mkstemp(suffix=".tmp", dir=str(folder))
        count = 0
        try:
            with open(handle, "w", newline="", encoding="ascii") as out:
                writer = csv.writer(out)
                writer.writerow(_CSV_HEADER)
                rows = self._db.execute(
                    "SELECT start, readings, " + _VALUES + " FROM records "
                    "WHERE start >= ? AND start < ? ORDER BY start, rowid", bounds)
                for row in rows:
                    utc = datetime.fromtimestamp(row[0], timezone.utc)
                    writer.writerow(
                        [datetime.fromtimestamp(row[0]).strftime("%Y-%m-%d %H:%M:%S"),
                         utc.strftime("%Y-%m-%dT%H:%M:%SZ"), row[1]]
                        + ["" if value is None else "{:.2f}".format(value)
                           for value in row[2:]])
                    count += 1
                out.flush()
                os.fsync(out.fileno())
            os.replace(temporary, str(path))
        except BaseException:
            try:
                os.remove(temporary)
            except OSError:
                pass  # keep the original error
            raise
        return path, count
