"""
A lock several processes take in turn, held in a file.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

# %% the lock

LOCKED_POSITION = 2**30
"""
The byte Windows locks. It keeps others from reading a locked byte, so this one lies past
the end of the lock's file, which backups and other programs can then read.
"""


@dataclass(frozen=True, kw_only=True)
class FileLock:
    """
    Lets one holder at a time work on what the lock stands for, on any platform.

    The system releases it when its holder ends, however that ends.
    """

    path: Path
    """
    The lock's own file, in an existing directory.

    It is made when missing, stays empty and is never removed.
    """

    @contextmanager
    def held(self) -> Iterator[None]:
        """
        Wait until nobody else holds the lock, and hold it until resumed.

        :raises OSError: On Windows, after another holder kept it for ten seconds.
        """
        with self.path.open("ab") as lock_file, ExitStack() as release:
            descriptor = lock_file.fileno()
            if sys.platform == "win32":
                os.lseek(descriptor, LOCKED_POSITION, os.SEEK_SET)
                msvcrt.locking(descriptor, msvcrt.LK_LOCK, 1)
                release.callback(msvcrt.locking, descriptor, msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(descriptor, fcntl.LOCK_EX)
                release.callback(fcntl.flock, descriptor, fcntl.LOCK_UN)
            yield
