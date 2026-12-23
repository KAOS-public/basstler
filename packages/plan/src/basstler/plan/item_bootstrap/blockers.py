"""
The item a branch carries, and the blockers one owner writes on it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field

from basstler.class_property import classproperty
from basstler.exit_status import CommandReport
from basstler.json_model import ValidatedJSONModel
from basstler.plan.item_bootstrap.documents import PlanDocuments, ProjectCheckout
from basstler.plan.item_bootstrap.update import ItemUpdateRequest
from basstler.plan.item_bootstrap.vocabulary import PlanItemBootstrapExitCode
from basstler.plan.model import (
    ItemStatus,
    ManifestKey,
    PlanManifest,
)

# %% the item a branch carries


class TrackedItem(ValidatedJSONModel):
    """
    The item a branch carries, as the manifest records it right now.
    """

    item_identifier: Annotated[str, Field(alias="item")]
    """
    The item's id.
    """

    status: ItemStatus
    """
    The status the manifest records for it.
    """

    blockers: tuple[Any, ...]
    """
    What the manifest records as blocking it, each entry as written there.
    """


class ItemWrite(TrackedItem):
    """
    One item's recorded state after a write, and the status it carried before it.
    """

    previous_status: ItemStatus
    """
    The status the manifest recorded before the write.
    """


class BranchReport(CommandReport):
    """
    The item a branch carries, as an operation keyed on that branch found or left it.
    """

    branch: str
    """
    The branch that was looked up.
    """

    plan_identifier: Annotated[str | None, Field(alias="plan")]
    """
    The plan tracking it, or ``None`` when no plan claims the branch.
    """

    item: Annotated[ItemWrite | TrackedItem | None, Field(alias="tracked_item")]
    """
    The item recording that branch, or ``None`` when no plan claims the branch.
    """

    @classmethod
    def from_branch(cls, *, branch: str, project_root: Path) -> BranchReport:
        """
        Find the plan and the item a branch belongs to.

        :param branch: The branch to resolve.
        :param project_root: The repository to run within.
        :raises UnknownPlanError: If the index names a plan with no manifest.
        :return: What the branch belongs to.
        """
        plan_identifier = ProjectCheckout(project_root=project_root).plan_tracking(
            branch=branch
        )
        if plan_identifier is None:
            return cls(branch=branch, plan_identifier=None, item=None)
        manifest = PlanManifest(
            content=PlanDocuments.load(
                plan_identifier=plan_identifier, project_root=project_root
            ).manifest
        )
        item = next(
            (
                TrackedItem(
                    item_identifier=entry.content[ManifestKey.IDENTIFIER.key],
                    status=entry.status,
                    blockers=tuple(entry.content.get(ManifestKey.BLOCKERS.key) or ()),
                )
                for entry in manifest.items
                if entry.branch == branch
            ),
            None,
        )
        return cls(branch=branch, plan_identifier=plan_identifier, item=item)

    @property
    def exit_code(self) -> PlanItemBootstrapExitCode:
        if self.item is None:
            return PlanItemBootstrapExitCode.BRANCH_TRACKS_NO_ITEM
        return PlanItemBootstrapExitCode.SUCCESS


@dataclass(frozen=True, kw_only=True)
class OwnedBlocker:
    """
    One owner's blocker on the item a branch carries, set or withdrawn.

    Written as ``<owner>: <reason>``, so the owner replaces and withdraws only its own
    entries and never one a person wrote.
    """

    branch: str
    """
    The branch whose item is written.
    """

    owner: str
    """
    Who the blocker belongs to.
    """

    reason: str | None = None
    """
    Why the branch is blocked, or ``None`` to withdraw the owner's blocker.
    """

    @classproperty
    def owner_separator(cls) -> str:
        """
        What separates a written blocker's owner from its reason.
        """
        return ": "

    def write(self, *, project_root: Path) -> BranchReport:
        """
        Rewrite the branch's item with the owner's blocker set or withdrawn, then derive
        its status from what is left blocking it.

        Only fields that change are written, so withdrawing a blocker the item never
        carried leaves it untouched.

        :param project_root: The repository to run within.
        :return: What was written.
        """
        resolution = BranchReport.from_branch(
            branch=self.branch, project_root=project_root
        )
        item = resolution.item
        if item is None:
            return resolution
        prefix = f"{self.owner}{self.owner_separator}"
        blockers = tuple(
            blocker for blocker in item.blockers if not blocker.startswith(prefix)
        )
        if self.reason is not None:
            blockers += (f"{prefix}{self.reason}",)
        status = self.status_beside(blockers=blockers, previous=item.status)
        changed = {
            manifest_key: value
            for manifest_key, value, recorded in (
                (ManifestKey.STATUS, status, item.status),
                (ManifestKey.BLOCKERS, blockers, item.blockers),
            )
            if value != recorded
        }
        if changed:
            ItemUpdateRequest(
                plan_identifier=resolution.plan_identifier,
                item_identifier=item.item_identifier,
                values_by_key=changed,
            ).update(project_root=project_root)
        return replace(
            resolution,
            item=ItemWrite(
                item_identifier=item.item_identifier,
                status=status,
                blockers=blockers,
                previous_status=item.status,
            ),
        )

    @staticmethod
    def status_beside(*, blockers: tuple[str, ...], previous: ItemStatus) -> ItemStatus:
        """
        The status an item carries given what is now blocking it.

        An item nothing blocks keeps what it recorded, unless that was
        :attr:`ItemStatus.BLOCKED`, which the blockers it no longer has were the reason
        for.

        :param blockers: What blocks the item now.
        :param previous: The status it recorded before.
        :return: The status to record.
        """
        if blockers:
            return ItemStatus.BLOCKED
        if previous is ItemStatus.BLOCKED:
            return ItemStatus.IN_PROGRESS
        return previous
