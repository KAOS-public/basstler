"""
The review criteria the owner confirmed, and the catalogue of them a repository's notes
keep.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated

import yaml
from pydantic import ConfigDict, Field

from basstler.json_model import ValidatedJSONModel
from basstler.personal_notes.branch import PersonalNotesBranch
from basstler.review_comments.notes import PrivateCommentGuard
from basstler.review_criteria.evidence import CommentLink, CommentUrl
from basstler.review_criteria.exceptions import (
    CatalogueFault,
    InconsistentCatalogueError,
)
from basstler.review_criteria.locations import ReviewCriterionLocation
from basstler.shell_configuration import FetchedBranchReference

# %% an entry


class CatalogueEntry(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    One thing the owner confirmed, learned from the comments it cites.

    A confirmed entry is never changed: a later entry refines it, or retires it. An
    entry with a key it does not declare is refused.
    """

    slug: Annotated[str, Field(alias="id", min_length=1)]
    """
    A short name, unique in its catalogue.
    """

    evidence: Annotated[
        tuple[Annotated[CommentLink, CommentUrl()], ...], Field(min_length=1)
    ]
    """
    The comments it was learned from.
    """

    confirmed_at: datetime
    """
    When the owner confirmed it.
    """

    parent_slug: str | None = Field(default=None, alias="refines", kw_only=True)
    """
    The slug of the entry it sharpens or excepts, ``None`` for an entry of its own.
    """

    retires_parent: bool = Field(default=False, alias="retires", kw_only=True)
    """
    Whether it withdraws the entry it refines.
    """


class Criterion(CatalogueEntry):
    """
    A question a judge asks of a pull request, and what it must see to answer pass.
    """

    question: str
    """
    What the judge asks, in general terms.
    """

    passes_when: str
    """
    What the judge must have seen to answer pass.
    """

    applies_when: str
    """
    What a change must touch for the question to be asked.
    """


# %% a catalogue


@dataclass(frozen=True)
class Catalogue[EntryType: CatalogueEntry]:
    """
    Confirmed entries whose refinements each name another of them.
    """

    entries: tuple[EntryType, ...]
    """
    Every entry, retired ones included, in the order they were confirmed.
    """

    def __post_init__(self) -> None:
        """
        :raises InconsistentCatalogueError: If two entries share a slug, or an entry
            refines none of the others, retires without refining, or leads back to
            itself.
        """
        parents: dict[str, str | None] = {}
        for entry in self.entries:
            if entry.slug in parents:
                raise InconsistentCatalogueError(
                    CatalogueFault.DUPLICATE_SLUG, entry.slug
                )
            parents[entry.slug] = entry.parent_slug
        for entry in self.entries:
            fault = self._refinement_fault(entry, parents)
            if fault is not None:
                raise InconsistentCatalogueError(fault, entry.slug)

    @staticmethod
    def _refinement_fault(
        entry: CatalogueEntry, parents: Mapping[str, str | None]
    ) -> CatalogueFault | None:
        """
        :param entry: An entry of the catalogue.
        :param parents: The slug each entry refines, by the entry's slug.
        :return: What is wrong with what *entry* refines, ``None`` when nothing is.
        """
        if entry.parent_slug is None:
            return (
                CatalogueFault.RETIREMENT_WITHOUT_PARENT
                if entry.retires_parent
                else None
            )
        if entry.parent_slug not in parents:
            return CatalogueFault.UNKNOWN_PARENT
        seen: set[str] = set()
        ancestor = entry.parent_slug
        while ancestor is not None and ancestor not in seen:
            if ancestor == entry.slug:
                return CatalogueFault.REFINEMENT_CYCLE
            seen.add(ancestor)
            ancestor = parents.get(ancestor)
        return None

    def effective_entries(self) -> tuple[EntryType, ...]:
        """
        :return: The entries no refinement retires, in their order.
        """
        retired = {entry.parent_slug for entry in self.entries if entry.retires_parent}
        return tuple(entry for entry in self.entries if entry.slug not in retired)

    def ensure_evidence_may_be_kept(self, guard: PrivateCommentGuard) -> None:
        """
        :param guard: Which repositories' comments the notes keeping the catalogue may
            keep.
        :raises PrivateCommentsInPublicNotesError: If an entry cites a comment those
            notes may not keep.
        """
        for repository in dict.fromkeys(
            link.repository for entry in self.entries for link in entry.evidence
        ):
            guard.ensure_may_keep(repository)


@dataclass(frozen=True)
class CriterionCatalogue(Catalogue[Criterion]):
    """
    The review criteria a repository's notes keep.
    """

    @classmethod
    def read_from(
        cls, branch: PersonalNotesBranch, guard: PrivateCommentGuard
    ) -> CriterionCatalogue:
        """
        :param branch: The personal-notes branch keeping the criteria, as last fetched.
        :param guard: Which repositories' comments that branch's notes may keep.
        :return: The criteria it keeps, none when it keeps no catalogue.
        :raises pydantic.ValidationError: If an entry is not a criterion.
        :raises InconsistentCatalogueError: See :meth:`Catalogue.__post_init__`.
        :raises PrivateCommentsInPublicNotesError: See
            :meth:`ensure_evidence_may_be_kept`.
        """
        text = branch.git.file_at(
            FetchedBranchReference.PERSONAL_NOTES, ReviewCriterionLocation.CRITERIA
        )
        if text is None:
            return cls(())
        catalogue = cls(
            tuple(Criterion.from_json(entry) for entry in yaml.safe_load(text) or ())
        )
        catalogue.ensure_evidence_may_be_kept(guard)
        return catalogue
