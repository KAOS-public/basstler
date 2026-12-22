"""
Committing a symbolic link on any platform, without making one on disk.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from basstler.git.commands import GitCommandRunner, GitFileMode
from basstler.git.command_options import GitOption
from basstler.text_file import TextFile


@dataclass(frozen=True)
class SymbolicLink:
    """
    A symbolic link of a commit.
    """

    path: PurePosixPath
    """
    Where it is, from the commit's root.
    """

    target: str
    """
    The path it points to.
    """

    def commit_on(self, git: GitCommandRunner, parent: str) -> str:
        """
        :param git: A checkout, whose index is replaced.
        :param parent: The commit to build on.
        :return: A commit holding the link beside the parent's other files.
        """
        written = git.working_directory / "link-target"
        TextFile(written).write(self.target)
        blob = git.run("hash-object", GitOption.WRITE_OBJECT, str(written))
        written.unlink()
        git.run("read-tree", parent)
        git.run(
            "update-index",
            GitOption.ADD_TO_INDEX,
            GitOption.CACHE_INFO,
            f"{GitFileMode.SYMBOLIC_LINK},{blob},{self.path}",
        )
        tree = git.run("write-tree")
        return git.run(
            "commit-tree", tree, GitOption.PARENT, parent, GitOption.MESSAGE, "Link"
        )
