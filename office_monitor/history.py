"""Permanent 10-minute records in SQLite, and CSV export."""
from datetime import date
from pathlib import Path
from typing import Optional, Tuple

from .readings import Reading

PERIOD_SECONDS = 600


class History:
    """sqlite3.Error and OSError are allowed to propagate; the window reports them."""

    def __init__(self, path: Path) -> None:
        """Open or create the database, creating parent folders."""
        raise NotImplementedError

    def add(self, reading: Reading) -> None:
        """Add to the current period. Saves the previous period when the period changes,
        in either direction (the OS clock can be set back)."""
        raise NotImplementedError

    def flush(self) -> None:
        """Save the current partial period, if it has good readings, and start afresh."""
        raise NotImplementedError

    def close(self) -> None:
        """Flush, then close. Safe to call twice."""
        raise NotImplementedError

    def date_range(self) -> Optional[Tuple[date, date]]:
        """Local dates of the earliest and latest saved records, or None."""
        raise NotImplementedError

    def count(self, start: date, end: date) -> int:
        """Records whose period starts on local dates start..end inclusive."""
        raise NotImplementedError

    def export_csv(self, start: date, end: date, folder: Path) -> Tuple[Path, int]:
        """Write office_<start>_to_<end>.csv in folder; returns (path, record count)."""
        raise NotImplementedError
