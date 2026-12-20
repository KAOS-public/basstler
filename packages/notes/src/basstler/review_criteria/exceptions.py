"""
The failures of reading a catalogue of review criteria.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass

from krrood.exceptions import DataclassException

from basstler.shell_configuration import (
    FetchedBranchReference,
    ShellConfigurationFunction,
)

# %% a link that names no comment


@dataclass
class MalformedCommentLinkError(DataclassException, ValueError):
    """
    Raised when evidence links to no comment on an issue or pull request.
    """

    web_url: str
    """
    The link as the catalogue gives it.
    """

    def error_message(self) -> str:
        return (
            f"{self.web_url!r} links to no comment on a GitHub issue or pull request."
        )

    def suggest_correction(self) -> str:
        return (
            "Cite the comment by the link GitHub copies for it, the issue's or pull "
            "request's page anchored at the comment."
        )


# %% a catalogue that does not hold together


@dataclass
class InconsistentCatalogueError(DataclassException, ValueError, ABC):
    """
    Raised when a catalogue's entries contradict one another.
    """

    entry_name: str
    """
    The name of the entry found at fault.
    """


@dataclass
class DuplicateEntryNameError(InconsistentCatalogueError):
    """
    Raised when two entries share a name.
    """

    def error_message(self) -> str:
        return f"Two entries of the catalogue are named {self.entry_name!r}."

    def suggest_correction(self) -> str:
        return "Give the later entry a name of its own."


@dataclass
class UnknownParentError(InconsistentCatalogueError):
    """
    Raised when an entry refines a name no entry has.
    """

    parent_name: str
    """
    The name it refines.
    """

    def error_message(self) -> str:
        return (
            f"The entry {self.entry_name!r} refines {self.parent_name!r}, which the "
            "catalogue does not hold."
        )

    def suggest_correction(self) -> str:
        return "Name in its refines key an entry the catalogue holds."


@dataclass
class RetirementWithoutParentError(InconsistentCatalogueError):
    """
    Raised when an entry retires its parent but refines none.
    """

    def error_message(self) -> str:
        return f"The entry {self.entry_name!r} retires an entry without refining one."

    def suggest_correction(self) -> str:
        return "Name in its refines key the entry it retires."


@dataclass
class RepeatedRetirementError(InconsistentCatalogueError):
    """
    Raised when an entry retires one an earlier refinement already retired.
    """

    parent_name: str
    """
    The name of the entry retired twice.
    """

    def error_message(self) -> str:
        return (
            f"The entry {self.entry_name!r} retires {self.parent_name!r}, which an "
            "earlier refinement already retired."
        )

    def suggest_correction(self) -> str:
        return f"Refine or retire the entry that took {self.parent_name!r}'s place."


@dataclass
class RefinementCycleError(InconsistentCatalogueError):
    """
    Raised when an entry refines itself, directly or through other refinements.
    """

    def error_message(self) -> str:
        return f"Following what {self.entry_name!r} refines leads back to it."

    def suggest_correction(self) -> str:
        return "Make every refinement name an entry confirmed before it."


# %% a notes branch that was never fetched


@dataclass
class NotesBranchNotFetchedError(DataclassException, RuntimeError):
    """
    Raised when the catalogue is read from a personal-notes branch the clone never
    fetched.
    """

    reference: FetchedBranchReference
    """
    Where the clone keeps the branch once fetched.
    """

    def error_message(self) -> str:
        return f"The personal-notes branch was never fetched into {self.reference}."

    def suggest_correction(self) -> str:
        return (
            "Fetch the personal-notes branch first, with "
            f"{ShellConfigurationFunction.FETCH_PERSONAL_NOTES_BRANCH}."
        )
