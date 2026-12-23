"""
A whole row of parts: every changed file as each part leaves it, written as one git
commit a part.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from itertools import pairwise
from pathlib import Path

from cut_description import CutDescription, OpenPart, Part, PlacementKind
from exceptions import UndescribedPullRequestBelow
from file_cut import FileCut, UnitChange

NO_FILE_MODE = "000000"
"""
The mode git gives a file one side of a comparison lacks.
"""

TEST_DATA = "test_support/basstler_testing/dataset/"
"""
Where the files tests read are.
"""

LOCK_FILE = "uv.lock"
"""
The generated list of installed versions.
"""


# %% running git


@dataclass(frozen=True, kw_only=True)
class Checkout:
    """
    A git checkout the row is read from and written to.
    """

    directory: Path
    """
    The checkout.
    """

    def git(
        self, *arguments: str, given: bytes | None = None, index: Path | None = None
    ) -> bytes:
        """
        :param arguments: The arguments of a git command.
        :param given: What the command reads.
        :param index: The index file it works on in place of the checkout's own.
        :return: What it prints.
        """
        return subprocess.run(
            ["git", *arguments],
            cwd=self.directory,
            input=given,
            env=os.environ
            if index is None
            else {**os.environ, "GIT_INDEX_FILE": index.as_posix()},
            stdout=subprocess.PIPE,
            check=True,
        ).stdout

    def line(self, *arguments: str) -> str:
        """
        :param arguments: The arguments of a git command.
        :return: The one line it prints.
        """
        return self.git(*arguments).decode("utf-8").strip()

    def changes(self, *, base: str, head: str) -> tuple[TreeEntry, ...]:
        """
        :param base: The commit or tree before.
        :param head: The commit or tree after.
        :return: What git says of each file that differs.
        """
        listing = self.git("diff-tree", "-r", "-z", "--no-renames", base, head)
        entries = listing.decode("utf-8").split("\0")[:-1]
        return tuple(
            TreeEntry.from_listing(description=description, path=path)
            for description, path in zip(entries[::2], entries[1::2], strict=True)
        )

    def commit_index(self, *, index: Path, parent: str, message: str) -> str:
        """
        :param index: An index file.
        :param parent: The new commit's parent.
        :param message: Its message.
        :return: A new commit holding the index's files.
        """
        tree = self.git("write-tree", index=index).decode("utf-8").strip()
        commit = self.git("commit-tree", tree, "-p", parent, given=message.encode())
        return commit.decode("utf-8").strip()


@dataclass(frozen=True, kw_only=True)
class TreeEntry:
    """
    A file two trees hold differently.
    """

    path: str
    """
    The file.
    """

    base_mode: str
    """
    Its mode in the tree before.
    """

    head_mode: str
    """
    Its mode in the tree after.
    """

    head_blob: str
    """
    The name git gives its content in the tree after.
    """

    @classmethod
    def from_listing(cls, *, description: str, path: str) -> TreeEntry:
        """
        :param description: What ``git diff-tree`` says of the file.
        :param path: The file.
        :return: The entry.
        """
        base_mode, head_mode, _, head_blob, _ = description.removeprefix(":").split()
        return cls(
            path=path, base_mode=base_mode, head_mode=head_mode, head_blob=head_blob
        )

    @property
    def index_line(self) -> bytes:
        """
        The line telling git's index to hold the file as the tree after does.
        """
        return f"{self.head_mode} {self.head_blob}\t{self.path}\n".encode()


class FileKind(StrEnum):
    """
    What a changed file is, for counting its lines.
    """

    CODE = "code"
    """
    Source, templates and configuration.
    """

    TEST = "tests"
    """
    Tests and their helpers.
    """

    DATA = "test data"
    """
    Files the tests read, and the generated lock file.
    """

    @classmethod
    def from_path(cls, *, path: str) -> FileKind:
        """
        :param path: A changed file.
        :return: What it is.
        """
        if path.startswith(TEST_DATA) or path == LOCK_FILE:
            return cls.DATA
        if "/tests/" in path or path.startswith("test_support/"):
            return cls.TEST
        return cls.CODE


@dataclass(frozen=True, kw_only=True)
class ChangedFile:
    """
    A file as each part of the row leaves it.
    """

    cut: FileCut
    """
    The file with the part each of its units goes into.
    """

    mode: str
    """
    Its mode in git.
    """


# %% the row


@dataclass(frozen=True, kw_only=True)
class Row:
    """
    The change between two commits, cut into parts.
    """

    checkout: Checkout
    """
    The checkout holding both commits.
    """

    description: CutDescription
    """
    The description of the cut.
    """

    base: str
    """
    The commit or tree the row starts from.
    """

    head: str
    """
    The commit or tree it ends at.
    """

    below: tuple[str, ...] = ()
    """
    The heads of the open pull requests the row stands on, each on the one before.
    """

    @cached_property
    def trees_below(self) -> tuple[str, ...]:
        """
        The base, then the base with each pull request below merged in.
        """
        return (
            self.base,
            *(
                self.checkout.line("merge-tree", "--write-tree", self.base, head)
                for head in self.below
            ),
        )

    @property
    def start(self) -> str:
        """
        The commit or tree the cut starts from.
        """
        return self.trees_below[-1]

    @property
    def parts(self) -> tuple[Part, ...]:
        """
        Every part that gets a commit, in order.
        """
        if len(self.below) > len(self.description.below):
            raise UndescribedPullRequestBelow(
                commits=self.below,
                described=tuple(part.source for part in self.description.below),
            )
        return self.description.parts_on(open_count=len(self.below))

    @cached_property
    def files(self) -> tuple[ChangedFile, ...]:
        """
        Every changed file.
        """
        return tuple(
            self.changed_file(entry=entry)
            for entry in self.checkout.changes(base=self.start, head=self.head)
        )

    def changed_file(self, *, entry: TreeEntry) -> ChangedFile:
        """
        :param entry: What git says of the file.
        :return: The file.
        """
        is_new = entry.base_mode == NO_FILE_MODE
        is_gone = entry.head_mode == NO_FILE_MODE
        return ChangedFile(
            cut=FileCut(
                path=entry.path,
                base_text=None
                if is_new
                else self.text(commit=self.start, path=entry.path),
                head_text=None
                if is_gone
                else self.text(commit=self.head, path=entry.path),
                description=self.description,
            ),
            mode=entry.base_mode if is_gone else entry.head_mode,
        )

    def text(self, *, commit: str, path: str) -> str:
        """
        :param commit: A commit or tree.
        :param path: A file it holds.
        :return: The file's content.
        """
        return self.checkout.git("show", f"{commit}:{path}").decode("utf-8")

    def formatted(self, *, text: str, path: str) -> str:
        """
        :param text: A module put together from pieces.
        :param path: Where it is.
        :return: It as ``ruff format`` writes it.
        """
        return subprocess.run(
            [
                (Path(sys.executable).parent / "ruff").as_posix(),
                "format",
                "--stdin-filename",
                path,
                "-",
            ],
            cwd=self.checkout.directory,
            input=text.encode("utf-8"),
            stdout=subprocess.PIPE,
            check=True,
        ).stdout.decode("utf-8")

    def text_after(self, *, file: ChangedFile, part: int) -> str | None:
        """
        :param file: A changed file.
        :param part: A part's position in the row.
        :return: The file once that part is in, ``None`` when it does not exist then.
        """
        text = file.cut.text_after(part=part)
        if text is None or part >= file.cut.last_part or not file.cut.is_python:
            return text
        return self.formatted(text=text, path=file.cut.path)

    def written(self, *, parent: str) -> Iterator[str]:
        """
        Write one commit a part.

        :param parent: The commit the row stands on, whose files the row changes hold
            what they hold in :attr:`base`.
        :return: Each part's commit, in order.
        """
        with tempfile.TemporaryDirectory() as directory:
            index = Path(directory) / "index"
            self.checkout.git("read-tree", parent, index=index)
            for part, entries in zip(self.parts, self.index_entries(), strict=True):
                self.checkout.git(
                    "update-index", "--add", "--index-info", given=entries, index=index
                )
                parent = self.checkout.commit_index(
                    index=index, parent=parent, message=self.message(part=part)
                )
                yield parent

    def index_entries(self) -> Iterator[bytes]:
        """
        :return: For each part, the lines telling git's index what its files are.
        """
        for before, after in pairwise(self.trees_below):
            changes = self.checkout.changes(base=before, head=after)
            yield b"".join(entry.index_line for entry in changes)
        for position in range(len(self.description.parts)):
            yield b"".join(
                self.index_entry(file=file, part=position) for file in self.files
            )

    def index_entry(self, *, file: ChangedFile, part: int) -> bytes:
        """
        :param file: A changed file.
        :param part: A part's position in the row.
        :return: The line telling git what the file is once that part is in.
        """
        text = self.text_after(file=file, part=part)
        if text is None:
            return f"{NO_FILE_MODE} {'0' * 40}\t{file.cut.path}\n".encode()
        blob = (
            self.checkout.git(
                "hash-object", "-w", "--stdin", given=text.encode("utf-8")
            )
            .decode()
            .strip()
        )
        return f"{file.mode} {blob}\t{file.cut.path}\n".encode()

    def message(self, *, part: Part) -> str:
        """
        :param part: A part.
        :return: Its commit's message.
        """
        name = self.checkout.line("config", "user.name")
        address = self.checkout.line("config", "user.email")
        source = part.source if isinstance(part, OpenPart) else self.description.source
        return (
            f"{part.title}\n\n{part.reason.strip()}\n\n"
            f"Part {self.parts.index(part) + 1} of {len(self.parts)}. The code comes from "
            f"{source}, unchanged\napart from stand-ins for what later "
            f"parts bring.\n\nMade with AI assistance\n\nSigned-off-by: {name} <{address}>\n"
        )

    # %%% what no longer fits

    def lines_by_kind(self) -> Counter[PlacementKind]:
        """
        :return: How many changed lines the description names in each way.
        """
        return sum((file.cut.lines_by_kind() for file in self.files), Counter())

    def misfits(self) -> Iterator[str]:
        """
        :return: What a person has to look at: each unit no entry names, each entry
            whose text is gone, and each place holding nothing changed.
        """
        used: set[str] = set()
        for file in self.files:
            path = file.cut.path
            for unit in file.cut.unit_changes:
                used |= self.places_of(path=path, unit=unit)
                if unit.base == unit.head:
                    continue
                for entry in unit.missing_entries:
                    yield f"text gone: {path}::{unit.name} {entry.first!r} {entry.last!r}"
                if (
                    unit.placement.kind == PlacementKind.NOWHERE
                    and unit.kind != PlacementKind.BY_USE
                ):
                    yield (
                        f"not placed: {path}::{unit.name} "
                        f"({unit.changed_line_count} lines)"
                    )
        for part in self.description.parts:
            for place in (
                *part.places,
                *(f"{lines.path}::{lines.definition}" for lines in part.lines),
            ):
                if "*" not in place and place not in used:
                    yield f"nothing there: {place} of {part.name}"

    @staticmethod
    def places_of(*, path: str, unit: UnitChange) -> set[str]:
        """
        :param path: A changed file.
        :param unit: One of its units.
        :return: Every way a description may name the unit.
        """
        names = unit.name.split(".")
        return {path, f"{path}::{unit.name}"} | {
            f"{path}::{'.'.join(names[:length])}" for length in range(1, len(names))
        }


# %% the size of a commit


@dataclass(frozen=True, kw_only=True)
class CommitSize:
    """
    How many lines a commit changes.
    """

    added: Counter[FileKind]
    """
    The lines it adds, by what the file is.
    """

    removed: Counter[FileKind]
    """
    The lines it removes, by what the file is.
    """

    paths: tuple[str, ...]
    """
    The files it changes.
    """

    @classmethod
    def between(cls, *, checkout: Checkout, base: str, head: str) -> CommitSize:
        """
        :param checkout: The checkout holding both commits.
        :param base: The commit or tree before.
        :param head: The commit or tree after.
        :return: The size of the change between them.
        """
        added: Counter[FileKind] = Counter()
        removed: Counter[FileKind] = Counter()
        paths: list[str] = []
        listing = checkout.git("diff", "--numstat", "--no-renames", base, head)
        for line in listing.decode("utf-8").splitlines():
            more, less, path = line.split("\t")
            kind = FileKind.from_path(path=path)
            added[kind] += int(more)
            removed[kind] += int(less)
            paths.append(path)
        return cls(added=added, removed=removed, paths=tuple(paths))

    @property
    def read_lines(self) -> int:
        """
        The changed lines without test data.
        """
        return self.changed(kind=FileKind.CODE) + self.changed(kind=FileKind.TEST)

    def changed(self, *, kind: FileKind) -> int:
        """
        :param kind: What a file is.
        :return: The lines added to and removed from files of that kind.
        """
        return self.added[kind] + self.removed[kind]
