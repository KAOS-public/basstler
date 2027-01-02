"""
Text files read and written as UTF-8 with ``\\n`` line endings, whatever the platform's
locale encoding and newline are.
"""

from __future__ import annotations

import io
import os
import stat
from dataclasses import dataclass
from pathlib import Path, PurePath
from tempfile import TemporaryDirectory

UTF_8 = "utf-8"
"""
The encoding every text is read and written in.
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

    def write_whole(self, *, text: str, permissions: int | None = None) -> None:
        """
        :meth:`write`, except that a write cut short leaves the file as it was, the last
        of several at once holds and the permissions stay; owner and group do not, and
        other hard links keep the old text. Linux and macOS replace a read-only file.

        :param permissions: The permissions the file gets, ``None`` for those it has.
        :raises PermissionError: In a directory one cannot write in, and on Windows if
            the file is read-only or a reader holds it open; the file stays as it was.
        """
        target = Path(os.path.realpath(self.path))
        if target.is_symlink():
            # Only links in a loop stay one once resolved: this raises what write would.
            target.stat()
        with TemporaryDirectory(dir=target.parent, prefix=".unfinished-") as directory:
            unfinished = Path(directory) / target.name
            TextFile(path=unfinished).write(text=text)
            with unfinished.open("rb+") as written:
                os.fsync(written.fileno())
            if permissions is not None:
                unfinished.chmod(permissions)
            elif target.exists():
                unfinished.chmod(stat.S_IMODE(target.stat().st_mode))
            os.replace(unfinished, target)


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
