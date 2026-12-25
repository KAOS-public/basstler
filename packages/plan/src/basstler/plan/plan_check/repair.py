"""
Making the repairs of a plan check that are safe.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from basstler.git.personal_notes import PersonalNotesBranch
from basstler.locations import ProjectLocation
from basstler.personal_notes.branch import (
    NotesBranchWriter,
    NotesEdit,
    NotesWriteOutcome,
)
from basstler.plan.merged_items.landed_items import LandedItems
from basstler.plan.model import PlanDocument, PlanManifest
from basstler.plan.plan_check.finding import Finding, SafeRepair
from basstler.plan.plan_check.written_items import WrittenItem

# %% one plan


@dataclass(frozen=True, kw_only=True)
class PlanRepair(NotesEdit):
    """
    Records one plan's items done, each only where it still reads as it was checked.
    """

    items: tuple[WrittenItem, ...]
    """
    The plan's items to record, as they were checked.
    """

    @property
    def plan_identifier(self) -> str:
        """
        The plan's id.
        """
        return self.items[0].manifest.identifier

    def apply(self, *, root: Path) -> None:
        manifest_path = (
            root / ProjectLocation.PLANS / self.plan_identifier / PlanDocument.MANIFEST
        )
        if not manifest_path.is_file():
            return
        latest = PlanManifest.from_file(path=manifest_path).items
        unchanged = {item.item.identifier for item in self.items if item.item in latest}
        if not unchanged:
            return
        landed_items = LandedItems(root=root)
        landed_items.drop(manifest_path=manifest_path, identifiers=unchanged)
        landed_items.write_branch_index()


# %% every plan


@dataclass(frozen=True, kw_only=True)
class PlanRepairs:
    """
    Saves the safe repairs among a check's findings, one commit for each plan.
    """

    branch: PersonalNotesBranch
    """
    The notes branch the plans are on.
    """

    push_attempts: int = 3
    """
    How many times a repair is made on the latest notes before a push the remote keeps
    rejecting is given up on.
    """

    def save(
        self, *, findings: Sequence[Finding], items: Sequence[WrittenItem]
    ) -> tuple[str, ...]:
        """
        :param findings: What a check found.
        :param items: The items it checked.
        :raises NotesPushRejectedError: If every push of a repair was rejected.
        :return: The message of each commit pushed.
        """
        written = {item.reference.text: item for item in items}
        findings_by_plan: dict[str, list[Finding]] = defaultdict(list)
        for finding in findings:
            if finding.repair is SafeRepair.RECORD_DONE:
                plan = written[finding.item].manifest.identifier
                findings_by_plan[plan].append(finding)
        writer = NotesBranchWriter(branch=self.branch, push_attempts=self.push_attempts)
        messages = []
        for plan, repaired in findings_by_plan.items():
            message = self.commit_message(plan_identifier=plan, findings=repaired)
            outcome = writer.write(
                edit=PlanRepair(
                    items=tuple(written[finding.item] for finding in repaired)
                ),
                message=message,
            )
            if outcome is NotesWriteOutcome.PUSHED:
                messages.append(message)
        return tuple(messages)

    @staticmethod
    def commit_message(*, plan_identifier: str, findings: Sequence[Finding]) -> str:
        """
        :param plan_identifier: The plan repaired.
        :param findings: Why.
        :return: The message of the commit that repairs it.
        """
        reasons = (
            f"- {finding.item}: {finding.kind}; "
            + "; ".join(
                f"{evidence.quote} {evidence.address or ''}".strip()
                for evidence in finding.evidence
            )
            for finding in findings
        )
        return "\n".join(
            (f"Record landed items of {plan_identifier} done", "", *reasons)
        )
