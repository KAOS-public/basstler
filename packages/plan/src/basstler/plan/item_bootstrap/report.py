"""
What an item-bootstrap operation answers with.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from krrood.patterns.interface import Interface

from basstler.plan.item_bootstrap.vocabulary import PlanItemBootstrapExitCode, ReportKey
from basstler.plan.merge import PlanVersion
from basstler.plan.model import (
    ManifestKey,
)

# %% what a save removed


class LandedRemoval(StrEnum):
    """
    What a save removed from the notes branch because its work landed.
    """

    ITEM = (
        "the item landed, so the save removed it from the plan with its notes and "
        "everything else recorded on it"
    )
    """
    The item is gone and the plan still has others.
    """

    PLAN = (
        "the plan's last item landed, so the save removed the whole plan with "
        "everything recorded in it"
    )
    """
    The plan is gone with its last item.
    """

    @classmethod
    def from_saved_plan(
        cls, *, saved: PlanVersion, item_identifier: str
    ) -> LandedRemoval | None:
        """
        :param saved: The plan as the notes branch carries it after the save.
        :param item_identifier: The item the save was for.
        :return: What was removed, ``None`` while the plan still holds the item.
        """
        if saved.manifest_text is None:
            return cls.PLAN
        return None if item_identifier in saved.items_by_identifier else cls.ITEM


# %% reports


class OperationReport(Interface):
    """
    What any operation answers with: the status the process exits with, and the JSON a
    caller reads.
    """

    @property
    @abstractmethod
    def exit_code(self) -> PlanItemBootstrapExitCode:
        """
        The status the process exits with.
        """

    @abstractmethod
    def to_json(self) -> dict[str, Any]:
        """
        Render the report as the JSON a caller reads, led by what it means.
        """


@dataclass(frozen=True, kw_only=True)
class BootstrapReport(OperationReport):
    """
    What an operation on one item did, in the shape a caller acts on.
    """

    plan_identifier: str
    """
    The plan that was written.
    """

    item_identifier: str
    """
    The item that was recorded, opened or updated.
    """

    created_item: bool = False
    """
    Whether the item's manifest entry was written for the first time.
    """

    branch: str | None = None
    """
    The branch opened, when one was.
    """

    pull_request_number: int | None = None
    """
    The pull request opened, when one was.
    """

    pull_request_url: str | None = None
    """
    Where the opened pull request lives.
    """

    note_paragraphs: int | None = None
    """
    How many paragraphs the written note reads as, when one was written.
    """

    removal: LandedRemoval | None = None
    """
    What the save removed because its work landed, when it removed something.
    """

    depends_on: tuple[str, ...] | None = None
    """
    What the saved item depends on, when that was set and the save kept the item.
    """

    blocker_count: int | None = None
    """
    How many blockers the saved item has, when they were set and the save kept the item.
    """

    @property
    def exit_code(self) -> PlanItemBootstrapExitCode:
        return PlanItemBootstrapExitCode.SUCCESS

    def to_json(self) -> dict[str, Any]:
        document: dict[str, Any] = {
            ReportKey.STATUS: self.exit_code.name_for_a_caller,
            ReportKey.EXIT_CODE: int(self.exit_code),
            ReportKey.PLAN: self.plan_identifier,
            ReportKey.ITEM: self.item_identifier,
            ReportKey.CREATED_ITEM: self.created_item,
        }
        if self.branch is not None:
            document[ManifestKey.BRANCH.key] = self.branch
        if self.pull_request_number is not None:
            document[ManifestKey.PULL_REQUEST_NUMBER.key] = self.pull_request_number
            document[ReportKey.PULL_REQUEST_URL] = self.pull_request_url
        if self.note_paragraphs is not None:
            document[ReportKey.NOTE_PARAGRAPHS] = self.note_paragraphs
        if self.removal is not None:
            document[ReportKey.REMOVED] = self.removal
        if self.depends_on is not None:
            document[ManifestKey.DEPENDS_ON.key] = list(self.depends_on)
        if self.blocker_count is not None:
            document[ReportKey.BLOCKER_COUNT] = self.blocker_count
        return document
