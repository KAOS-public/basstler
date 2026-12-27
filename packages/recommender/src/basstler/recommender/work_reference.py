"""
How a file the owner writes names one piece of work: a plan item, a whole plan or an
issue, each by the repository holding it, or work no plan holds by its own name.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Any

from basstler.github.repository import HasRepository, IssueReference, Repository
from basstler.github.wire_form import WireForm
from basstler.plan.dependencies import (
    DependencyReference,
    ItemReference,
    PlanReference,
)
from basstler.recommender.exceptions import MalformedWorkReference

# %% work no plan holds


@dataclass(frozen=True, kw_only=True)
class ExtraWorkReference:
    """
    One piece of work the owner wrote down themselves, outside every plan and issue.
    """

    identifier: str
    """
    The name it has among the owner's other work of that sort.
    """


type WorkReference = ItemReference | IssueReference | ExtraWorkReference
"""
One piece of work the owner can take up: a plan item, an issue or work no plan holds.
"""

type WorkOrPlanReference = (
    ItemReference | IssueReference | ExtraWorkReference | PlanReference
)
"""
One piece of work, or a whole plan.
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


class ExtraWorkReferenceSyntax(StrEnum):
    """
    The marks in the name of work no plan holds, ``extra:pack-boxes``.
    """

    OPENING = "extra:"
    """
    Stands where a plan item or an issue names its repository.
    """


class ReferenceText[Reference: (PlanReference, WorkReference, WorkOrPlanReference)](
    WireForm[Reference], ABC
):
    """
    How a private input names a plan or a piece of work.
    """

    def caseless_name_of(self, *, reference: Reference) -> str:
        """
        :param reference: A plan or a piece of work.
        :return: Its name, the same whichever letter case it is written in.
        """
        return self.write(owned=reference).casefold()


class PlanReferenceText(ReferenceText[PlanReference]):
    """
    A whole plan written as a plan's dependency on it is, ``owner/name:plan``.
    """

    def read(self, *, value: Any, read: HasRepository | None) -> PlanReference:
        """
        :raises MalformedWorkReference: If the text does not name a whole plan.
        """
        plan = self.plan_named_by(text=str(value))
        if plan is None:
            raise MalformedWorkReference(text=str(value))
        return plan

    def plan_named_by(self, *, text: str) -> PlanReference | None:
        """
        :param text: Some text.
        :return: The whole plan it names, ``None`` when it names none.
        """
        reference = DependencyReference.from_text(text=text)
        if (
            isinstance(reference, PlanReference)
            and reference.is_well_formed
            and reference.names_another_repository
        ):
            return reference
        return None

    def write(self, *, owned: PlanReference) -> str:
        return owned.text

    def caseless_name_holding(self, *, item: ItemReference) -> str:
        """
        :param item: A plan item, its plan and notes named.
        :return: The :meth:`caseless_name_of` the plan holding it.
        """
        return self.caseless_name_of(
            reference=PlanReference(
                plan_id=item.plan_id, notes_repository=item.notes_repository
            )
        )


class WorkReferenceText(
    ReferenceText[ItemReference | IssueReference | ExtraWorkReference]
):
    """
    A plan item written as another repository's plan depends on it,
    ``owner/name:plan/item``, an issue written ``owner/name#12``, or work no plan holds
    written ``extra:name``.
    """

    def read(self, *, value: Any, read: HasRepository | None) -> WorkReference:
        """
        :raises MalformedWorkReference: If the text names none of them.
        """
        text = str(value)
        opening = ExtraWorkReferenceSyntax.OPENING
        if text.startswith(opening) and text != opening:
            return ExtraWorkReference(identifier=text.removeprefix(opening))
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
        if isinstance(owned, ExtraWorkReference):
            return f"{ExtraWorkReferenceSyntax.OPENING}{owned.identifier}"
        return (
            f"{owned.repository.full_name}{IssueReferenceSyntax.NUMBER_SEPARATOR}"
            f"{owned.number}"
        )


class WorkOrPlanReferenceText(
    ReferenceText[ItemReference | IssueReference | ExtraWorkReference | PlanReference]
):
    """
    A piece of work written as :class:`WorkReferenceText` writes it, or a whole plan
    written as :class:`PlanReferenceText` does.
    """

    def read(self, *, value: Any, read: HasRepository | None) -> WorkOrPlanReference:
        """
        :raises MalformedWorkReference: If the text names neither.
        """
        plan = PlanReferenceText().plan_named_by(text=str(value))
        return plan or WorkReferenceText().read(value=value, read=read)

    def write(self, *, owned: WorkOrPlanReference) -> str:
        if isinstance(owned, PlanReference):
            return PlanReferenceText().write(owned=owned)
        return WorkReferenceText().write(owned=owned)


type WorkNamedInFile = Annotated[
    ItemReference | IssueReference | ExtraWorkReference, WorkReferenceText()
]
"""
A :data:`WorkReference` a private input holds as :class:`WorkReferenceText` writes it.
"""

type WorkOrPlanNamedInFile = Annotated[
    ItemReference | IssueReference | ExtraWorkReference | PlanReference,
    WorkOrPlanReferenceText(),
]
"""
A :data:`WorkOrPlanReference` a private input holds as :class:`WorkOrPlanReferenceText`
writes it.
"""

type IssueNamedInFile = Annotated[IssueReference, WorkReferenceText()]
"""
An issue or a pull request a private input holds as :class:`WorkReferenceText` writes
it.
"""
