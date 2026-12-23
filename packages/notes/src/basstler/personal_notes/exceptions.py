"""
The failures of writing the personal-notes branch.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from krrood.exceptions import DataclassException

# %% the personal-notes branch


@dataclass(kw_only=True)
class NotesPushRejectedError(DataclassException, RuntimeError):
    """
    Raised when the remote rejected every push of a write to the personal-notes branch.
    """

    branch: str
    """
    The personal-notes branch pushed to.
    """

    attempts: int
    """
    How many pushes were made.
    """

    def error_message(self) -> str:
        return f"every one of {self.attempts} pushes to '{self.branch}' was rejected"

    def suggest_correction(self) -> str:
        return "check that this credential may push to the branch, then run it again"


@dataclass(kw_only=True)
class UnsafeNotesPathError(DataclassException, ValueError):
    """
    Raised when a path to write on the personal-notes branch could leave it.
    """

    path: PurePosixPath
    """
    The refused path.
    """

    def error_message(self) -> str:
        return f"{self.path} would be written outside the personal-notes branch's root"

    def suggest_correction(self) -> str:
        return "give a path relative to the branch's root, with no '..' component"
