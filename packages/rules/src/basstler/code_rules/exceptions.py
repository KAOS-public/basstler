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
class FixedCodeDoesNotParseError(DataclassException, RuntimeError):
    """
    Raised when fixing turns a file into code that is not valid Python.
    """

    path: Path
    """
    The file, which is left as it was.
    """

    parse_error: SyntaxError | ValueError
    """
    What is wrong with the fixed code.
    """

    def error_message(self) -> str:
        return f"the fixes would leave {self.path} invalid: {self.parse_error}"

    def suggest_correction(self) -> str:
        return (
            "Fix the file by hand, and add the code that broke to the examples of the "
            "fix, so that the fix is corrected."
        )


@dataclass(kw_only=True)
class UnknownSourceRuleError(DataclassException, ValueError):
    """
    Raised when a rule is asked for by a name no source checker has.
    """

    unknown_names: tuple[str, ...]
    """
    The names no rule has.
    """

    rule_names: tuple[str, ...]
    """
    The names of the rules there are.
    """

    def error_message(self) -> str:
        return f"no source rule is named {', '.join(self.unknown_names)}"

    def suggest_correction(self) -> str:
        return f"Choose from {', '.join(self.rule_names)}."
