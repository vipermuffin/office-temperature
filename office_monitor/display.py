"""Turns the screen off after inactivity, using swayidle and wlopm on the Pi."""
import ctypes
import logging
import shutil
import signal
import subprocess
import sys
from typing import Callable, Optional

_log = logging.getLogger(__name__)

_PR_SET_PDEATHSIG = 1


def _die_with_parent() -> Optional[Callable[[], None]]:
    """A preexec_fn that makes Linux terminate the child if the app is killed."""
    if sys.platform != "linux":
        return None
    # Loaded before forking, to keep the work done in the child to a minimum.
    prctl = ctypes.CDLL(None).prctl

    def preexec() -> None:
        prctl(_PR_SET_PDEATHSIG, signal.SIGTERM)

    return preexec


class ScreenShutoff:
    def __init__(self, minutes: int, timeout: float = 2.0) -> None:
        """0 disables it. timeout limits each wait in stop(), in seconds."""
        self._minutes = minutes
        self._timeout = timeout
        self._process: Optional[subprocess.Popen] = None
        self._wlopm = ""

    def start(self) -> bool:
        """Start swayidle. False (and a logged warning) if it is needed but unavailable."""
        if self._minutes <= 0:
            return True
        if self._process is not None and self._process.poll() is None:
            return True
        swayidle = shutil.which("swayidle")
        wlopm = shutil.which("wlopm")
        if swayidle is None or wlopm is None:
            _log.warning("Screen shutoff is unavailable: swayidle and wlopm are both needed")
            return False
        # swayidle passes these to sh, so the asterisk is escaped.
        command = [
            swayidle, "-w",
            "timeout", str(self._minutes * 60), r"wlopm --off \*",
            "resume", r"wlopm --on \*",
        ]
        try:
            self._process = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, preexec_fn=_die_with_parent()
            )
        except (OSError, subprocess.SubprocessError) as error:
            _log.warning("Screen shutoff could not start: %s", error)
            return False
        self._wlopm = wlopm
        return True

    def stop(self) -> None:
        """Stop only the process this object started, and turn the screen back on."""
        process, self._process = self._process, None
        if process is None:
            return
        process.terminate()
        try:
            process.wait(self._timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            try:
                process.wait(self._timeout)
            except subprocess.TimeoutExpired:
                _log.warning("swayidle did not stop")
        try:
            subprocess.run([self._wlopm, "--on", "*"], timeout=self._timeout)
        except (OSError, subprocess.SubprocessError) as error:
            _log.warning("Could not turn the screen back on: %s", error)
