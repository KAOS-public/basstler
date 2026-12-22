"""
The errors asking what a change can break ends in.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from krrood.exceptions import DataclassException

# %% errors


@dataclass
class ChangeDoesNotMerge(DataclassException):
    """
    Raised when the change conflicts with the base it is tried on.
    """

    conflicted_paths: frozenset[PurePosixPath]
    """
    The files in conflict.
    """

    def error_message(self) -> str:
        return (
            "The change conflicts with the base in "
            f"{', '.join(map(str, sorted(self.conflicted_paths)))}."
        )

    def suggest_correction(self) -> str:
        return "Merge the base into the change first, then try it again."
