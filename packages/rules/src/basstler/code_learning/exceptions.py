"""
The errors raised while learning rules and applying them.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from krrood.exceptions import DataclassException


@dataclass(kw_only=True)
class UnpairedExampleError(DataclassException, ValueError):
    """
    Raised when the files given as examples are not a file before and a file after each.
    """

    file_count: int
    """
    How many files were given.
    """

    def error_message(self) -> str:
        return f"{self.file_count} file(s) are no pairs of before and after"

    def suggest_correction(self) -> str:
        return "Give each example as two files, or a commit with `--commit`."


@dataclass(kw_only=True)
class NothingLearnedError(DataclassException, ValueError):
    """
    Raised when the examples hold no correction a rule can be made of.
    """

    unexplained_count: int
    """
    How many corrections were read whose new code uses names nothing explains.
    """

    def error_message(self) -> str:
        return (
            "the examples show no rewrite of an expression or a statement"
            f" ({self.unexplained_count} use names nothing in them explains)"
        )

    def suggest_correction(self) -> str:
        return "Show the same file before and after one small correction."


@dataclass(kw_only=True)
class NoRuleInFileError(DataclassException, ValueError):
    """
    Raised when a file given as a rule holds none.
    """

    path: Path
    """
    The file.
    """

    def error_message(self) -> str:
        return f"{self.path.as_posix()} holds no rule named RULE"

    def suggest_correction(self) -> str:
        return "Give a file `basstler code-rules learn` printed."
