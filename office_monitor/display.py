"""Turns the screen off after inactivity, using swayidle and wlopm on the Pi."""


class ScreenShutoff:
    def __init__(self, minutes: int) -> None:
        """0 disables it."""
        raise NotImplementedError

    def start(self) -> bool:
        """Start swayidle. False (and a logged warning) if it is needed but unavailable."""
        raise NotImplementedError

    def stop(self) -> None:
        """Stop only the process this object started, and turn the screen back on."""
        raise NotImplementedError
