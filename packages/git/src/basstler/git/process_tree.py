"""
Stopping a git command together with every process it started.
"""

from __future__ import annotations

import os
import signal
import subprocess
import time
from dataclasses import dataclass
from datetime import timedelta
from types import TracebackType


@dataclass(frozen=True, kw_only=True)
class StoppedProcessTree:
    """
    A block that a command does not outlast, nor any process the command started.
    """

    process: subprocess.Popen[str]
    """
    The command, started in a session of its own where the platform has sessions.
    """

    time_to_clean_up: timedelta = timedelta(seconds=0.5)
    """
    How long git may take to remove its lock files before it is killed.
    """

    def __enter__(self) -> None:
        """
        Begin the block, with the command running.
        """

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """
        Stop the command if it still runs.

        :param exception_type: The type of what the block raised.
        :param exception: What the block raised.
        :param traceback: Where it was raised.
        """
        if self.process.poll() is not None:
            return
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(self.process.pid)],
                capture_output=True,
            )
            return
        os.killpg(self.process.pid, signal.SIGTERM)
        give_up = time.monotonic() + self.time_to_clean_up.total_seconds()
        while self.process.poll() is None and time.monotonic() < give_up:
            time.sleep(0.01)
        # Once all have ended, os.killpg would raise, where this command only fails.
        subprocess.run(
            ["sh", "-c", 'kill -s KILL -- "-$0"', str(self.process.pid)],
            capture_output=True,
        )
