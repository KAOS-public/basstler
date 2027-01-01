"""
Keeping two programs from changing the same folder at once.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path


@dataclass(frozen=True, kw_only=True)
class FolderLock:
    """
    A file that one thread of one program holds at a time, which a program that dies
    lets go of.
    """

    file: Path
    """
    The file, made once it is held.
    """

    longest_wait: timedelta = timedelta(minutes=5)
    """
    How long to wait for whoever holds it.
    """

    @contextmanager
    def held(self) -> Iterator[None]:
        """
        Hold the lock until the block ends.

        :raises sqlite3.OperationalError: If somebody else holds it for too long.
        """
        self.file.parent.mkdir(parents=True, exist_ok=True)
        # An exclusive transaction of SQLite is a lock that works on every system.
        connection = sqlite3.connect(
            self.file, timeout=self.longest_wait.total_seconds(), isolation_level=None
        )
        with closing(connection):
            connection.execute("BEGIN EXCLUSIVE")
            yield
