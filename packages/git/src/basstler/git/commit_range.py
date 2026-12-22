"""
The files changed between two commits, by how many lines and in both their versions.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner, GitOutputMarker
from basstler.git.commit_tree import CommitTree
from basstler.text_file import UTF_8

# %% one file's change


@dataclass(frozen=True)
class FileChange:
    """
    One file changed between two commits, and by how many lines.
    """

    path: PurePosixPath
    """
    Where the file is in the head commit, or was in the base commit when it is deleted.
    """

    insertions: int = 0
    """
    Lines added, zero for a binary file.
    """

    deletions: int = 0
    """
    Lines removed, zero for a binary file.
    """

    previous_path: PurePosixPath | None = None
    """
    Where the file was in the base commit, when the change moves it.
    """

    is_binary: bool = False
    """
    Whether git compares the file as binary, which leaves its lines uncounted.
    """

    @property
    def changed_lines(self) -> int:
        """
        Lines added and removed together.
        """
        return self.insertions + self.deletions


@dataclass(frozen=True)
class FileVersions(FileChange):
    """
    A file's change, with the file's text in both commits.
    """

    base_text: str | None = None
    """
    The file's content in the base commit, ``None`` when it is added or binary.
    """

    head_text: str | None = None
    """
    The file's content in the head commit, ``None`` when it is deleted or binary.
    """


@dataclass(frozen=True)
class ChangedLines:
    """
    The lines of one file two commits hold differently, a moved file being one removed
    and one added.
    """

    path: PurePosixPath
    """
    The file, from the commits' root.
    """

    base: tuple[range, ...] = ()
    """
    The runs of line numbers, counted from one, the base commit has and the head commit
    has not.
    """

    head: tuple[range, ...] = ()
    """
    The runs of line numbers the head commit has and the base commit has not.
    """


# %% the changed files


@dataclass(frozen=True)
class CommitRange:
    """
    The change from a base commit to a head commit.
    """

    git: GitCommandRunner
    """
    The checkout holding both commits.
    """

    base_commit: str
    """
    The commit the change starts from.
    """

    head_commit: str
    """
    The commit the change ends at.
    """

    @cached_property
    def base_tree(self) -> CommitTree:
        """
        The files of :attr:`base_commit`.
        """
        return CommitTree(self.git, self.base_commit)

    @cached_property
    def head_tree(self) -> CommitTree:
        """
        The files of :attr:`head_commit`.
        """
        return CommitTree(self.git, self.head_commit)

    def file_changes(self) -> tuple[FileChange, ...]:
        """
        :return: Every file the range changes, in the order git lists them.
        """
        listing = iter(
            self.git.run(
                "diff",
                GitOption.NUMSTAT,
                GitOption.NUL_TERMINATED,
                GitOption.FIND_RENAMES,
                self.base_commit,
                self.head_commit,
            ).split(GitOutputMarker.PATH_TERMINATOR)
        )
        changes: list[FileChange] = []
        for entry in listing:
            if not entry:
                continue
            insertions, deletions, path = entry.split(
                GitOutputMarker.FIELD_SEPARATOR, 2
            )
            previous_path = None
            if not path:
                previous_path = PurePosixPath(next(listing))
                path = next(listing)
            is_binary = insertions == GitOutputMarker.UNCOUNTED_LINES
            changes.append(
                FileChange(
                    PurePosixPath(path),
                    0 if is_binary else int(insertions),
                    0 if is_binary else int(deletions),
                    previous_path,
                    is_binary,
                )
            )
        return tuple(changes)

    def changed_lines(self) -> tuple[ChangedLines, ...]:
        """
        :return: The changed lines of every file the range changes, ordered by path; a
            file git compares as binary, or whose mode alone changes, has none.
        """
        comparison = (
            GitOption.NO_RENAMES,
            GitOption.NO_COLOR,
            GitOption.NO_EXTERNAL_DIFF,
            GitOption.NO_CONTENT_FILTERS,
            GitOption.DEFAULT_DIFF_ALGORITHM,
            GitOption.INDENTATION_HEURISTIC,
            GitOption.NO_LINES_BETWEEN_HUNKS,
        )
        commits = (self.base_commit, self.head_commit)
        listed = iter(
            self.git.printed_bytes(
                "diff",
                *comparison,
                GitOption.NAME_STATUS,
                GitOption.NUL_TERMINATED,
                *commits,
            )
            .decode(UTF_8)
            .split(GitOutputMarker.PATH_TERMINATOR)[:-1]
        )
        patch = self.git.printed_bytes(
            "diff", *comparison, GitOption.NO_CONTEXT, *commits
        )
        hunks = iter(self.hunks_by_file(patch))
        changes: list[ChangedLines] = []
        for status, path in zip(listed, listed, strict=True):
            removed, added = next(hunks)
            if status == GitOutputMarker.TYPE_CHANGED:
                _, added = next(hunks)
            changes.append(ChangedLines(PurePosixPath(path), removed, added))
        return tuple(sorted(changes, key=lambda changed: changed.path))

    @staticmethod
    def hunks_by_file(
        patch: bytes,
    ) -> list[tuple[tuple[range, ...], tuple[range, ...]]]:
        """
        :param patch: What ``git diff`` prints without context lines.
        :return: For each file, in the patch's order, the lines its hunks remove and the
            lines they add.
        """
        files: list[tuple[list[range], list[range]]] = []
        lines_left_in_hunk = 0
        for line in patch.split(b"\n"):
            if lines_left_in_hunk:
                if not line.startswith(GitOutputMarker.NO_FINAL_LINE_BREAK.encode()):
                    lines_left_in_hunk -= 1
            elif line.startswith(GitOutputMarker.FILE_HEADER.encode()):
                files.append(([], []))
            elif line.startswith(GitOutputMarker.HUNK_HEADER.encode()):
                _, removed, added, *_ = line.decode(UTF_8, "replace").split(" ")
                for runs, written in zip(files[-1], (removed, added), strict=True):
                    first, _, count = written[1:].partition(",")
                    run = range(int(first), int(first) + int(count or 1))
                    lines_left_in_hunk += len(run)
                    if run:
                        runs.append(run)
        return [(tuple(removed), tuple(added)) for removed, added in files]

    def edited_lines(self, path: PurePosixPath) -> tuple[str, ...]:
        """
        :param path: A file's path in both commits.
        :return: The lines the range removes from and adds to the file, each behind its
            ``-`` or ``+``, in diff order and without line numbers or context.
        """
        diff = self.git.run(
            "diff",
            GitOption.NO_CONTEXT,
            GitOption.NO_COLOR,
            GitOption.NO_EXTERNAL_DIFF,
            self.base_commit,
            self.head_commit,
            GitOption.END_OF_OPTIONS,
            str(path),
        )
        lines = diff.splitlines()
        first_hunk = next(
            (
                number
                for number, line in enumerate(lines)
                if line.startswith(GitOutputMarker.HUNK_HEADER)
            ),
            len(lines),
        )
        return tuple(
            line
            for line in lines[first_hunk:]
            if not line.startswith(GitOutputMarker.HUNK_HEADER)
        )

    def file_versions(
        self, paths: frozenset[PurePosixPath] | None = None
    ) -> tuple[FileVersions, ...]:
        """
        :param paths: The head paths of the files to read, every changed file when
            ``None``.
        :return: Those files the range changes, with their texts read unless binary.
        """
        return tuple(
            FileVersions(**asdict(change))
            if change.is_binary
            else FileVersions(
                **asdict(change),
                base_text=self.git.file_at(
                    self.base_commit, change.previous_path or change.path
                ),
                head_text=self.git.file_at(self.head_commit, change.path),
            )
            for change in self.file_changes()
            if paths is None or change.path in paths
        )
