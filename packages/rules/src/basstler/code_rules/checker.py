"""
The base every code rule checker extends, and the violations checkers report.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from krrood.patterns.interface import Interface

from basstler.class_property import classproperty
from basstler.locations import WorkspaceLocation
from basstler.python_source_file import PythonSourceFile

# %% the change a check is restricted to


class CodeChange(Interface):
    """
    A change whose code alone is checked.
    """

    @abstractmethod
    def find_changed_lines(self, *, path: Path) -> set[int]:
        """
        :param path: A file.
        :return: The line numbers, in the changed file, that the change adds or alters;
            none for a file the change only moves.
        """

    @abstractmethod
    def find_moved_lines(self, *, path: Path, lines: range) -> frozenset[int]:
        """
        :param path: A file.
        :param lines: Consecutive lines in it.
        :return: The lines of each function and class holding all of them that the
            change moves without altering it.
        """

    @abstractmethod
    def find_line_growth(self, *, path: Path) -> int:
        """
        :param path: A file.
        :return: How many more lines the change leaves it with than it had, wherever it
            was then; negative for fewer.
        """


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

    def is_touched_by(self, *, change: CodeChange) -> bool:
        """
        :param change: A change to the file, among others.
        :return: Whether the change touches the offending code or what causes it.
        """
        return self.touches(lines=change.find_changed_lines(path=self.path))

    def is_caused_by(self, *, change: CodeChange) -> bool:
        """
        :param change: A change to the file, among others.
        :return: Whether the change touches the offending code or what causes it, other
            than by moving the function or class that holds the offending code.
        """
        return self.is_touched_by(change=change) and self.touches(
            lines=change.find_changed_lines(path=self.path)
            - change.find_moved_lines(
                path=self.path, lines=range(self.first_line, self.last_line + 1)
            )
        )

    def is_tolerated_in(self, *, change: CodeChange) -> bool:
        """
        :param change: A change that causes the violation.
        :return: Whether the violation is only printed and does not fail the check.
        """
        return False

    def render(self) -> str:
        """
        :return: The violation as it is printed.
        """
        return f"{self.path}:{self.first_line}: {self.description}"

    def render_tolerated(self, *, change: CodeChange) -> str:
        """
        :param change: A change that :meth:`is_tolerated_in` lets pass.
        :return: What is printed of the violation instead of :meth:`render`.
        """
        return f"Not failing the check: {self.render()}"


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

    SHELL_SCRIPT = "*.sh"
    """
    A shell script.
    """


@dataclass(frozen=True, kw_only=True)
class CodeRuleChecker(ABC):
    """
    Finds the code that breaks one rule. An agent rule a script can check names its
    checker.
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


# %% checking files


@dataclass(frozen=True, kw_only=True)
class CheckResult:
    """
    The violations found in the code a change touches.
    """

    violations: tuple[CodeRuleViolation, ...]
    """
    Those that fail the check.
    """

    tolerated: tuple[CodeRuleViolation, ...] = ()
    """
    Those the change causes that are only printed.
    """

    moved_count: int = 0
    """
    How many more there are in functions and classes the change only moves.
    """


@dataclass(frozen=True, kw_only=True)
class CheckerSuite:
    """
    Runs a set of checkers over a set of files.
    """

    checkers: tuple[CodeRuleChecker, ...]
    """
    The checkers to run.
    """

    changed_lines: CodeChange | None = None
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
        :return: The violations that fail the check, file by file, top to bottom.
        """
        return list(self.check(paths=paths).violations)

    def touched_violations(self, *, paths: Sequence[Path]) -> list[CodeRuleViolation]:
        """
        :param paths: The files to check, each by the checkers reading its kind.
        :return: Their violations, file by file, top to bottom, those in code that the
            change only moves included.
        """
        violations: list[CodeRuleViolation] = []
        for path in paths:
            found = [
                violation
                for checker in self.checkers_reading(path=path)
                for violation in checker.violations(path=path)
                if self.changed_lines is None
                or violation.is_touched_by(change=self.changed_lines)
            ]
            violations.extend(sorted(found, key=lambda violation: violation.first_line))
        return violations

    def check(self, *, paths: Sequence[Path]) -> CheckResult:
        """
        :param paths: The files to check, each by the checkers reading its kind.
        :return: Their violations, sorted by what the change has to do with them.
        """
        touched = self.touched_violations(paths=paths)
        change = self.changed_lines
        if change is None:
            return CheckResult(violations=tuple(touched))
        caused = [
            violation for violation in touched if violation.is_caused_by(change=change)
        ]
        return CheckResult(
            violations=tuple(
                violation
                for violation in caused
                if not violation.is_tolerated_in(change=change)
            ),
            tolerated=tuple(
                violation
                for violation in caused
                if violation.is_tolerated_in(change=change)
            ),
            moved_count=len(touched) - len(caused),
        )
