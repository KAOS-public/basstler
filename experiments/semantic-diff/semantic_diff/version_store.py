"""
Versions of the changed files kept as git trees, so that git itself says what differs
between two of them.
"""

from __future__ import annotations

import tempfile
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import Self

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner, GitOutputMarker
from basstler.text_file import UTF_8

# %% what git prints


class StoreOption(StrEnum):
    """
    Options of git that only this store uses.
    """

    BINARY = "--binary"
    """
    Print or read files that are no text whole.
    """

    FULL_OBJECT_NAMES = "--full-index"
    """
    Name the compared files' contents in full.
    """

    ENTRIES_FROM_INPUT = "--index-info"
    """
    Read the paths and names of the files to list from the standard input.
    """

    ANY_WHITE_SPACE = "--whitespace=nowarn"
    """
    Apply lines that end in white space without a remark.
    """


RENAMED = "R"
"""
The letter ``git diff`` lists a renamed file with.
"""


class LineMark(StrEnum):
    """
    What a line of a patch begins with.
    """

    REMOVED = "-"
    """
    The line is only in the version before.
    """

    ADDED = "+"
    """
    The line is only in the version after.
    """


@dataclass(frozen=True)
class ChangedLine:
    """
    A line only one of two versions has.
    """

    path: PurePosixPath
    """
    The path of its file in the version that has it.
    """

    number: int
    """
    Its number in that file, counted from one.
    """

    mark: LineMark
    """
    Which version has it.
    """

    text: str
    """
    The line without its line break, bytes that are no UTF-8 replaced.
    """

    @property
    def is_blank(self) -> bool:
        """
        Whether it holds only white space.
        """
        return not self.text.strip()


@dataclass(frozen=True)
class LineDiff:
    """
    What ``git diff`` shows between two versions.
    """

    lines: tuple[ChangedLine, ...]
    """
    Every removed and added line.
    """

    hunk_count: int
    """
    How many hunks it shows them in.
    """

    @cached_property
    def written_lines(self) -> tuple[ChangedLine, ...]:
        """
        The lines holding more than white space.
        """
        return tuple(line for line in self.lines if not line.is_blank)

    @cached_property
    def character_count(self) -> int:
        """
        The characters of :attr:`written_lines`, without indentation.
        """
        return sum(len(line.text.strip()) for line in self.written_lines)


@dataclass
class PatchReader:
    """
    Reads the lines and hunks out of a patch.
    """

    lines: list[ChangedLine]
    """
    The changed lines read so far.
    """

    hunk_count: int = 0
    """
    The hunks read so far.
    """

    @classmethod
    def diff_in(
        cls, patch: bytes, paths: list[tuple[PurePosixPath, PurePosixPath]]
    ) -> LineDiff:
        """
        :param patch: What ``git diff`` printed.
        :param paths: The path of each of its files before and after, in its order.
        :return: Its lines and hunks.
        """
        reader = cls([])
        files = iter(paths)
        before, after = PurePosixPath(), PurePosixPath()
        pending = iter(patch.split(b"\n"))
        for line in pending:
            if line.startswith(GitOutputMarker.FILE_HEADER.encode()):
                before, after = next(files)
            elif line.startswith(GitOutputMarker.HUNK_HEADER.encode()):
                reader.hunk_count += 1
                _, removed, added, *_ = line.decode(UTF_8, "replace").split(" ")
                numbers = {
                    LineMark.REMOVED: (before, *cls.run_of(removed)),
                    LineMark.ADDED: (after, *cls.run_of(added)),
                }
                reader.read_hunk(pending, numbers)
        return LineDiff(tuple(reader.lines), reader.hunk_count)

    @staticmethod
    def run_of(written: str) -> tuple[int, int]:
        """
        :param written: One side of a hunk header, such as ``-12,3``.
        :return: The number of its first line and how many lines it has.
        """
        first, _, count = written[1:].partition(",")
        return int(first), int(count or 1)

    def read_hunk(
        self,
        pending: Iterator[bytes],
        numbers: dict[LineMark, tuple[PurePosixPath, int, int]],
    ) -> None:
        """
        Read the lines of one hunk.

        :param pending: The lines of the patch after the hunk's header.
        :param numbers: The path, first line and line count of each side.
        """
        next_number = {mark: first for mark, (_, first, _) in numbers.items()}
        left = {mark: count for mark, (_, _, count) in numbers.items()}
        while any(left.values()):
            line = next(pending).decode(UTF_8, "replace")
            if line.startswith(GitOutputMarker.NO_FINAL_LINE_BREAK):
                continue
            marks = [mark for mark in LineMark if line.startswith(mark)]
            for mark in marks:
                path = numbers[mark][0]
                self.lines.append(ChangedLine(path, next_number[mark], mark, line[1:]))
            for mark in marks or LineMark:
                next_number[mark] += 1
                left[mark] -= 1


# %% the store


@dataclass(frozen=True)
class VersionStore:
    """
    An empty git repository taking in versions of some files.
    """

    git: GitCommandRunner
    """
    The repository.
    """

    @classmethod
    def created_in(cls, directory: Path) -> Self:
        """
        :param directory: An empty directory.
        :return: A new store in it.
        """
        git = GitCommandRunner(directory)
        git.run("init", GitOption.QUIET)
        return cls(git)

    @cached_property
    def object_names(self) -> dict[bytes, str]:
        """
        The name git gave each content stored so far.
        """
        return {}

    def object_name(self, content: bytes) -> str:
        """
        :param content: The content of a file.
        :return: The name git stores it under.
        """
        if content not in self.object_names:
            with tempfile.NamedTemporaryFile() as scratch:
                scratch.write(content)
                scratch.flush()
                self.object_names[content] = self.git.run(
                    "hash-object", GitOption.WRITE_OBJECT, scratch.name
                )
        return self.object_names[content]

    def tree(self, files: Mapping[PurePosixPath, bytes]) -> str:
        """
        :param files: The content of every file of a version.
        :return: The name of the tree holding exactly them.
        """
        entries = "".join(
            f"100644 {self.object_name(content)}\t{path}{GitOutputMarker.PATH_TERMINATOR}"
            for path, content in files.items()
        )
        self.git.run("read-tree", GitOption.EMPTY_INDEX)
        self.git.printed_bytes(
            "update-index",
            GitOption.NUL_TERMINATED,
            StoreOption.ENTRIES_FROM_INPUT,
            standard_input=entries,
        )
        return self.git.run("write-tree")

    def patch(self, before: str, after: str) -> bytes:
        """
        :param before: The name of a tree.
        :param after: The name of another tree.
        :return: What leads from the one to the other, for :meth:`patched`.
        """
        return self.git.printed_bytes(
            "diff",
            GitOption.FIND_RENAMES,
            GitOption.NO_COLOR,
            GitOption.NO_EXTERNAL_DIFF,
            GitOption.DEFAULT_DIFF_ALGORITHM,
            StoreOption.BINARY,
            StoreOption.FULL_OBJECT_NAMES,
            before,
            after,
        )

    def diff(self, before: str, after: str) -> LineDiff:
        """
        :param before: The name of a tree.
        :param after: The name of another tree.
        :return: The lines that differ, as ``git diff --find-renames`` shows them.
        """
        listed = iter(
            self.git.printed_bytes(
                "diff",
                GitOption.FIND_RENAMES,
                GitOption.NAME_STATUS,
                GitOption.NUL_TERMINATED,
                before,
                after,
            )
            .decode(UTF_8)
            .split(GitOutputMarker.PATH_TERMINATOR)[:-1]
        )
        paths = []
        for status in listed:
            path = PurePosixPath(next(listed))
            is_rename = status.startswith(RENAMED)
            paths.append((path, PurePosixPath(next(listed)) if is_rename else path))
        return PatchReader.diff_in(self.patch(before, after), paths)

    def patched(self, tree: str, patch: bytes) -> str:
        """
        :param tree: The name of a tree.
        :param patch: What :meth:`patch` gave.
        :return: The name of the tree the patch leads to.
        """
        self.git.run("read-tree", tree)
        if patch:
            with tempfile.NamedTemporaryFile() as scratch:
                scratch.write(patch)
                scratch.flush()
                self.git.run(
                    "apply", GitOption.STAGED, StoreOption.ANY_WHITE_SPACE, scratch.name
                )
        return self.git.run("write-tree")
