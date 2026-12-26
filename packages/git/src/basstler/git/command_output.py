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

    reader: IO[bytes]
    """
    The same file, to read without moving the position in :attr:`file`, which is also
    where the command writes next.
    """

    @classmethod
    @contextmanager
    def opened(cls) -> Iterator[Self]:
        """
        :return: An empty file, open until the block ends.
        """
        with tempfile.TemporaryFile() as file:
            if os.name != "nt":
                yield cls(file=file, reader=file)
                return
            # Opened once for all reads: Windows opens the file no more once one that
            # deletes it with its last user was closed.
            flags = os.O_RDONLY | os.O_BINARY | os.O_TEMPORARY
            with open(os.open(file.name, flags), "rb", buffering=0) as reader:
                yield cls(file=file, reader=reader)

    def text(self) -> str:
        """
        :return: What was written so far, bytes that are no UTF-8 kept as surrogates.
        """
        written = BytesIO(self._read_from_start())
        with TextIOWrapper(written, encoding=UTF_8, errors="surrogateescape") as reader:
            return reader.read()

    def _read_from_start(self) -> bytes:
        """
        :return: What was written so far.
        """
        descriptor = self.reader.fileno()
        size = os.fstat(descriptor).st_size
        if os.name != "nt":
            return os.pread(descriptor, size, 0)
        self.reader.seek(0)
        return self.reader.read(size)
