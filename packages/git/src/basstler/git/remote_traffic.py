"""
Telling a remote that is slow from one that has fallen silent.
"""

from __future__ import annotations

import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Self

from basstler.git.environment import GitVariable
from basstler.git.locations import RemoteTrafficFile


@dataclass(kw_only=True)
class RemoteTraffic:
    """
    What a running git command exchanges with its remote, whatever the transport.
    """

    trace: Path
    """
    The file git notes the traffic in, emptied each time it is looked at.
    """

    last_seen: float = field(default_factory=time.monotonic)
    """
    When traffic was last found, or the command started, on the monotonic clock.
    """

    @classmethod
    @contextmanager
    def watched(cls) -> Iterator[Self]:
        """
        :return: The traffic of a command about to start, watched until the block ends.
        """
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
            trace = Path(directory) / RemoteTrafficFile.TRACE
            trace.touch()
            yield cls(trace=trace)

    @property
    def environment(self) -> dict[GitVariable, str]:
        """
        :return: The variables that make git note its traffic.
        """
        return dict.fromkeys(
            (GitVariable.TRACE_PACKETS, GitVariable.TRACE_PACKFILE),
            self.trace.as_posix(),
        )

    def has_been_silent_for(self, *, limit: timedelta) -> bool:
        """
        :param limit: The longest silence allowed.
        :return: Whether there was no traffic for that long.
        """
        now = time.monotonic()
        if self.trace.stat().st_size > 0:
            self.trace.write_bytes(b"")
            self.last_seen = now
        return now - self.last_seen >= limit.total_seconds()
