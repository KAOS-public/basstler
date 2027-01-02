"""
The name a piece of work keeps while its title changes, read into what it names.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any

from pydantic_core import core_schema

from basstler.github.repository import HasRepository, IssueReference, Repository
from basstler.github.wire_form import WireForm
from basstler.plan.dependencies import ItemReference, PlanReference
from basstler.recommender.exceptions import MalformedWorkName

# %% the form

WorkReference = ItemReference | IssueReference
"""
A plan item, named with its plan and the repository whose notes hold it, or an issue.
"""


@dataclass(frozen=True, kw_only=True)
class WorkName(WireForm[WorkReference]):
    """
    Work written as ``owner/repo:plan/item`` or, for an issue, ``owner/repo#12``.
    """

    @property
    def written_schema(self) -> core_schema.CoreSchema:
        """
        :attr:`WireForm.written_schema`: a text.
        """
        return core_schema.str_schema()

    def read(self, *, value: Any, read: HasRepository | None = None) -> WorkReference:
        """
        :raises MalformedWorkName: If the value names neither.
        """
        work = (
            (self.issue_named(text=value) or self.item_named(text=value))
            if isinstance(value, str)
            else None
        )
        if work is None:
            raise MalformedWorkName(text=str(value))
        return work

    def write(self, *, owned: WorkReference) -> str:
        if isinstance(owned, IssueReference):
            return owned.short_reference
        return owned.text

    @staticmethod
    def is_repository_name(*, text: str) -> bool:
        """
        :param text: What stands before the plan or the issue's number.
        :return: Whether it is an ``owner/repo`` and nothing more.
        """
        return Repository.is_full_name(text=text) and text.count("/") == 1

    @classmethod
    def issue_named(cls, *, text: str) -> IssueReference | None:
        """
        :param text: The name of some work.
        :return: The issue it names, ``None`` when it names none.
        """
        repository_name, _, number = text.partition("#")
        if not cls.is_repository_name(text=repository_name) or ":" in repository_name:
            return None
        if not (number.isascii() and number.isdecimal()):
            return None
        return IssueReference(
            repository=Repository.parse(text=repository_name), number=int(number)
        )

    @classmethod
    def item_named(cls, *, text: str) -> ItemReference | None:
        """
        :param text: The name of some work.
        :return: The plan item it names, ``None`` when it names none. All that stands
            after the plan is the item's id, which is its branch when it has no other.
        """
        repository_name, _, within_notes = text.partition(
            ItemReference.repository_separator
        )
        plan_id, _, item_identifier = within_notes.partition(ItemReference.separator)
        if not cls.is_repository_name(text=repository_name) or not plan_id:
            return None
        if item_identifier in ("", PlanReference.every_item):
            return None
        return ItemReference(
            notes_repository=Repository.parse(text=repository_name),
            plan_id=plan_id,
            item_identifier=item_identifier,
        )


type NamedWork = Annotated[WorkReference, WorkName()]
"""
Work a payload names by its :class:`WorkName`.
"""
