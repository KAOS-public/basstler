"""
The base every code rule checker extends, and the violations checkers report.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from typing import override

from basstler.class_property import classproperty
from basstler.code_rules.file_change import ChangedBlock, FileChange
from basstler.git_configuration import GitCommandSetting
from basstler.git_option import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.revision import Revision
from basstler.git_subcommand import GitSubcommand
from basstler.locations import WorkspaceLocation
from basstler.python_source_file import PythonSourceFile
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    RegularExpression,
    Separator,
    Wildcard,
)

# %% violations


@dataclass(frozen=True, kw_only=True)
class CodeRuleViolation:
    """
    One place in a source file that breaks a rule.
    """

    path: Path
    """
    The file breaking the rule.
    """

    first_line: int
    """
    The first line of the offending code, counting from one.
    """

    last_line: int
    """
    The last line of the offending code, counting from one.
    """

    description: str
    """
    What is wrong and how to fix it, as one sentence fragment.
    """

    cause_lines: frozenset[int] = frozenset()
    """
    The lines outside the offending code that make it break the rule.
    """

    def touches(self, *, lines: set[int]) -> bool:
        """
        :param lines: Line numbers in the file.
        :return: Whether any of them falls within the offending code or causes it.
        """
        return not self.cause_lines.isdisjoint(lines) or any(
            self.first_line <= line <= self.last_line for line in lines
        )

    def is_caused_by(self, *, change: FileChange) -> bool:
        """
        :param change: A change of the file breaking the rule.
        :return: Whether the change has to answer for the violation.
        """
        return self.touches(lines=change.lines)

    def render(self) -> str:
        """
        :return: The violation as it is printed.
        """
        return f"{self.path}:{self.first_line}: {self.description}"


# %% checkers


class CheckedFile(StrEnum):
    """
    A kind of file a checker reads, as the pattern its path matches.
    """

    PYTHON_SOURCE = "*.py"
    """
    A Python source file.
    """

    DISTRIBUTION_METADATA = WorkspaceLocation.METADATA.name
    """
    The ``pyproject.toml`` of a distribution or of the workspace.
    """


@dataclass(frozen=True, kw_only=True)
class CodeRuleChecker(ABC):
    """
    Finds the code that breaks one agent rule, the rule that names this checker.
    """

    @classproperty
    def checked_file(cls) -> CheckedFile:
        """
        The kind of file the checker reads.
        """
        return CheckedFile.PYTHON_SOURCE

    @classproperty
    def required_texts(cls) -> tuple[str, ...]:
        """
        Texts one of which every file that breaks the rule holds, in its source or in
        what one of its strings evaluates to; empty where no text tells.
        """
        return ()

    def may_be_broken_in(self, *, source_file: PythonSourceFile) -> bool:
        """
        :param source_file: A Python source file.
        :return: Whether the file can break the rule, as :attr:`required_texts` tells.
        :raises SyntaxError: If the file is not valid Python and its source holds none
            of the texts.
        """
        return (
            not self.required_texts
            or self.holds_required_text(written=source_file.read())
            or any(
                self.holds_required_text(written=string)
                for string in source_file.evaluated_strings()
            )
        )

    def holds_required_text(self, *, written: str) -> bool:
        """
        :param written: The source of a file, or the text of one of its strings.
        :return: Whether it holds one of the :attr:`required_texts`.
        """
        return any(text in written for text in self.required_texts)

    @abstractmethod
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        """
        :param path: A file of the kind :attr:`checked_file` names.
        :return: Every place in it that breaks the rule.
        """


# %% the change a check is restricted to


class DiffHeaderGroup(StrEnum):
    """
    The parts of a diff header read back from its match.
    """

    CHANGED_FILE = "changed_file"
    """
    The path of a file the change touches, after the change.
    """

    FIRST_LINE = "first_line"
    """
    The first line of a changed block, after the change.
    """

    LINE_COUNT = "line_count"
    """
    How many lines the changed block has after the change, absent for one line.
    """

    REMOVED_LINE_COUNT = "removed_line_count"
    """
    How many lines the changed block had before the change, absent for one line.
    """


@dataclass(frozen=True, kw_only=True)
class ChangedLines(ABC):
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

    def find_changed_lines(self, *, path: Path) -> set[int]:
        """
        :param path: A file in the repository.
        :return: The line numbers, in the changed file, that the change adds or alters;
            none for a file the change only moves.
        """
        return self.find_change(path=path).lines

    def find_change(self, *, path: Path) -> FileChange:
        """
        :param path: A file in the repository.
        :return: What the change does to it, which is nothing for a file it leaves alone.
        """
        return self.changes_by_file.get(path.resolve(), FileChange())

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
            "diff --git a/",
            Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK.one_or_more(),
            " b/",
            Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK.one_or_more().captured_as(
                group=DiffHeaderGroup.CHANGED_FILE
            ),
            Anchor.LINE_END,
        )
        return RegularExpression.either(file_header, cls.block_header()).compiled()

    @classmethod
    def block_header(cls) -> RegularExpression:
        """
        :return: A changed block's header, naming its lines before and after the change.
        """
        return RegularExpression.sequence(
            Anchor.LINE_START,
            "@@ -",
            CharacterClass.DIGIT.one_or_more(),
            cls.line_count(group=DiffHeaderGroup.REMOVED_LINE_COUNT),
            " +",
            CharacterClass.DIGIT.one_or_more().captured_as(
                group=DiffHeaderGroup.FIRST_LINE
            ),
            cls.line_count(group=DiffHeaderGroup.LINE_COUNT),
            " @@",
        )

    @staticmethod
    def line_count(*, group: DiffHeaderGroup) -> RegularExpression:
        """
        :param group: What the count is captured as.
        :return: How many lines a block's header gives it, which it leaves out for one.
        """
        return RegularExpression.sequence(
            Separator.COMMA, CharacterClass.DIGIT.one_or_more().captured_as(group=group)
        ).optional()

    @property
    def files(self) -> list[Path]:
        """
        The files the change adds, alters or moves, without those it deletes.
        """
        return [path for path in self.lines_by_file if path.is_file()]

    @cached_property
    def lines_by_file(self) -> dict[Path, set[int]]:
        """
        :return: The lines the change adds or alters, by the changed file they are in,
            with moves detected so a moved file keeps its committed lines.
        """
        return {path: change.lines for path, change in self.changes_by_file.items()}

    @cached_property
    def changes_by_file(self) -> dict[Path, FileChange]:
        """
        What the change does to each file it adds, alters, moves or deletes.
        """
        blocks_by_file: dict[Path, list[ChangedBlock]] = {}
        blocks: list[ChangedBlock] = []
        for match in self.diff_header.finditer(self.read_diff()):
            changed_file = match[DiffHeaderGroup.CHANGED_FILE]
            if changed_file is None:
                blocks.append(self.changed_block(header=match))
                continue
            path = (self.git.working_directory / changed_file).resolve()
            blocks = blocks_by_file.setdefault(path, [])
        return {
            path: FileChange(blocks=tuple(file_blocks))
            for path, file_blocks in blocks_by_file.items()
        }

    @staticmethod
    def changed_block(*, header: re.Match[str]) -> ChangedBlock:
        """
        :param header: The match of a changed block's header.
        :return: The block.
        """
        return ChangedBlock(
            first_line=int(header[DiffHeaderGroup.FIRST_LINE]),
            added_line_count=int(header[DiffHeaderGroup.LINE_COUNT] or 1),
            removed_line_count=int(header[DiffHeaderGroup.REMOVED_LINE_COUNT] or 1),
        )

    def read_diff(self) -> str:
        """
        :return: What git prints for the change, the same whatever a person's settings.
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


@dataclass(frozen=True, kw_only=True)
class StagedLines(ChangedLines):
    """
    The lines a commit being prepared adds or alters.
    """

    @property
    @override
    def compared_version(self) -> str:
        return GitOption.STAGED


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


# %% checking files


@dataclass(frozen=True, kw_only=True)
class CheckerSuite:
    """
    Runs a set of checkers over a set of files.
    """

    checkers: tuple[CodeRuleChecker, ...]
    """
    The checkers to run.
    """

    changed_lines: ChangedLines | None = None
    """
    The change whose code alone is checked, ``None`` to check all of it.
    """

    def checkers_reading(self, *, path: Path) -> list[CodeRuleChecker]:
        """
        :param path: A file.
        :return: The checkers reading its kind.
        """
        return [
            checker for checker in self.checkers if path.match(checker.checked_file)
        ]

    def has_lines_to_check(self, *, paths: Sequence[Path]) -> bool:
        """
        :param paths: The files to check.
        :return: Whether any of them holds a line a checker looks at.
        """
        return any(
            self.checkers_reading(path=path)
            and (
                self.changed_lines is None
                or self.changed_lines.find_changed_lines(path=path)
            )
            for path in paths
        )

    def violations(self, *, paths: Sequence[Path]) -> list[CodeRuleViolation]:
        """
        :param paths: The files to check, each by the checkers reading its kind.
        :return: Their violations, file by file, top to bottom.
        """
        violations: list[CodeRuleViolation] = []
        for path in paths:
            change = (
                None
                if self.changed_lines is None
                else self.changed_lines.find_change(path=path)
            )
            found = [
                violation
                for checker in self.checkers_reading(path=path)
                for violation in checker.violations(path=path)
                if change is None or violation.is_caused_by(change=change)
            ]
            violations.extend(sorted(found, key=lambda violation: violation.first_line))
        return violations
