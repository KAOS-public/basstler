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

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.locations import WorkspaceLocation
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    RegularExpression,
    Separator,
    Wildcard,
)
from basstler.git.command_options import GitOption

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

    def touches(self, *, lines: set[int]) -> bool:
        """
        :param lines: Line numbers in the file.
        :return: Whether any of them falls within the offending code.
        """
        return any(self.first_line <= line <= self.last_line for line in lines)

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
        Texts one of which is written in every file that breaks the rule; empty where
        no text tells.
        """
        return ()

    def may_be_broken_in(self, *, source: str) -> bool:
        """
        :param source: The text of a file.
        :return: Whether the file can break the rule, as :attr:`required_texts` tells.
        """
        return not self.required_texts or any(
            text in source for text in self.required_texts
        )

    @abstractmethod
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        """
        :param path: A file of the kind :attr:`checked_file` names.
        :return: Every place in it that breaks the rule.
        """


# %% the change checked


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


@dataclass(frozen=True, kw_only=True)
class ChangedLines(ABC):
    """
    The lines a change adds or changes, in the files as it leaves them.
    """

    git: GitCommandRunner
    """
    The repository the change is made in.
    """

    @property
    @abstractmethod
    def compared_with(self) -> tuple[str, ...]:
        """
        The arguments naming what ``git diff`` compares for this change.
        """

    def find_changed_lines(self, *, path: Path) -> set[int]:
        """
        :param path: A file in the repository.
        :return: The line numbers, in the changed file, that the change adds or
            changes; none for a file the change only moves.
        """
        return self.lines_by_file.get(path.resolve(), set())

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

    @property
    def files(self) -> list[Path]:
        """
        The files the change adds, changes or moves, without those it deletes.
        """
        return [path for path in self.lines_by_file if path.is_file()]

    @cached_property
    def lines_by_file(self) -> dict[Path, set[int]]:
        """
        :return: The lines the change adds or changes, by the changed file they are
            in, with moves detected so a moved file keeps its committed lines.
        """
        diff = self.git.run(
            "diff",
            GitOption.FIND_RENAMES,
            GitOption.NO_CONTEXT,
            GitOption.NO_COLOR,
            GitOption.RELATIVE,
            *self.compared_with,
        )
        lines_by_file: dict[Path, set[int]] = {}
        lines: set[int] = set()
        for match in self.diff_header.finditer(diff):
            changed_file = match[DiffHeaderGroup.CHANGED_FILE]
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
    The lines a commit being prepared adds or changes.
    """

    @property
    def compared_with(self) -> tuple[str, ...]:
        return (GitOption.STAGED,)


@dataclass(frozen=True, kw_only=True)
class LinesSinceCommit(ChangedLines):
    """
    The lines the checked out files add or change since they left another commit.
    """

    commit: str
    """
    The commit or branch compared with, from where the checked out commit left it.
    """

    @property
    def compared_with(self) -> tuple[str, ...]:
        return GitOption.MERGE_BASE, self.commit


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
            changed = (
                None
                if self.changed_lines is None
                else self.changed_lines.find_changed_lines(path=path)
            )
            found = [
                violation
                for checker in self.checkers_reading(path=path)
                for violation in checker.violations(path=path)
                if changed is None or violation.touches(lines=changed)
            ]
            violations.extend(sorted(found, key=lambda violation: violation.first_line))
        return violations
