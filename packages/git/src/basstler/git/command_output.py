"""
What a running git command writes, read without disturbing whoever still writes.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from io import BytesIO, TextIOWrapper
from typing import IO, Self

from basstler.text_file import UTF_8

# %% a file commands write to


@dataclass(frozen=True, kw_only=True)
class CommandOutputFile:
    """
    A file a command writes to, gone once no process has it open.

    A process the command leaves behind can go on writing where the command stopped.
    """

    file: IO[bytes]
    """
    The file, given to the command as its stdout or stderr.
    """

    @classmethod
    @contextmanager
    def opened(cls) -> Iterator[Self]:
        """
        :return: An empty file, open until the block ends.
        """
        with tempfile.TemporaryFile() as file:
            yield cls(file=file)

    def text(self) -> str:
        """
        :return: What was written so far, bytes that are no UTF-8 kept as surrogates.
        """
        written = BytesIO(self._read_from_start())
        with TextIOWrapper(written, encoding=UTF_8, errors="surrogateescape") as reader:
            return reader.read()

    def _read_from_start(self) -> bytes:
        """
        :return: What was written so far. The position in :attr:`file`, which is also where
            the command writes next, stays.
        """
        descriptor = self.file.fileno()
        if os.name != "nt":
            return os.pread(descriptor, os.fstat(descriptor).st_size, 0)
        # Windows opens a file that goes with its last user only for one more such user.
        flags = os.O_RDONLY | os.O_BINARY | os.O_TEMPORARY
        with open(os.open(self.file.name, flags), "rb") as reader:
            return reader.read()
