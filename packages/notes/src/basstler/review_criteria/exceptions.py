"""
The failures of reading a catalogue of review criteria.
"""

from __future__ import annotations

from abc import ABC
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from krrood.exceptions import DataclassException
from krrood.patterns.specificity_ranking import SpecificityRule, mro_depth

from basstler.class_property import classproperty
from basstler.shell_configuration import (
    FetchedBranchReference,
    ShellConfigurationFunction,
)

if TYPE_CHECKING:
    from basstler.review_criteria.catalogue import CatalogueEntry

# %% a link that names no comment


@dataclass(kw_only=True)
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


@dataclass(kw_only=True)
class InconsistentCatalogueError(DataclassException, ValueError, ABC):
    """
    Raised when a catalogue's entries contradict one another.
    """

    entry: CatalogueEntry
    """
    The entry found at fault.
    """


@dataclass(kw_only=True)
class DuplicateEntryNameError(InconsistentCatalogueError):
    """
    Raised when two entries share a name.
    """

    def error_message(self) -> str:
        return f"Two entries of the catalogue are named {self.entry.name!r}."

    def suggest_correction(self) -> str:
        return "Give the later entry a name of its own."


@dataclass(kw_only=True)
class InconsistentRefinementError(InconsistentCatalogueError, SpecificityRule, ABC):
    """
    Raised when what an entry refines contradicts the catalogue; each subclass is one
    way it does, and :meth:`applies` to the entries it decides for.
    """

    @classmethod
    def found_in(
        cls,
        *,
        entry: CatalogueEntry,
        parents: Mapping[str, str | None],
        retired: Collection[str | None],
    ) -> InconsistentRefinementError | None:
        """
        :param entry: An entry of a catalogue whose entries have unique names.
        :param parents: The name each entry of the catalogue refines, by its name.
        :param retired: The names the entries before *entry* retire.
        :return: How what *entry* refines contradicts the catalogue, ``None`` when it
            does not.
        """
        error = cls.most_applicable(entry=entry, parents=parents, retired=retired)
        if error is None:
            return None
        return error(entry=entry)


@dataclass(kw_only=True)
class UnknownParentError(InconsistentRefinementError):
    """
    Raised when an entry refines a name no entry has.
    """

    @classmethod
    def applies(
        cls,
        *,
        entry: CatalogueEntry,
        parents: Mapping[str, str | None],
        retired: Collection[str | None],
    ) -> bool:
        return entry.parent_name is not None and entry.parent_name not in parents

    def error_message(self) -> str:
        return (
            f"The entry {self.entry.name!r} refines {self.entry.parent_name!r}, which "
            "the catalogue does not hold."
        )

    def suggest_correction(self) -> str:
        return "Name in its refines key an entry the catalogue holds."


@dataclass(kw_only=True)
class RetirementWithoutParentError(InconsistentRefinementError):
    """
    Raised when an entry retires its parent but refines none.
    """

    @classmethod
    def applies(
        cls,
        *,
        entry: CatalogueEntry,
        parents: Mapping[str, str | None],
        retired: Collection[str | None],
    ) -> bool:
        return entry.parent_name is None and entry.retires_parent

    def error_message(self) -> str:
        return f"The entry {self.entry.name!r} retires an entry without refining one."

    def suggest_correction(self) -> str:
        return "Name in its refines key the entry it retires."


@dataclass(kw_only=True)
class RepeatedRetirementError(InconsistentRefinementError):
    """
    Raised when an entry retires one an earlier refinement already retired.
    """

    @classmethod
    def applies(
        cls,
        *,
        entry: CatalogueEntry,
        parents: Mapping[str, str | None],
        retired: Collection[str | None],
    ) -> bool:
        return entry.retires_parent and entry.parent_name in retired

    def error_message(self) -> str:
        return (
            f"The entry {self.entry.name!r} retires {self.entry.parent_name!r}, which "
            "an earlier refinement already retired."
        )

    def suggest_correction(self) -> str:
        return (
            f"Refine or retire the entry that took {self.entry.parent_name!r}'s place."
        )


@dataclass(kw_only=True)
class RefinementCycleError(InconsistentRefinementError):
    """
    Raised when an entry refines itself, directly or through other refinements.
    """

    @classproperty
    def specificity(cls) -> int:
        """
        Above every other refinement error, any of which can hold for the same entry: a
        refinement along a cycle has no parent to be read against.
        """
        return mro_depth(cls) + 1

    @classmethod
    def applies(
        cls,
        *,
        entry: CatalogueEntry,
        parents: Mapping[str, str | None],
        retired: Collection[str | None],
    ) -> bool:
        seen: set[str] = set()
        ancestor = entry.parent_name
        while ancestor is not None and ancestor not in seen:
            if ancestor == entry.name:
                return True
            seen.add(ancestor)
            ancestor = parents.get(ancestor)
        return False

    def error_message(self) -> str:
        return f"Following what {self.entry.name!r} refines leads back to it."

    def suggest_correction(self) -> str:
        return "Make every refinement name an entry confirmed before it."


# %% a notes branch that was never fetched


@dataclass(kw_only=True)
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
