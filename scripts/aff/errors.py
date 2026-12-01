"""One deterministic affiliate failure with a stable reason and exit status."""

from __future__ import annotations

from . import config


class AffError(RuntimeError):
    """A failure the CLI turns into an incident and an exit code."""

    def __init__(self, reason, message, *, step="run", exit_code=1, attempts=1):
        super().__init__(message)
        self.reason = reason
        self.step = step
        self.exit_code = int(exit_code)
        self.attempts = int(attempts)

    @property
    def next_action(self):
        return config.NEXT_ACTION.get(self.reason, config.NEXT_ACTION["unexpected"])
