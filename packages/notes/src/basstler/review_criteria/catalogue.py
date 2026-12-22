"""
The review criteria the owner confirmed, and the catalogue of them a repository's notes
keep.
"""

from __future__ import annotations

from abc import ABC
from abc import abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Self

import yaml
from pydantic import ConfigDict, Field

from basstler.class_property import classproperty
from basstler.github.repository_resources import TypeBinding
from basstler.json_model import ValidatedJSONModel
from basstler.personal_notes.branch import PersonalNotesBranch
from basstler.review_comments.notes import PrivateCommentGuard
from basstler.review_criteria.evidence import CommentLink, CommentUrl
from basstler.review_criteria.exceptions import (
    DuplicateEntryNameError,
    InconsistentRefinementError,
    NotesBranchNotFetchedError,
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

    name: Annotated[str, Field(min_length=1)]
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

    parent_name: str | None = Field(default=None, alias="refines", kw_only=True)
    """
    The name of the entry it sharpens or excepts, ``None`` for an entry of its own.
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


@dataclass(frozen=True, kw_only=True)
class Catalogue[EntryType: CatalogueEntry](TypeBinding, ABC):
    """
    Confirmed entries whose refinements each name another of them.
    """

    entries: tuple[EntryType, ...]
    """
    Every entry, retired ones included, in the order they were confirmed.
    """

    @classproperty
    def entry_type(cls) -> type[EntryType]:
        """
        The class each entry of the file is read as.
        """
        return cls.bound_type_argument(generic_base=Catalogue)

    @classproperty
    @abstractmethod
    def catalogue_file(cls) -> ReviewCriterionLocation:
        """
        The file of the notes branch keeping the catalogue.
        """

    def __post_init__(self) -> None:
        """
        :raises DuplicateEntryNameError: If two entries share a name.
        :raises InconsistentRefinementError: If what an entry refines contradicts the
            catalogue.
        """
        parents: dict[str, str | None] = {}
        for entry in self.entries:
            if entry.name in parents:
                raise DuplicateEntryNameError(entry=entry)
            parents[entry.name] = entry.parent_name
        retired: set[str | None] = set()
        for entry in self.entries:
            error = InconsistentRefinementError.found_in(
                entry=entry, parents=parents, retired=retired
            )
            if error is not None:
                raise error
            if entry.retires_parent:
                retired.add(entry.parent_name)

    def effective_entries(self) -> tuple[EntryType, ...]:
        """
        :return: The entries no refinement retires, in their order.
        """
        retired = {entry.parent_name for entry in self.entries if entry.retires_parent}
        return tuple(entry for entry in self.entries if entry.name not in retired)

    def ensure_evidence_may_be_kept(self, *, guard: PrivateCommentGuard) -> None:
        """
        :param guard: Which repositories' comments the notes keeping the catalogue may
            keep.
        :raises PrivateCommentsInPublicNotesError: If an entry cites a comment those
            notes may not keep.
        """
        for repository in dict.fromkeys(
            link.repository for entry in self.entries for link in entry.evidence
        ):
            guard.ensure_may_keep(repository=repository)

    @classmethod
    def read_from(
        cls, *, branch: PersonalNotesBranch, guard: PrivateCommentGuard
    ) -> Self:
        """
        :param branch: The personal-notes branch keeping the catalogue, as last
            fetched.
        :param guard: Which repositories' comments that branch's notes may keep.
        :return: The entries it keeps, none when it keeps no such file.
        :raises NotesBranchNotFetchedError: If the branch was never fetched.
        :raises pydantic.ValidationError: If an entry is not of the catalogue's kind.
        :raises InconsistentCatalogueError: See :meth:`__post_init__`.
        :raises PrivateCommentsInPublicNotesError: See
            :meth:`ensure_evidence_may_be_kept`.
        """
        if (
            branch.git.commit_or_none(reference=FetchedBranchReference.PERSONAL_NOTES)
            is None
        ):
            raise NotesBranchNotFetchedError(
                reference=FetchedBranchReference.PERSONAL_NOTES
            )
        text = branch.git.file_at(
            commit=FetchedBranchReference.PERSONAL_NOTES,
            path=cls.catalogue_file,
        )
        if text is None:
            return cls(entries=())
        catalogue = cls(
            entries=tuple(
                cls.entry_type.from_json(data=entry)
                for entry in yaml.safe_load(text) or ()
            )
        )
        catalogue.ensure_evidence_may_be_kept(guard=guard)
        return catalogue


@dataclass(frozen=True, kw_only=True)
class CriterionCatalogue(Catalogue[Criterion]):
    """
    The review criteria a repository's notes keep.
    """

    catalogue_file = ReviewCriterionLocation.CRITERIA
