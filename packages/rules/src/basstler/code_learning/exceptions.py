"""
The errors raised while learning rules and applying them.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from krrood.exceptions import DataclassException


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
