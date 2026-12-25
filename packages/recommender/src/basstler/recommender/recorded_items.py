"""
Plan items as they stood before their work began, finished or not, so orders of them can
be compared without knowing how they went.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from krrood.exceptions import DataclassException
from pydantic import Field, TypeAdapter

from basstler.class_property import classproperty
from basstler.github.repository import Repository
from basstler.github.wire_form import RepositoryFullName
from basstler.json_model import ValidatedJSONModel
from basstler.plan.dependencies import ItemReference
from basstler.plan.work_classification import WorkKind
from basstler.recommender.priority_policy import PriorityPolicy, SizeBucket
from basstler.recommender.work_task import WorkTask
from basstler.text_file import TextFile

# %% the record


class RecordedEnd(StrEnum):
    """
    How a recorded item ended.
    """

    OPEN = "open"
    """
    It is still in its plan.
    """

    LANDED = "landed"
    """
    Its work was finished.
    """

    DROPPED = "dropped"
    """
    It was given up.
    """

    MOVED = "moved"
    """
    It left every plan that can be read.
    """

    BOOKKEEPING = "bookkeeping"
    """
    It never was a piece of work of its own.
    """

    FIXTURE = "fixture"
    """
    It was written to try something out.
    """


class TextBeforeStart(ValidatedJSONModel):
    """
    What an item's plan said of it last before its work began.
    """

    title: str
    """
    Its title.
    """

    kind: WorkKind | None
    """
    Its kind, ``None`` when it named none by then.
    """

    size: str | None
    """
    The size bucket it named, ``None`` when it named none by then.
    """

    already_started_when_first_seen: bool
    """
    Whether its work had begun before any text of it was recorded, so that the text may
    say how it went.
    """


class RecordedItem(ValidatedJSONModel):
    """
    One plan item of a record, of which only what stood before its work began is read.
    """

    repository: Annotated[Repository, RepositoryFullName()]
    """
    The repository whose notes held the item last.
    """

    plan_id: Annotated[str, Field(alias="plan")]
    """
    The plan that held it last.
    """

    identifier: Annotated[str, Field(alias="id")]
    """
    Its last id in that plan.
    """

    text_before_start: TextBeforeStart
    """
    What was known before its work began.
    """

    end: RecordedEnd
    """
    How it ended, which chooses the items compared and never moves one.
    """

    @classmethod
    def read_every(cls, *, file: Path) -> tuple[RecordedItem, ...]:
        """
        :param file: The record, a JSON list of items.
        :raises pydantic.ValidationError: If it is no such list.
        :return: Its items whose text is known from before their work began.
        """
        items = TypeAdapter(tuple[RecordedItem, ...]).validate_json(
            TextFile(path=file).read()
        )
        return tuple(
            item
            for item in items
            if not item.text_before_start.already_started_when_first_seen
        )


# %% the task


@dataclass(frozen=True, kw_only=True)
class RecordedItemTask(WorkTask):
    """
    Starting a recorded item, as it could have been judged the day before.
    """

    recorded: RecordedItem
    """
    The item.
    """

    @classproperty
    def starts_new_work(cls) -> bool:
        return True

    @property
    def work_reference(self) -> ItemReference:
        return ItemReference(
            notes_repository=self.repository,
            plan_id=self.recorded.plan_id,
            item_identifier=self.recorded.identifier,
        )

    @property
    def title(self) -> str:
        return self.recorded.text_before_start.title

    @property
    def kind(self) -> WorkKind | None:
        return self.recorded.text_before_start.kind

    @property
    def actionable_because(self) -> str:
        return "its work had not begun"

    def size_bucket_in(self, *, policy: PriorityPolicy) -> SizeBucket | None:
        return policy.size_bucket_named(
            bucket_name=self.recorded.text_before_start.size
        )

    def findings_in(self, *, policy: PriorityPolicy) -> tuple[DataclassException, ...]:
        return ()
