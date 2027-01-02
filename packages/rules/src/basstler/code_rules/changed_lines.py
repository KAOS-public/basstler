"""
The lines a change touches, which a check is restricted to.
"""

from __future__ import annotations

import ast
import re
from abc import abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from typing import override

from basstler.class_property import classproperty
from basstler.code_rules.checker import CheckedFile, CodeChange
from basstler.code_rules.moved_definition import ComparedSource, SourceVersion
from basstler.git_configuration import GitCommandSetting
from basstler.git_option import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.revision import Revision, UnresolvedRevision
from basstler.git_subcommand import GitSubcommand
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    CharacterSet,
    RegularExpression,
    Separator,
    Wildcard,
)

# %% reading a change


class DiffHeaderGroup(StrEnum):
    """
    The parts of a diff header read back from its match.
    """

    EARLIER_FILE = "earlier_file"
    """
    The path of a file the change touches, before the change.
    """

    CHANGED_FILE = "changed_file"
    """
    The path of a file the change touches, after the change.
    """

    QUOTED_EARLIER_FILE = "quoted_earlier_file"
    """
    What stands for :attr:`EARLIER_FILE` where git prints it in quotes, with its special
    characters escaped.
    """

    QUOTED_CHANGED_FILE = "quoted_changed_file"
    """
    What stands for :attr:`CHANGED_FILE` where git prints it in quotes.
    """

    FIRST_LINE = "first_line"
    """
    The first line of a changed block, after the change.
    """

    LINE_COUNT = "line_count"
    """
    How many lines the changed block has after the change, absent for one line.
    """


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
        earlier_files = (
            self.path_read_from(
                match=match,
                group=DiffHeaderGroup.EARLIER_FILE,
                quoted_group=DiffHeaderGroup.QUOTED_EARLIER_FILE,
            )
            for match in self.diff_header.finditer(self.diff)
        )
        return [path for path in earlier_files if path is not None]

    @staticmethod
    def path_read_from(
        *, match: re.Match[str], group: DiffHeaderGroup, quoted_group: DiffHeaderGroup
    ) -> str | None:
        """
        :param match: A match of :attr:`diff_header`.
        :param group: The part holding the path as it is.
        :param quoted_group: The part holding it with its special characters escaped.
        :return: The path as the file has it, ``None`` in a changed block's header.
        """
        escaped_path = match[quoted_group]
        if escaped_path is None:
            return match[group]
        # Every escape git writes means the same in a Python string.
        return ast.literal_eval(f'"{escaped_path}"')

    @classproperty
    def diff_header(cls) -> re.Pattern[str]:
        """
        A file's header, or a changed block's, in a diff without context lines.

        >>> pattern = ChangedLines.diff_header
        >>> pattern.match("diff --git a/old.py b/new.py")[DiffHeaderGroup.CHANGED_FILE]
        'new.py'
        >>> ChangedLines.diff_header.match("@@ -3 +7,4 @@")[DiffHeaderGroup.FIRST_LINE]
        '7'
        """
        file_header = RegularExpression.sequence(
            Anchor.LINE_START,
            "diff --git ",
            cls.path_pattern(
                prefix="a/",
                group=DiffHeaderGroup.EARLIER_FILE,
                quoted_group=DiffHeaderGroup.QUOTED_EARLIER_FILE,
            ),
            " ",
            cls.path_pattern(
                prefix="b/",
                group=DiffHeaderGroup.CHANGED_FILE,
                quoted_group=DiffHeaderGroup.QUOTED_CHANGED_FILE,
            ),
            Anchor.LINE_END,
        )
        line_count = RegularExpression.sequence(
            Separator.COMMA,
            CharacterClass.DIGIT.one_or_more().captured_as(
                group=DiffHeaderGroup.LINE_COUNT
            ),
        )
        block_header = RegularExpression.sequence(
            Anchor.LINE_START,
            "@@ -",
            CharacterClass.NON_WHITESPACE.one_or_more(),
            " +",
            CharacterClass.DIGIT.one_or_more().captured_as(
                group=DiffHeaderGroup.FIRST_LINE
            ),
            line_count.optional(),
            " @@",
        )
        return RegularExpression.either(file_header, block_header).compiled()

    @staticmethod
    def path_pattern(
        *, prefix: str, group: DiffHeaderGroup, quoted_group: DiffHeaderGroup
    ) -> RegularExpression:
        """
        :param prefix: What git writes before the path.
        :param group: The part a path written as it is is read back from.
        :param quoted_group: The part a path written in quotes is read back from.
        :return: The pattern of a path in a file's header.
        """
        escaped_character = RegularExpression.sequence(
            "\\", Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK
        )
        quoted_path = RegularExpression.sequence(
            f'"{prefix}',
            RegularExpression.either(
                CharacterSet.any_except('"', "\\"), escaped_character
            )
            .one_or_more()
            .captured_as(group=quoted_group),
            '"',
        )
        path = RegularExpression.sequence(
            prefix,
            Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK.one_or_more().captured_as(
                group=group
            ),
        )
        return RegularExpression.either(quoted_path, path)

    @property
    def files(self) -> list[Path]:
        """
        The files the change adds, alters or moves, without those it deletes.
        """
        return [path for path in self.lines_by_file if path.is_file()]

    @cached_property
    def diff(self) -> str:
        """
        What git prints for the change, the same whatever a person's settings.
        """
        return self.git.run(
            GitOption.CONFIGURATION,
            GitCommandSetting.UNQUOTED_PATHS,
            GitSubcommand.DIFF,
            GitOption.FIND_RENAMES,
            GitOption.NO_CONTEXT,
            GitOption.NO_JOINED_HUNKS,
            GitOption.NO_COLOR,
            GitOption.NO_EXTERNAL_DIFF,
            GitOption.NO_TEXT_CONVERSION,
            GitOption.SOURCE_PREFIX.join_value(value="a/"),
            GitOption.DESTINATION_PREFIX.join_value(value="b/"),
            GitOption.RELATIVE,
            self.compared_version,
            GitOption.END_OF_OPTIONS,
        )

    @cached_property
    def lines_by_file(self) -> dict[Path, set[int]]:
        """
        :return: The lines the change adds or alters, by the changed file they are in,
            with moves detected so a moved file keeps its committed lines.
        """
        lines_by_file: dict[Path, set[int]] = {}
        lines: set[int] = set()
        for match in self.diff_header.finditer(self.diff):
            changed_file = self.path_read_from(
                match=match,
                group=DiffHeaderGroup.CHANGED_FILE,
                quoted_group=DiffHeaderGroup.QUOTED_CHANGED_FILE,
            )
            if changed_file is not None:
                lines = lines_by_file.setdefault(
                    (self.git.working_directory / changed_file).resolve(), set()
                )
                continue
            start = int(match[DiffHeaderGroup.FIRST_LINE])
            line_count = match[DiffHeaderGroup.LINE_COUNT]
            count = 1 if line_count is None else int(line_count)
            lines.update(range(start, start + count))
        return lines_by_file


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
