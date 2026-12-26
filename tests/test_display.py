import logging
import time

import pytest

from office_monitor.display import ScreenShutoff

# Records its arguments, one per line, in <name>.<pid>, then runs the given body.
SCRIPT = """#!/bin/sh
{setup}
printf '%s\\n' "$@" > "$0.tmp$$"
/bin/mv "$0.tmp$$" "$0.$$"
{body}
"""
STAY = "exec /bin/sleep 30"


def make_tool(folder, name, body="", setup=""):
    path = folder / name
    path.write_text(SCRIPT.replace("{setup}", setup).replace("{body}", body))
    path.chmod(0o755)


def calls(folder, name):
    return [p.read_text().splitlines() for p in folder.glob(name + ".[0-9]*")]


def wait_for_call(folder, name):
    deadline = time.monotonic() + 5
    while not calls(folder, name):
        assert time.monotonic() < deadline, name + " never ran"
        time.sleep(0.01)
    return calls(folder, name)


@pytest.fixture
def tools(tmp_path, monkeypatch):
    make_tool(tmp_path, "swayidle", STAY)
    make_tool(tmp_path, "wlopm")
    monkeypatch.setenv("PATH", str(tmp_path))
    return tmp_path


def test_disabled_does_nothing(tools):
    shutoff = ScreenShutoff(0)
    assert shutoff.start() is True
    shutoff.stop()
    assert not calls(tools, "swayidle") and not calls(tools, "wlopm")


def test_start_and_stop(tools):
    shutoff = ScreenShutoff(5)
    assert shutoff.start() is True
    child = shutoff._process
    try:
        assert wait_for_call(tools, "swayidle") == [
            ["-w", "timeout", "300", "wlopm --off \\*", "resume", "wlopm --on \\*"]
        ]
        assert shutoff.start() is True
        assert shutoff._process is child
    finally:
        shutoff.stop()
    assert child.poll() is not None
    assert calls(tools, "wlopm") == [["--on", "*"]]
    shutoff.stop()
    assert len(calls(tools, "wlopm")) == 1


def test_stop_without_start(tools):
    ScreenShutoff(5).stop()
    assert not calls(tools, "wlopm")


@pytest.mark.parametrize("missing", ["swayidle", "wlopm"])
def test_missing_tool(tools, caplog, missing):
    (tools / missing).unlink()
    shutoff = ScreenShutoff(5)
    with caplog.at_level(logging.WARNING, logger="office_monitor.display"):
        assert shutoff.start() is False
    assert caplog.records
    shutoff.stop()
    assert not calls(tools, "swayidle") and not calls(tools, "wlopm")


def test_start_fails(tools, caplog):
    (tools / "swayidle").write_text("#!/no/such/interpreter\n")
    assert ScreenShutoff(5).start() is False
    assert caplog.records


def test_child_ignoring_sigterm_is_killed(tools):
    make_tool(tools, "swayidle", "while :; do /bin/sleep 0.05; done", setup="trap '' TERM")
    shutoff = ScreenShutoff(1, timeout=0.5)
    assert shutoff.start() is True
    child = shutoff._process
    wait_for_call(tools, "swayidle")
    shutoff.stop()
    assert child.returncode == -9
    assert calls(tools, "wlopm") == [["--on", "*"]]


@pytest.mark.parametrize("body", ["exit 1", "exec /bin/sleep 30"])
def test_stop_ignores_wlopm_failure(tools, body):
    make_tool(tools, "wlopm", body)
    shutoff = ScreenShutoff(1, timeout=0.5)
    assert shutoff.start() is True
    shutoff.stop()
    assert shutoff._process is None
