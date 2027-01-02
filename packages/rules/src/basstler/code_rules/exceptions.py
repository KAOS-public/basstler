"""
The errors raised while checking and fixing code against the rules.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from krrood.exceptions import DataclassException


@dataclass(kw_only=True)
class FixDoesNotConvergeError(DataclassException, RuntimeError):
    """
    Raised when applying fixes leaves at least as many places breaking rules as there
    were before, so fixing again would never end.
    """

    lines: tuple[int, ...]
    """
    The first line of each place still breaking a rule, counting from one.
    """

    def error_message(self) -> str:
        return (
            f"fixing left {len(self.lines)} places breaking a rule, no fewer than "
            f"before, on lines {', '.join(map(str, self.lines))}"
        )

    def suggest_correction(self) -> str:
        return (
            "A fix whose replacement still breaks its rule needs correcting; its "
            "examples' tests show which."
        )


@dataclass(kw_only=True)
class RuffCheckFailed(DataclassException, RuntimeError):
    """
    Raised when ruff exits with an error instead of reporting what it found in a file.
    """

    path: Path
    """
    The file ruff was asked to check.
    """

    standard_error: str
    """
    What ruff printed to its error stream.
    """

    def error_message(self) -> str:
        return (
            f"ruff failed to check {self.path.as_posix()}: "
            f"{self.standard_error.strip()}"
        )

    def suggest_correction(self) -> str:
        return "Install the ruff version basstler-rules requires."


@dataclass(kw_only=True)
class ChangedFilesNotMatched(DataclassException, RuntimeError):
    """
    Raised when the changed files git lists are not those it shows the lines of.
    """

    expected_count: int
    """
    How many files the list says git shows.
    """

    shown_count: int
    """
    How many files git showed.
    """

    def error_message(self) -> str:
        return (
            f"git listed changes it shows as {self.expected_count} files, but showed "
            f"the lines of {self.shown_count}"
        )

    def suggest_correction(self) -> str:
        return (
            "Run the check again once nothing else writes to the repository. If it "
            "fails again, `git diff` shows some change in a form basstler does not read."
        )


@dataclass(kw_only=True)
class UnknownDisabledRules(DataclassException, ValueError):
    """
    Raised when a project disables rules that no checker enforces or that do not exist.
    """

    unknown_names: tuple[str, ...]
    """
    The names it lists that belong to no checked rule.
    """

    checked_names: tuple[str, ...]
    """
    The names of the rules it can disable.
    """

    def error_message(self) -> str:
        return (
            "`disabled-rules` in `[tool.basstler.code-rules]` names no rule that "
            f"is checked: {', '.join(self.unknown_names)}"
        )

    def suggest_correction(self) -> str:
        return f"Name only checked rules: {', '.join(self.checked_names)}."
