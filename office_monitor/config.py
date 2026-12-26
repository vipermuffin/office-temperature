"""Reads settings.ini."""
import configparser
import math
from dataclasses import dataclass, fields
from pathlib import Path
from typing import List, Tuple


@dataclass(frozen=True)
class Settings:
    temperature_offset_f: float = 0.0
    humidity_offset: float = 0.0
    screen_off_minutes: int = 0  # 0 means always on


# name: (converter, lowest, highest, description of what is allowed)
_RULES = {
    "temperature_offset_f": (float, -20, 20, "a number from -20 to 20"),
    "humidity_offset": (float, -30, 30, "a number from -30 to 30"),
    "screen_off_minutes": (int, 0, 1440, "a whole number of minutes from 0 to 1440"),
}


def load(path: Path) -> Tuple[Settings, List[str]]:
    """Settings, plus a plain-language problem per invalid value (its default is used).

    Never raises for a missing, unreadable or malformed file.
    """
    # default_section is unmatchable so that [DEFAULT] is reported like any other section.
    parser = configparser.ConfigParser(interpolation=None, default_section="\0")
    try:
        # utf-8-sig and universal newlines cope with a file edited on a Mac or PC.
        parser.read_string(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return Settings(), []
    except OSError:
        return Settings(), [
            "The settings file %s could not be read. The default settings are used." % path
        ]
    except (UnicodeError, configparser.Error):
        return Settings(), [
            "The settings file %s is not laid out correctly. It needs a [monitor] line "
            "followed by lines like name = value, with each name only once. "
            "The default settings are used." % path
        ]

    problems = [
        "The settings file has a section [%s], which is ignored. "
        "All settings belong under [monitor]." % section
        for section in parser.sections()
        if section != "monitor"
    ]
    values = {}
    defaults = {field.name: field.default for field in fields(Settings)}
    items = parser.items("monitor") if parser.has_section("monitor") else []
    for name, text in items:
        if name not in _RULES:
            problems.append(
                'The setting "%s" is not recognized, so it is ignored. Check the spelling. '
                "The settings are %s." % (name, ", ".join(_RULES))
            )
            continue
        convert, lowest, highest, allowed = _RULES[name]
        try:
            value = convert(text)
            # Written this way round so that nan fails too.
            valid = lowest <= value <= highest and math.isfinite(value)
        except ValueError:
            valid = False
        if valid:
            values[name] = value
        else:
            problems.append(
                'The setting %s is "%s", but it must be %s. The default, %g, is used.'
                % (name, " ".join(text.split()), allowed, defaults[name])
            )
    return Settings(**values), problems
