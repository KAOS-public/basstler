"""
The files of one commit, laid out in a directory of their own.
"""

from __future__ import annotations

import tarfile
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType

from basstler.directory_tree import DirectoryTree
from basstler.git.commands import GitCommandRunner

# %% the snapshot


@dataclass(kw_only=True)
class CommitSnapshot:
    """
    The files of one commit in a scratch directory, removed on exit.
    """

    git: GitCommandRunner
    """
    The checkout holding the commit.
    """

    commit: str
    """
    The commit, or a tree without one.
    """

    scratch_directory: Path = field(init=False)
    """
    The directory to remove, once entered.
    """

    def __enter__(self) -> Path:
        """
        :return: The directory holding the commit's files.
        """
        self.scratch_directory = Path(tempfile.mkdtemp(prefix="basstler-debt-"))
        archive = self.scratch_directory / "commit.tar"
        files = self.scratch_directory / "files"
        self.git.run(
            "archive", "--format=tar", f"--output={archive.as_posix()}", self.commit
        )
        with tarfile.open(archive) as opened:
            opened.extractall(files, filter="data")
        return files.resolve()

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """
        Remove the directory.
        """
        DirectoryTree(root=self.scratch_directory).remove()
