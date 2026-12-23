"""
What one pull request changes by itself, and that change put somewhere else.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.command_options import GitOption
from basstler.git.commands import GitMergeTreeExitCode, GitOutputMarker
from basstler.git.commit import GitCommit
from basstler.git.commit_range import CommitRange, FileChange

# %% a change put on another commit


@dataclass(frozen=True, kw_only=True)
class AppliedChange:
    """
    A change put on a commit it was not written on.
    """

    commit: GitCommit
    """
    The commit holding the result, whose only parent is the commit it was put on.
    """

    conflicting_paths: tuple[PurePosixPath, ...]
    """
    The files git cannot merge, by path; empty when the change applies cleanly.
    """


# %% the change


class OwnChange(CommitRange):
    """
    What a pull request changes since it left the branch it is opened on.
    """

    @cached_property
    def changed_files(self) -> tuple[FileChange, ...]:
        """
        Every file it changes.
        """
        return self.file_changes()

    @cached_property
    def paths(self) -> frozenset[PurePosixPath]:
        """
        The path of every file it changes, a moved file at both its paths.
        """
        return frozenset(
            path
            for change in self.changed_files
            for path in (change.path, change.previous_path)
            if path is not None
        )

    @cached_property
    def line_count(self) -> int:
        """
        How many lines it adds and removes together.
        """
        return sum(change.changed_lines for change in self.changed_files)

    def apply_to(self, *, target: GitCommit, message: str) -> AppliedChange:
        """
        Put this change alone on a commit, without touching a branch or a file.

        :param target: The commit to put it on, whatever it lacks of the branch.
        :param message: The message of the commit holding the result.
        :return: The result, with git's conflict markers where it conflicts.
        :raises GitCommandFailed: If git fails for any reason other than a conflict.
        """
        merge = self.git.attempt(
            "merge-tree",
            GitOption.WRITE_TREE,
            GitOption.NAME_ONLY,
            GitOption.NO_MESSAGES,
            GitOption.NUL_TERMINATED,
            GitOption.MERGE_BASE.join_value(value=self.base_commit.object_hash),
            target.object_hash,
            self.head_commit.object_hash,
        )
        if merge.exit_status != GitMergeTreeExitCode.CONFLICT:
            merge.raise_if_failed()
        tree, *names = merge.output.split(GitOutputMarker.PATH_TERMINATOR)
        commit = self.git.run(
            "commit-tree",
            tree,
            GitOption.PARENT,
            target.object_hash,
            GitOption.MESSAGE,
            message,
        )
        return AppliedChange(
            commit=GitCommit(object_hash=commit),
            conflicting_paths=tuple(
                sorted({PurePosixPath(name) for name in names if name})
            ),
        )
