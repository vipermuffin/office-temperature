"""Reads settings.ini."""
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple


@dataclass(frozen=True)
class Settings:
    temperature_offset_f: float = 0.0
    humidity_offset: float = 0.0
    screen_off_minutes: int = 0  # 0 means always on


def load(path: Path) -> Tuple[Settings, List[str]]:
    """Settings, plus a plain-language problem per invalid value (its default is used).

    Never raises for a missing, unreadable or malformed file.
    """
    raise NotImplementedError
