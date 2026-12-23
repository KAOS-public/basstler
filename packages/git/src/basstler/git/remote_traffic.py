"""
Telling a remote that is slow from one that has fallen silent.
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Self

from basstler.directory_tree import DirectoryTree
from basstler.git.environment import GitVariable
from basstler.git.locations import RemoteTrafficDirectory, RemoteTrafficFile

if sys.platform != "win32":
    import fcntl

PACK_SIGNATURE = b"PACK" + (2).to_bytes(4)
"""
What a pack begins with, its version included.

The number of its objects follows.
"""

OBJECT_COUNT_SIZE = 4
"""
How many bytes hold the number of a pack's objects.
"""

# %% the traffic


@dataclass(kw_only=True)
class RemoteTraffic(ABC):
    """
    What a running git command exchanges with its remote, whatever the transport.
    """

    started: float = field(default_factory=time.monotonic)
    """
    When the command started, on the monotonic clock.
    """

    last_seen: float = field(default_factory=time.monotonic)
    """
    When traffic was last found, or the command started, on the monotonic clock.
    """

    received_object_count: int = 0
    """
    How many objects the pack holds that the command began to receive, 0 before one.
    """

    latest_notes: bytes = b""
    """
    The end of what git noted, in which the start of a pack may be cut off.
    """

    @classmethod
    @abstractmethod
    def watched(cls) -> Iterator[Self]:
        """
        :return: The traffic of a command about to start, watched until the block ends.
        """

    @property
    @abstractmethod
    def destination(self) -> str:
        """
        :return: The path git opens to note its traffic.
        """

    @property
    def inherited_descriptors(self) -> tuple[int, ...]:
        """
        :return: The file descriptors the command has to inherit to note its traffic.
        """
        return ()

    @property
    def environment(self) -> dict[GitVariable, str]:
        """
        :return: The variables that make git note its traffic.
        """
        return dict.fromkeys(
            (GitVariable.TRACE_PACKETS, GitVariable.TRACE_PACKFILE), self.destination
        )

    def take(self, notes: bytes) -> None:
        """
        :param notes: What git noted since the last notes taken.
        """
        self.last_seen = time.monotonic()
        if self.received_object_count > 0:
            return
        noted = self.latest_notes + notes
        _, _, pack = noted.partition(PACK_SIGNATURE)
        if len(pack) >= OBJECT_COUNT_SIZE:
            self.received_object_count = int.from_bytes(pack[:OBJECT_COUNT_SIZE])
        self.latest_notes = noted[-len(PACK_SIGNATURE) - OBJECT_COUNT_SIZE :]

    def has_been_silent_for(self, *, limit: timedelta) -> bool:
        """
        :param limit: The longest silence allowed.
        :return: Whether there was no traffic for that long.
        """
        return time.monotonic() - self.last_seen >= limit.total_seconds()

    def has_lasted(self, *, limit: timedelta) -> bool:
        """
        :param limit: The longest a command may run.
        :return: Whether the command started that long ago.
        """
        return time.monotonic() - self.started >= limit.total_seconds()


# %% noted in a pipe


@dataclass(kw_only=True)
class PipedRemoteTraffic(RemoteTraffic):
    """
    Traffic git notes in a pipe, of which nothing stays once this process ends, however
    it ends.
    """

    write_descriptor: int
    """
    The end of the pipe git writes to.
    """

    @classmethod
    @contextmanager
    def watched(cls) -> Iterator[Self]:
        read_descriptor, write_descriptor = os.pipe()
        # A program git runs may close what it inherits and reuse the number for a file
        # of its own, which git would then write to: scripts reuse only low numbers.
        inherited = fcntl.fcntl(write_descriptor, fcntl.F_DUPFD_CLOEXEC, 100)
        os.close(write_descriptor)
        with open(inherited, "wb", buffering=0):
            traffic = cls(write_descriptor=inherited)
            threading.Thread(
                target=traffic.read_all,
                kwargs={"read_descriptor": read_descriptor},
                daemon=True,
            ).start()
            yield traffic

    @property
    def destination(self) -> str:
        return f"/dev/fd/{self.write_descriptor}"

    @property
    def inherited_descriptors(self) -> tuple[int, ...]:
        """
        :attr:`RemoteTraffic.inherited_descriptors`: the end git writes to.
        """
        return (self.write_descriptor,)

    def read_all(self, *, read_descriptor: int) -> None:
        """
        Read what git notes until no process can write any more, then close the pipe.

        :param read_descriptor: The end of the pipe to read from.
        """
        while notes := os.read(read_descriptor, 1024 * 1024):
            self.take(notes)
        os.close(read_descriptor)


# %% noted in a file


@dataclass(kw_only=True)
class FiledRemoteTraffic(RemoteTraffic):
    """
    Traffic git notes in a file, for Windows, where a command cannot inherit a pipe by
    its number.

    A process that ends before its command leaves the file behind, which a later command
    removes.
    """

    trace: Path
    """
    The file, emptied each time it is looked at.
    """

    @classmethod
    @contextmanager
    def watched(cls) -> Iterator[Self]:
        cls.remove_abandoned(age=timedelta(days=1))
        with tempfile.TemporaryDirectory(
            prefix=RemoteTrafficDirectory.PREFIX,
            ignore_cleanup_errors=True,
        ) as directory:
            trace = Path(directory) / RemoteTrafficFile.TRACE
            trace.touch()
            yield cls(trace=trace)

    @staticmethod
    def remove_abandoned(*, age: timedelta) -> None:
        """
        Remove the files of commands whose watching process ended before them, but for
        those Windows refuses to remove because a command still has them open.

        :param age: How long ago a file was made at the least.
        """
        oldest_kept = time.time() - age.total_seconds()
        with os.scandir(tempfile.gettempdir()) as entries:
            abandoned = [
                Path(entry.path)
                for entry in entries
                if entry.name.startswith(RemoteTrafficDirectory.PREFIX)
                and entry.stat().st_mtime < oldest_kept
            ]
        for directory in abandoned:
            DirectoryTree(root=directory, leave_refused_entries=True).remove()

    @property
    def destination(self) -> str:
        return self.trace.as_posix()

    def has_been_silent_for(self, *, limit: timedelta) -> bool:
        """
        :meth:`RemoteTraffic.has_been_silent_for`, looking at the file first.
        """
        if notes := self.trace.read_bytes():
            self.trace.write_bytes(b"")
            self.take(notes)
        return super().has_been_silent_for(limit=limit)
