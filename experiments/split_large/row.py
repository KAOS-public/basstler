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
from pathlib import Path

from cut_description import CutDescription, Part, PlacementKind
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

    @cached_property
    def files(self) -> tuple[ChangedFile, ...]:
        """
        Every changed file.
        """
        listing = self.checkout.git(
            "diff-tree", "-r", "-z", "--no-renames", self.base, self.head
        ).decode("utf-8")
        entries = listing.split("\0")[:-1]
        return tuple(
            self.changed_file(modes=modes, path=path)
            for modes, path in zip(entries[::2], entries[1::2], strict=True)
        )

    def changed_file(self, *, modes: str, path: str) -> ChangedFile:
        """
        :param modes: What git says of the file's two versions.
        :param path: The file.
        :return: The file.
        """
        base_mode, head_mode = modes.removeprefix(":").split()[:2]
        return ChangedFile(
            cut=FileCut(
                path=path,
                base_text=None
                if base_mode == NO_FILE_MODE
                else self.text(commit=self.base, path=path),
                head_text=None
                if head_mode == NO_FILE_MODE
                else self.text(commit=self.head, path=path),
                description=self.description,
            ),
            mode=base_mode if head_mode == NO_FILE_MODE else head_mode,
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
            for position, part in enumerate(self.description.parts):
                entries = b"".join(
                    self.index_entry(file=file, part=position) for file in self.files
                )
                self.checkout.git(
                    "update-index", "--add", "--index-info", given=entries, index=index
                )
                tree = self.checkout.git("write-tree", index=index).decode().strip()
                parent = (
                    self.checkout.git(
                        "commit-tree",
                        tree,
                        "-p",
                        parent,
                        given=self.message(part=part, position=position).encode(),
                    )
                    .decode()
                    .strip()
                )
                yield parent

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

    def message(self, *, part: Part, position: int) -> str:
        """
        :param part: A part.
        :param position: Its position in the row.
        :return: Its commit's message.
        """
        name = self.checkout.line("config", "user.name")
        address = self.checkout.line("config", "user.email")
        return (
            f"{part.title}\n\n{part.reason.strip()}\n\n"
            f"Part {position + 1} of {len(self.description.parts)}. The code comes from "
            f"{self.description.source}, unchanged\napart from stand-ins for what later "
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
        return sum(
            self.added[kind] + self.removed[kind]
            for kind in (FileKind.CODE, FileKind.TEST)
        )
