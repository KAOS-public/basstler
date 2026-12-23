"""
What one branch changes, and what git makes of merging that change somewhere else.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.command_options import GitOption
from basstler.git.commands import (
    GitMergeTreeExitCode,
    GitOutputMarker,
    TransientGitSetting,
)
from basstler.git.commit_range import CommitRange, FileChange
from basstler.git.commit_tree import CommitTree, GitGrepExitCode

SHORTEST_TELLING_LINE = 12
"""
The fewest characters a line needs before finding it elsewhere says anything.
"""

# %% one conflict


class ConflictMarker(StrEnum):
    """
    The lines git parts the versions of a conflict with, in the order it writes them.
    """

    TARGET = "<<<<<<<"
    """
    Opens the version of the commit merged into.
    """

    ANCESTOR = "|||||||"
    """
    Opens the version both sides started from.
    """

    CHANGE = "======="
    """
    Opens the version of the change.
    """

    END = ">>>>>>>"
    """
    Ends the conflict.
    """

    @classmethod
    def opening(cls, *, line: str) -> ConflictMarker | None:
        """
        :param line: A line of a file with conflicts.
        :return: The marker the line is, ``None`` for any other line.
        """
        return next(
            (
                marker
                for marker in cls
                if line == marker or line.startswith(f"{marker} ")
            ),
            None,
        )


class ConflictKind(StrEnum):
    """
    What resolving a conflict in one file asks for.
    """

    BOTH_ADD = "both sides add lines at the same places"
    """
    Both additions can be kept.
    """

    FOLDER_MOVED = "the folder of a file it adds was moved"
    """
    The file can stay where git put it, in the moved folder.
    """

    BOTH_CHANGE = "both sides change the same lines"
    """
    Somebody has to work out what both meant.
    """


@dataclass(frozen=True, kw_only=True)
class FileConflict:
    """
    One file a change conflicts in.
    """

    path: PurePosixPath
    """
    The file, by its path in the merged commit.
    """

    line_count: int
    """
    How many lines of the change are part of the conflict: those it replaces and those
    it writes, or all it changes in the file when git cannot merge the file at all.
    """

    kind: ConflictKind
    """
    What resolving it asks for.
    """


@dataclass(frozen=True, kw_only=True)
class MergedChange:
    """
    What merging a change into a commit gives.
    """

    tree: str
    """
    The object hash of the merged files.
    """

    conflicts: tuple[FileConflict, ...]
    """
    The files it conflicts in, by path; empty when it merges cleanly.
    """


# %% the change


class CommitText(CommitTree):
    """
    The text of the files of one commit.
    """

    def lines(self, *, paths: frozenset[PurePosixPath] = frozenset()) -> frozenset[str]:
        """
        :param paths: The files to read, every text file when empty.
        :return: Their lines without surrounding blanks, those too short to tell
            anything left out.
        :raises GitCommandFailed: If the search itself fails.
        """
        search = self.git.attempt(
            "grep",
            GitOption.TEXT_FILES_ONLY,
            GitOption.NO_FILE_NAMES,
            GitOption.PATTERN,
            "",
            self.commit,
            GitOption.END_OF_OPTIONS,
            *sorted(path.as_posix() for path in paths),
        )
        if search.exit_status != GitGrepExitCode.NO_MATCH:
            search.raise_if_failed()
        return self.telling(lines=search.output.splitlines())

    @staticmethod
    def telling(*, lines: list[str]) -> frozenset[str]:
        """
        :param lines: Lines of files.
        :return: Those long enough to tell something, without surrounding blanks.
        """
        stripped = (line.strip() for line in lines)
        return frozenset(line for line in stripped if len(line) > SHORTEST_TELLING_LINE)


class OwnChange(CommitRange):
    """
    What a branch changes since it left the commit it builds on.
    """

    @cached_property
    def changed_files(self) -> tuple[FileChange, ...]:
        """
        Every file it changes.
        """
        return self.file_changes()

    @cached_property
    def changed_lines_by_path(self) -> dict[PurePosixPath, int]:
        """
        The lines changed in each file, a moved file at both its paths.
        """
        lines_by_path = {}
        for change in self.changed_files:
            lines_by_path[change.path] = change.changed_lines
            if change.previous_path is not None:
                lines_by_path[change.previous_path] = change.changed_lines
        return lines_by_path

    @cached_property
    def line_count(self) -> int:
        """
        How many lines it adds and removes together.
        """
        return sum(change.changed_lines for change in self.changed_files)

    @cached_property
    def new_lines(self) -> frozenset[str]:
        """
        The lines it adds that no file of :attr:`base_commit` holds.
        """
        difference = self.git.run(
            "diff",
            GitOption.NO_CONTEXT,
            GitOption.NO_COLOR,
            GitOption.NO_EXTERNAL_DIFF,
            GitOption.FIND_RENAMES,
            self.base_commit,
            self.head_commit,
        )
        added = [
            line[1:]
            for line in difference.splitlines()
            if line.startswith("+") and not line.startswith("+++ ")
        ]
        base = CommitText(git=self.git, commit=self.base_commit)
        return CommitText.telling(lines=added) - base.lines()

    def merge_into(self, *, commit: str) -> MergedChange:
        """
        Merge this change alone into a commit, without touching a branch or a file.

        :param commit: The commit merged into, whatever else it lacks of the branch.
        :return: The merged files and the conflicts among them.
        :raises GitCommandFailed: If git cannot merge for a reason other than a conflict.
        """
        merge = self.git.attempt(
            "merge-tree",
            GitOption.WRITE_TREE,
            GitOption.NAME_ONLY,
            GitOption.NO_MESSAGES,
            GitOption.NUL_TERMINATED,
            GitOption.MERGE_BASE.join_value(value=self.base_commit),
            commit,
            self.head_commit,
            environment=TransientGitSetting(
                key="merge.conflictStyle", value="diff3"
            ).variables(environment={}),
        )
        if merge.exit_status != GitMergeTreeExitCode.CONFLICT:
            merge.raise_if_failed()
        tree, *names = merge.output.split(GitOutputMarker.PATH_TERMINATOR)
        paths = sorted({PurePosixPath(name) for name in names if name})
        return MergedChange(
            tree=tree,
            conflicts=tuple(
                self._conflict_in(path=path, merged_tree=tree) for path in paths
            ),
        )

    def _conflict_in(self, *, path: PurePosixPath, merged_tree: str) -> FileConflict:
        """
        :param path: A file the merge conflicts in.
        :param merged_tree: The merged files, with git's conflict markers.
        :return: How much of the change the conflict holds.
        """
        search = self.git.attempt(
            "grep",
            GitOption.TEXT_FILES_ONLY,
            GitOption.NO_FILE_NAMES,
            GitOption.LINE_NUMBERS,
            GitOption.FIXED_STRINGS,
            *(
                part
                for marker in ConflictMarker
                for part in (GitOption.PATTERN, marker)
            ),
            merged_tree,
            GitOption.END_OF_OPTIONS,
            path.as_posix(),
        )
        if search.exit_status != GitGrepExitCode.NO_MATCH:
            search.raise_if_failed()
        ancestor_lines = change_lines = 0
        opened_at: dict[ConflictMarker, int] = {}
        for entry in search.output.splitlines():
            number, _, line = entry.partition(":")
            marker = ConflictMarker.opening(line=line)
            if marker is None:
                continue
            opened_at[marker] = int(number)
            if marker is ConflictMarker.END and len(opened_at) == len(ConflictMarker):
                change = opened_at[ConflictMarker.CHANGE]
                ancestor_lines += change - opened_at[ConflictMarker.ANCESTOR] - 1
                change_lines += int(number) - change - 1
                opened_at = {}
        if ancestor_lines + change_lines > 0:
            return FileConflict(
                path=path,
                line_count=ancestor_lines + change_lines,
                kind=ConflictKind.BOTH_CHANGE
                if ancestor_lines
                else ConflictKind.BOTH_ADD,
            )
        if path not in self.changed_lines_by_path:
            return FileConflict(path=path, line_count=0, kind=ConflictKind.FOLDER_MOVED)
        return FileConflict(
            path=path,
            line_count=self.changed_lines_by_path[path],
            kind=ConflictKind.BOTH_CHANGE,
        )

    def is_already_in(self, *, commit: str) -> bool:
        """
        :param commit: A commit.
        :return: Whether merging this change into it changes no file.
        """
        merged = self.merge_into(commit=commit)
        return not merged.conflicts and merged.tree == self.git.tree_of(commit=commit)
