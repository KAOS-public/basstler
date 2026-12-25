"""
How a file the owner writes names one piece of work: a plan item, a whole plan or an
issue, each by the repository holding it.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from basstler.github.repository import HasRepository, IssueReference, Repository
from basstler.github.wire_form import WireForm
from basstler.plan.dependencies import (
    DependencyReference,
    ItemReference,
    PlanReference,
)
from basstler.recommender.exceptions import MalformedWorkReference

type WorkReference = ItemReference | IssueReference
"""
One piece of work the owner can take up: a plan item or an issue.
"""

# %% the text form


class IssueReferenceSyntax(StrEnum):
    """
    The marks in an issue's name, ``owner/name#12``.
    """

    NUMBER_SEPARATOR = "#"
    """
    Separates the repository from the issue's number.
    """


class PlanReferenceText(WireForm[PlanReference]):
    """
    A whole plan written as a plan's dependency on it is, ``owner/name:plan``.
    """

    def read(self, *, value: Any, read: HasRepository | None) -> PlanReference:
        """
        :raises MalformedWorkReference: If the text does not name a whole plan.
        """
        reference = DependencyReference.from_text(text=str(value))
        if (
            isinstance(reference, PlanReference)
            and reference.is_well_formed
            and reference.names_another_repository
        ):
            return reference
        raise MalformedWorkReference(text=str(value))

    def write(self, *, owned: PlanReference) -> str:
        return owned.text


class WorkReferenceText(WireForm[ItemReference | IssueReference]):
    """
    A plan item written as another repository's plan depends on it,
    ``owner/name:plan/item``, or an issue written ``owner/name#12``.
    """

    def read(self, *, value: Any, read: HasRepository | None) -> WorkReference:
        """
        :raises MalformedWorkReference: If the text names neither.
        """
        text = str(value)
        repository_name, separator, number = text.partition(
            IssueReferenceSyntax.NUMBER_SEPARATOR
        )
        if separator and number.isdecimal():
            return IssueReference(
                repository=Repository.parse(text=repository_name), number=int(number)
            )
        reference = DependencyReference.from_text(text=text)
        if (
            isinstance(reference, ItemReference)
            and reference.is_well_formed
            and reference.names_another_repository
        ):
            return reference
        raise MalformedWorkReference(text=text)

    def write(self, *, owned: WorkReference) -> str:
        if isinstance(owned, ItemReference):
            return owned.text
        return (
            f"{owned.repository.full_name}{IssueReferenceSyntax.NUMBER_SEPARATOR}"
            f"{owned.number}"
        )
