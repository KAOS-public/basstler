"""
The errors raised while checking and fixing code against the rules.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from krrood.exceptions import DataclassException

from basstler.class_property import classproperty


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
class LinterFailed(DataclassException, RuntimeError, ABC):
    """
    Raised when a linter exits with an error instead of reporting what it found in a
    file.
    """

    path: Path
    """
    The file the linter was asked to check.
    """

    standard_error: str
    """
    What the linter printed to its error stream.
    """

    @classproperty
    @abstractmethod
    def linter_name(cls) -> str:
        """
        The name of the linter's program.
        """

    def error_message(self) -> str:
        return (
            f"{self.linter_name} failed to check {self.path.as_posix()}: "
            f"{self.standard_error.strip()}"
        )


@dataclass(kw_only=True)
class RuffCheckFailed(LinterFailed):
    """
    Raised when ruff exits with an error.
    """

    @classproperty
    def linter_name(cls) -> str:
        return "ruff"

    def suggest_correction(self) -> str:
        return "Install the ruff version basstler-rules requires."


@dataclass(kw_only=True)
class ShellcheckFailed(LinterFailed):
    """
    Raised when shellcheck is missing or exits with an error.
    """

    @classproperty
    def linter_name(cls) -> str:
        return "shellcheck"

    def suggest_correction(self) -> str:
        return (
            "Install the shellcheck-py version basstler's uv.lock names. A platform it "
            "has no wheel for gets none: let the lint job check the script there."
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
