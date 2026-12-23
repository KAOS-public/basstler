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
from basstler.text_file import TextFile

PACK_WRITING_SUBCOMMAND = "index-pack"
"""
The git subcommand a fetch starts to write the pack it receives.
"""


@dataclass(kw_only=True)
class RemoteTraffic:
    """
    What a running git command exchanges with its remote, whatever the transport.
    """

    trace: Path
    """
    The file git notes the traffic in, emptied each time it is looked at.
    """

    started_commands: Path
    """
    The file git notes each command it starts in.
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
            started_commands = Path(directory) / RemoteTrafficFile.COMMANDS
            started_commands.touch()
            yield cls(trace=trace, started_commands=started_commands)

    @property
    def environment(self) -> dict[GitVariable, str]:
        """
        :return: The variables that make git note its traffic and its commands.
        """
        return {
            GitVariable.TRACE: self.started_commands.as_posix(),
            GitVariable.TRACE_PACKETS: self.trace.as_posix(),
            GitVariable.TRACE_PACKFILE: self.trace.as_posix(),
        }

    @property
    def has_begun_a_pack(self) -> bool:
        """
        :return: Whether the command began to write a pack it receives.
        """
        return PACK_WRITING_SUBCOMMAND in TextFile(path=self.started_commands).read()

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
