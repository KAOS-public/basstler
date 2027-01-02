"""
The lines a change touches, which a check is restricted to.
"""

from __future__ import annotations

import re
from abc import abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from itertools import islice
from pathlib import Path
from typing import override

from basstler.class_property import classproperty
from basstler.code_rules.checker import CheckedFile, CodeChange
from basstler.code_rules.exceptions import ChangedFilesNotMatched
from basstler.code_rules.moved_definition import ComparedSource, SourceVersion
from basstler.git_configuration import GitCommandSetting
from basstler.git_option import GitOption
from basstler.git.commands import GitCommandRunner, GitOutputMarker
from basstler.git.revision import Revision, UnresolvedRevision
from basstler.git_subcommand import GitSubcommand
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    RegularExpression,
    Separator,
)
from basstler.text_file import UTF_8

# %% reading a change


class BlockHeaderGroup(StrEnum):
    """
    The parts of a changed block's header read back from its match.
    """

    FIRST_LINE = "first_line"
    """
    The first line of a changed block, after the change.
    """

    LINE_COUNT = "line_count"
    """
    How many lines the changed block has after the change, absent for one line.
    """

    EARLIER_LINE_COUNT = "earlier_line_count"
    """
    How many lines the changed block had before the change, absent for one line.
    """


class ChangeStatus(StrEnum):
    """
    The letters of the kinds of change git lists in another way than the rest.
    """

    RENAMED = "R"
    """
    The file has another path, and both are listed.
    """

    TYPE_CHANGED = "T"
    """
    A file became a link or the other way round, shown as a deleted and an added file.
    """

    UNMERGED = "U"
    """
    The file is in conflict, so that no lines of it are shown.
    """


@dataclass(frozen=True, kw_only=True)
class ListedFile:
    """
    A file a change touches, as git lists it.
    """

    status: str
    """
    The letter of the kind of change, one of :class:`ChangeStatus` or another.
    """

    earlier_path: str
    """
    Its path before the change; the new path of an added file.
    """

    path: str
    """
    Its path after the change; the earlier path of a deleted file.
    """

    @classmethod
    def read_all(cls, *, listing: str) -> Iterator[ListedFile]:
        """
        :param listing: What git lists under :attr:`GitOption.RAW` and
            :attr:`GitOption.NUL_TERMINATED`.
        :return: The files, in the order git lists them.
        """
        fields = iter(listing.split(GitOutputMarker.PATH_TERMINATOR))
        for description in fields:
            status = description.rpartition(" ")[2][:1]
            earlier_path = next(fields)
            path = next(fields) if status == ChangeStatus.RENAMED else earlier_path
            yield cls(status=status, earlier_path=earlier_path, path=path)

    @property
    def patch_count(self) -> int:
        """
        How many files' patches git shows for it.
        """
        match self.status:
            case ChangeStatus.UNMERGED:
                return 0
            case ChangeStatus.TYPE_CHANGED:
                return 2
            case _:
                return 1


@dataclass(frozen=True, kw_only=True)
class ChangedBlock:
    """
    Consecutive lines of a file that a change replaces by others.
    """

    lines: range
    """
    The new lines, counting from one.
    """

    earlier_line_count: int
    """
    How many lines they replace.
    """

    @classmethod
    def from_header(cls, *, header: re.Match[str]) -> ChangedBlock:
        """
        :param header: The match of a :attr:`FilePatches.block_header`.
        :return: The block it describes.
        """
        first_line = int(header[BlockHeaderGroup.FIRST_LINE])
        line_count = int(header[BlockHeaderGroup.LINE_COUNT] or 1)
        return cls(
            lines=range(first_line, first_line + line_count),
            earlier_line_count=int(header[BlockHeaderGroup.EARLIER_LINE_COUNT] or 1),
        )


@dataclass(frozen=True, kw_only=True)
class FilePatches:
    """
    What a change does to one file.
    """

    file: ListedFile
    """
    The file.
    """

    patches: tuple[str, ...]
    """
    The patches git shows for it, without their first line.
    """

    @classproperty
    def block_header(cls) -> re.Pattern[str]:
        """
        A changed block's header in a diff without context lines.

        >>> FilePatches.block_header.match("@@ -3 +7,4 @@")[BlockHeaderGroup.FIRST_LINE]
        '7'
        """
        return RegularExpression.sequence(
            Anchor.LINE_START,
            "@@ -",
            CharacterClass.DIGIT.one_or_more(),
            cls.line_count(group=BlockHeaderGroup.EARLIER_LINE_COUNT),
            " +",
            CharacterClass.DIGIT.one_or_more().captured_as(
                group=BlockHeaderGroup.FIRST_LINE
            ),
            cls.line_count(group=BlockHeaderGroup.LINE_COUNT),
            " @@",
        ).compiled()

    @staticmethod
    def line_count(*, group: BlockHeaderGroup) -> RegularExpression:
        """
        :param group: What the count is captured as.
        :return: How many lines a block's header gives it, which it leaves out for one.
        """
        return RegularExpression.sequence(
            Separator.COMMA, CharacterClass.DIGIT.one_or_more().captured_as(group=group)
        ).optional()

    @cached_property
    def blocks(self) -> tuple[ChangedBlock, ...]:
        """
        The blocks the change replaces, top to bottom.
        """
        return tuple(
            ChangedBlock.from_header(header=header)
            for patch in self.patches
            for header in self.block_header.finditer(patch)
        )

    @property
    def lines(self) -> set[int]:
        """
        The lines the change adds or alters.
        """
        return {line for block in self.blocks for line in block.lines}

    @property
    def line_growth(self) -> int:
        """
        How many more lines the file has after the change, negative for fewer.
        """
        return sum(len(block.lines) - block.earlier_line_count for block in self.blocks)


@dataclass(frozen=True, kw_only=True)
class ChangedLines(CodeChange):
    """
    The lines a change adds or alters in the files of a repository.
    """

    git: GitCommandRunner
    """
    The repository the change is made in.
    """

    @property
    @abstractmethod
    def compared_version(self) -> str:
        """
        The argument of ``git diff`` naming what the change is compared with.
        """

    @property
    @abstractmethod
    def earlier_revision(self) -> Revision:
        """
        The commit holding the files as they were before the change.
        """

    @override
    def find_changed_lines(self, *, path: Path) -> set[int]:
        return self.lines_by_file.get(path.resolve(), set())

    @override
    def find_moved_lines(self, *, path: Path, lines: range) -> frozenset[int]:
        compared_source = self.compared_sources.get(path.resolve())
        if compared_source is None:
            return frozenset()
        return compared_source.find_moved_lines_around(line_numbers=lines)

    @override
    def find_line_growth(self, *, path: Path) -> int:
        patches = self.patches_by_file.get(path.resolve(), [])
        return sum(changed.line_growth for changed in patches)

    @cached_property
    def compared_sources(self) -> dict[Path, ComparedSource]:
        """
        Each Python source file the change touches, by its path after the change.
        """
        earlier_versions = self.earlier_versions
        versions = tuple(
            SourceVersion.from_file(path=path)
            for path in self.files
            if path.match(CheckedFile.PYTHON_SOURCE)
        )
        return {
            version.path: ComparedSource(
                source=version, earlier_versions=earlier_versions, versions=versions
            )
            for version in versions
        }

    @property
    def earlier_versions(self) -> tuple[SourceVersion, ...]:
        """
        The Python source files the change touches, as they were before it.
        """
        earlier_files = {
            f"{self.earlier_revision}:./{earlier_file}": Path(
                self.git.working_directory, earlier_file
            ).resolve()
            for earlier_file in self.earlier_files
            if Path(earlier_file).match(CheckedFile.PYTHON_SOURCE)
        }
        earlier_texts = self.git.existing_object_texts(names=tuple(earlier_files))
        return tuple(
            SourceVersion(path=earlier_files[name], text=text)
            for name, text in earlier_texts.items()
        )

    @property
    def earlier_files(self) -> list[str]:
        """
        The paths, before the change, of the files it touches; the new path of a file it
        adds.
        """
        return [changed.file.earlier_path for changed in self.file_patches]

    @property
    def files(self) -> list[Path]:
        """
        The files the change adds, alters or moves, without those it deletes.
        """
        return [path for path in self.lines_by_file if path.is_file()]

    @cached_property
    def diff(self) -> str:
        """
        What git prints for the change, the same whatever a person's settings: the list
        of the changed files, and after an empty path their patches in the same order.
        """
        printed = self.git.run_for_bytes(
            GitOption.CONFIGURATION,
            GitCommandSetting.ONLY_FILES_THAT_DIFFER,
            GitSubcommand.DIFF,
            GitOption.RAW,
            GitOption.NUL_TERMINATED,
            GitOption.PATCH,
            GitOption.FIND_RENAMES,
            GitOption.NO_CONTEXT,
            GitOption.NO_JOINED_HUNKS,
            GitOption.NO_COLOR,
            GitOption.NO_EXTERNAL_DIFF,
            GitOption.NO_TEXT_CONVERSION,
            GitOption.SUBMODULES_AS_FILES,
            GitOption.RELATIVE,
            self.compared_version,
            GitOption.END_OF_OPTIONS,
        )
        return printed.decode(UTF_8, errors="surrogateescape")

    @classproperty
    def patch_start(cls) -> re.Pattern[str]:
        """
        What the patch of each file begins with.

        >>> len(ChangedLines.patch_start.findall("diff --git a/x b/x\\n+diff --git"))
        1
        """
        return RegularExpression.sequence(Anchor.LINE_START, "diff --git ").compiled()

    @cached_property
    def file_patches(self) -> tuple[FilePatches, ...]:
        """
        The files the change touches, each with its patches, without those in conflict.

        :raises ChangedFilesNotMatched: If git shows other files than it lists.
        """
        if not self.diff:
            return ()
        listing, _, shown = self.diff.partition(GitOutputMarker.PATH_TERMINATOR * 2)
        _, *patches = self.patch_start.split(shown)
        files = [
            file for file in ListedFile.read_all(listing=listing) if file.patch_count
        ]
        expected_count = sum(file.patch_count for file in files)
        if expected_count != len(patches):
            raise ChangedFilesNotMatched(
                expected_count=expected_count, shown_count=len(patches)
            )
        remaining = iter(patches)
        return tuple(
            FilePatches(file=file, patches=tuple(islice(remaining, file.patch_count)))
            for file in files
        )

    @cached_property
    def patches_by_file(self) -> dict[Path, list[FilePatches]]:
        """
        What the change does to each file, by its path after the change, without links:
        the line git shows for one is no line of the file it leads to.
        """
        patches_by_file: dict[Path, list[FilePatches]] = {}
        for changed in self.file_patches:
            path = self.git.working_directory / changed.file.path
            if not path.is_symlink():
                patches_by_file.setdefault(path.resolve(), []).append(changed)
        return patches_by_file

    @cached_property
    def lines_by_file(self) -> dict[Path, set[int]]:
        """
        :return: The lines the change adds or alters, by the changed file they are in,
            with moves detected so a moved file keeps its committed lines.
        """
        return {
            path: {line for changed in patches for line in changed.lines}
            for path, patches in self.patches_by_file.items()
        }


@dataclass(frozen=True, kw_only=True)
class StagedLines(ChangedLines):
    """
    The lines a commit being prepared adds or alters.
    """

    @property
    @override
    def compared_version(self) -> str:
        return GitOption.STAGED

    @property
    @override
    def earlier_revision(self) -> Revision:
        return UnresolvedRevision.head


@dataclass(frozen=True, kw_only=True)
class LinesChangedSince(ChangedLines):
    """
    The lines the working tree adds or alters since a revision, staged or not.
    """

    revision: Revision
    """
    What the working tree is compared with.
    """

    @property
    @override
    def compared_version(self) -> str:
        return str(self.revision)

    @property
    @override
    def earlier_revision(self) -> Revision:
        return self.revision
