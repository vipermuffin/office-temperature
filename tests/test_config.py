import os
from pathlib import Path

import pytest

from office_monitor.config import (Settings, load, load_graph_choice,
                                   save_graph_choice)

SHIPPED = Path(__file__).resolve().parent.parent / "settings.ini"


def load_text(tmp_path, text, encoding="utf-8"):
    path = tmp_path / "settings.ini"
    path.write_bytes(text.encode(encoding))
    return load(path)


def test_defaults():
    assert Settings() == Settings(0.0, 0.0, 0)


def test_shipped_file():
    assert SHIPPED.is_file()
    assert load(SHIPPED) == (Settings(), [])


def test_missing_file(tmp_path):
    assert load(tmp_path / "nope.ini") == (Settings(), [])


@pytest.mark.parametrize("text", ["", "[monitor]\n"])
def test_nothing_set(tmp_path, text):
    assert load_text(tmp_path, text) == (Settings(), [])


@pytest.mark.parametrize("values, expected", [
    ((-1.5, 3, 30), Settings(-1.5, 3.0, 30)),
    ((-20, -30, 0), Settings(-20.0, -30.0, 0)),
    ((20, 30, 1440), Settings(20.0, 30.0, 1440)),
])
def test_valid_values_and_limits(tmp_path, values, expected):
    text = "[monitor]\ntemperature_offset_f=%s\nhumidity_offset=%s\nscreen_off_minutes=%s\n"
    assert load_text(tmp_path, text % values) == (expected, [])


@pytest.mark.parametrize("name, value", [
    (name, value)
    for name, values in [
        ("temperature_offset_f", ["20.1", "-20.1", "nan", "inf", "-inf", "warm", "", "1 # no"]),
        ("humidity_offset", ["30.1", "-30.1", "nan", "inf", "5%"]),
        ("screen_off_minutes", ["-1", "1441", "1.5", "nan", "inf", "ten", "", "9" * 5000]),
    ]
    for value in values
])
def test_invalid_value(tmp_path, name, value):
    settings, problems = load_text(tmp_path, "[monitor]\n%s = %s\n" % (name, value))
    assert settings == Settings()
    assert len(problems) == 1
    assert name in problems[0]
    assert '"%s"' % value in problems[0]
    assert "from" in problems[0] and "The default, 0, is used." in problems[0]


def test_one_bad_value_keeps_the_others(tmp_path):
    settings, problems = load_text(
        tmp_path, "[monitor]\ntemperature_offset_f = 99\nhumidity_offset = 2\n"
    )
    assert settings == Settings(humidity_offset=2.0)
    assert len(problems) == 1


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_bom_and_crlf(tmp_path, encoding):
    text = "# note 50%\r\n[monitor]\r\nhumidity_offset = 2\r\n"
    assert load_text(tmp_path, text, encoding) == (Settings(humidity_offset=2.0), [])


def test_unknown_name(tmp_path):
    settings, problems = load_text(tmp_path, "[monitor]\nhumidty_offset = 2\n")
    assert settings == Settings()
    assert len(problems) == 1 and "humidty_offset" in problems[0]


@pytest.mark.parametrize("section", ["Monitor", "DEFAULT", "other"])
def test_wrong_section(tmp_path, section):
    settings, problems = load_text(tmp_path, "[%s]\nhumidity_offset = 2\n" % section)
    assert settings == Settings()
    assert len(problems) == 1 and section in problems[0]


@pytest.mark.parametrize("data", [
    b"humidity_offset = 2\n",
    b"[monitor]\njust some words\n",
    b"[monitor]\nhumidity_offset = 1\nhumidity_offset = 2\n",
    b"\xff\xfe\x00garbage",
])
def test_malformed_file(tmp_path, data):
    path = tmp_path / "settings.ini"
    path.write_bytes(data)
    settings, problems = load(path)
    assert settings == Settings()
    assert len(problems) == 1


def test_directory_instead_of_file(tmp_path):
    settings, problems = load(tmp_path)
    assert settings == Settings()
    assert len(problems) == 1


def test_graph_choice_round_trip(tmp_path):
    path = tmp_path / "graph.txt"
    assert not load_graph_choice(path)
    for dew_point, text in ((True, "dew_point"), (False, "humidity")):
        save_graph_choice(path, dew_point)
        assert path.read_text() == text
        assert load_graph_choice(path) == dew_point
    assert [p.name for p in tmp_path.iterdir()] == ["graph.txt"]


@pytest.mark.parametrize("data", [b"", b"dew", b"\xff\xfe\x00", b"\0" * 9])
def test_unrecognised_graph_choice_means_humidity(tmp_path, data):
    path = tmp_path / "graph.txt"
    path.write_bytes(data)
    assert not load_graph_choice(path)


def test_unreadable_graph_choice_means_humidity(tmp_path):
    assert not load_graph_choice(tmp_path)  # a folder


@pytest.mark.parametrize("broken", ["fsync", "replace"])
def test_failed_graph_save_keeps_the_old_choice(tmp_path, monkeypatch, broken):
    path = tmp_path / "graph.txt"
    save_graph_choice(path, True)

    def fail(*args):
        raise OSError("no space")

    monkeypatch.setattr(os, broken, fail)
    with pytest.raises(OSError):
        save_graph_choice(path, False)
    assert load_graph_choice(path)
    assert [p.name for p in tmp_path.iterdir()] == ["graph.txt"]
