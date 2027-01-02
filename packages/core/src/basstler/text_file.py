"""
Text files read and written as UTF-8 with ``\\n`` line endings, whatever the platform's
locale encoding and newline are.
"""

from __future__ import annotations

import io
import os
import threading
from dataclasses import dataclass
from pathlib import Path, PurePath

UTF_8 = "utf-8"
"""
The encoding every text is read and written in.
"""

UNFINISHED_SUFFIX = ".unfinished"
"""
What ends the name of a file that :meth:`TextFile.write_whole` writes before the file it
is for.
"""

# %% the file


@dataclass(frozen=True, kw_only=True)
class TextFile:
    """
    A file holding text, which on Windows the locale encoding cannot encode in full.
    """

    path: Path
    """
    Where the file is.
    """

    def read(self) -> str:
        """
        :return: The file's text, every line ended by ``\\n`` however it is stored.
        """
        return self.path.read_text(encoding=UTF_8)

    def write(self, *, text: str) -> None:
        """
        Replace the file's content by *text*, with its line endings as given, so a file
        is written the same bytes on every platform.
        """
        self.path.write_bytes(text.encode(UTF_8))

    def write_whole(self, *, text: str) -> None:
        """
        :meth:`write`, except that a write cut short leaves the file as it was, and of
        several at once the last to finish holds.
        """
        writer = f"{os.getpid()}-{threading.get_ident()}"
        unfinished = self.path.with_name(
            f".{self.path.name}.{writer}{UNFINISHED_SUFFIX}"
        )
        TextFile(path=unfinished).write(text=text)
        os.replace(unfinished, self.path)

    @property
    def is_unfinished(self) -> bool:
        """
        Whether it belongs to a :meth:`write_whole` still going on or cut short, so it
        may be gone at any moment.
        """
        return self.path.suffix == UNFINISHED_SUFFIX


# %% text read from elsewhere than the file system


class NamedTextStream(io.StringIO):
    """
    The text of a file read from elsewhere than the file system, such as a commit: a
    parser that names its input in an error names the file.
    """

    def __init__(self, *, text: str, path: PurePath) -> None:
        """
        :param text: The file's text.
        :param path: The path the reader knows the file by.
        """
        super().__init__(text)
        self.name = path.as_posix()
        """
        The file's name, under the attribute every file object has it.
        """
