"""
Searching the files of one commit.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.exit_codes import ExitCode
from basstler.git.commands import GitCommandRunner, TreeEntry
from basstler.git.command_options import GitOption

# %% the search


class GitGrepExitCode(ExitCode):
    """
    What ``git grep`` exits with.
    """

    SUCCESS = 0
    """
    At least one line matched.
    """

    NO_MATCH = 1
    """
    Nothing matched.
    """


@dataclass(frozen=True)
class CommitTree:
    """
    The files of one commit, searched for words and paths.
    """

    git: GitCommandRunner
    """
    The checkout holding the commit.
    """

    commit: str
    """
    The commit searched.
    """

    @cached_property
    def file_paths(self) -> frozenset[PurePosixPath]:
        """
        The path of every file of the commit, from its root.

        :raises GitCommandFailed: If listing the files fails.
        """
        return frozenset(entry.path for entry in self.entries)

    @cached_property
    def symbolic_links(self) -> frozenset[PurePosixPath]:
        """
        The paths among :attr:`file_paths` that are symbolic links.

        :raises GitCommandFailed: If listing the files fails.
        """
        return frozenset(entry.path for entry in self.entries if entry.is_symbolic_link)

    @cached_property
    def entries(self) -> tuple[TreeEntry, ...]:
        """
        Everything the commit holds, in path order.

        :raises GitCommandFailed: If listing the files fails.
        """
        return self.git.tree_entries(self.commit)

    @cached_property
    def path_names(self) -> frozenset[str]:
        """
        The name of every directory and the stem of every file in the commit.

        :raises GitCommandFailed: If listing the files fails.
        """
        return frozenset(
            name for path in self.file_paths for name in (*path.parent.parts, path.stem)
        )

    def mentions(self, word: str) -> bool:
        """
        :param word: A name or any other fixed string.
        :return: Whether any file of the commit holds it as a whole word, or one of
            :attr:`path_names` is it.
        :raises GitCommandFailed: If the search itself fails.
        """
        if word in self.path_names:
            return True
        search = self.git.attempt(
            "grep",
            GitOption.QUIET,
            GitOption.WHOLE_WORDS,
            GitOption.FIXED_STRINGS,
            GitOption.PATTERN,
            word,
            self.commit,
        )
        if search.exit_status == GitGrepExitCode.NO_MATCH:
            return False
        return search.raise_if_failed().succeeded

    def holds(self, path: PurePosixPath) -> bool:
        """
        :param path: A path from the commit's root.
        :return: Whether the commit has a file there.
        """
        return path in self.file_paths

    def contents(self, paths: Sequence[PurePosixPath]) -> dict[PurePosixPath, bytes]:
        """
        :param paths: Paths from the commit's root.
        :return: The bytes of each file the commit has among them, by its path.
        :raises GitCommandFailed: If reading the files fails.
        """
        names = {f"{self.commit}:{path}": path for path in paths}
        return {
            names[name]: content
            for name, content in self.git.object_contents(tuple(names)).items()
        }
