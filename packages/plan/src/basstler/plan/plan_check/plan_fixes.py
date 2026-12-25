"""
The corrections of plans that need no one's word, since a field says the one right one.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from functools import reduce
from pathlib import Path

from basstler.locations import ProjectLocation
from basstler.personal_notes.branch import NotesEdit
from basstler.plan.dependencies import ItemReference
from basstler.plan.manifest_change import ManifestChange
from basstler.plan.manifest_tools import BranchIndex
from basstler.plan.merged_items.every_plan import MergedItemsInEveryPlan
from basstler.plan.model import PlanDocument, PlanManifest
from basstler.plan.plan_check.ended_work import EndedWork, WorkStates
from basstler.plan.plan_check.finding import NotChecked
from basstler.plan.plan_check.written_plans import WrittenItem
from basstler.plan.save_subject import PlanSaveSubject
from basstler.text_file import TextFile

# %% one correction


@dataclass(frozen=True, kw_only=True)
class PlanFix(ABC):
    """
    One change to one item, and the landed work that makes it right.
    """

    item: ItemReference
    """
    The item.
    """

    landed: EndedWork
    """
    The work.
    """

    @property
    @abstractmethod
    def change(self) -> str:
        """
        What it does to the item, as a person is told.
        """

    @abstractmethod
    def applied_to(self, *, manifest: PlanManifest) -> PlanManifest:
        """
        :param manifest: The item's plan as it is now.
        :return: The plan corrected, unchanged where nothing is left to correct.
        """

    @property
    def text(self) -> str:
        """
        The line a person is told it by.
        """
        reason = f"{self.landed.name}, {self.landed.description}"
        address = f" ({self.landed.address})" if self.landed.address else ""
        return f"{self.item.text} {self.change} {reason}{address}"


@dataclass(frozen=True, kw_only=True)
class EndedWait(PlanFix):
    """
    An item that no longer waits for work.
    """

    @property
    def change(self) -> str:
        return "no longer waits for"

    def applied_to(self, *, manifest: PlanManifest) -> PlanManifest:
        return manifest.without_awaited_work(
            item_identifier=self.item.item_identifier, entry=self.landed.name
        )


@dataclass(frozen=True, kw_only=True)
class LandedSuccessor(PlanFix):
    """
    An item that leaves the plan as the one that took over its work did.
    """

    @property
    def change(self) -> str:
        return "leaves the plan with"

    def applied_to(self, *, manifest: PlanManifest) -> PlanManifest:
        return manifest.mark_items_done(identifiers={self.item.item_identifier})


# %% what finds them


@dataclass(frozen=True, kw_only=True)
class PlanFixer(ABC):
    """
    Tells which exact change an item needs.
    """

    states: WorkStates
    """
    What became of the work the plans name.
    """

    def fixes(self, *, item: WrittenItem) -> Iterator[PlanFix | NotChecked]:
        """
        :param item: An item.
        :return: Its corrections, and what they would need to know and do not.
        """
        for entry in self.entries(item=item):
            state = self.states.of_awaited(entry=entry, item=item)
            if isinstance(state, NotChecked):
                yield state.named_in(part=item.reference_text)
            elif state is not None and state.has_landed:
                yield self.fix(item=item.reference, landed=state)

    @abstractmethod
    def entries(self, *, item: WrittenItem) -> list[str]:
        """
        :param item: An item.
        :return: What its field names, each a pull request or an item.
        """

    @abstractmethod
    def fix(self, *, item: ItemReference, landed: EndedWork) -> PlanFix:
        """
        :param item: An item.
        :param landed: Work its field names.
        :return: The correction.
        """


@dataclass(frozen=True, kw_only=True)
class EndedWaitFixer(PlanFixer):
    """
    Takes landed work out of what an item waits for.
    """

    def entries(self, *, item: WrittenItem) -> list[str]:
        return item.item.awaited_work

    def fix(self, *, item: ItemReference, landed: EndedWork) -> EndedWait:
        return EndedWait(item=item, landed=landed)


@dataclass(frozen=True, kw_only=True)
class LandedSuccessorFixer(PlanFixer):
    """
    Lets an item leave with the one it was folded into.
    """

    def entries(self, *, item: WrittenItem) -> list[str]:
        successor = item.item.successor
        return [] if successor is None else [successor]

    def fix(self, *, item: ItemReference, landed: EndedWork) -> LandedSuccessor:
        return LandedSuccessor(item=item, landed=landed)


# %% writing them


@dataclass(frozen=True, kw_only=True)
class CorrectedPlan(NotesEdit):
    """
    Saves one plan with all its corrections.
    """

    plan_identifier: str
    """
    The plan.
    """

    fixes: tuple[PlanFix, ...]
    """
    Its corrections.
    """

    @property
    def message(self) -> str:
        """
        The message of the commit that makes them, a line for each.
        """
        subject = PlanSaveSubject.CORRECTED.format(plan_identifier=self.plan_identifier)
        return "\n".join((subject, "", *(f"- {fix.text}" for fix in self.fixes)))

    def apply(self, *, root: Path) -> None:
        plan_directory = root / ProjectLocation.PLANS / self.plan_identifier
        path = plan_directory / PlanDocument.MANIFEST
        if not path.exists():
            return
        text = TextFile(path=path).read()
        written = PlanManifest.from_yaml(text=text, path=path)
        corrected = reduce(
            lambda manifest, fix: fix.applied_to(manifest=manifest), self.fixes, written
        )
        if corrected == written:
            return
        ManifestChange(written_text=text, changed_manifest=corrected).write(path=path)
        MergedItemsInEveryPlan.save_without_landed_items(plan_directory=plan_directory)
        BranchIndex.rewrite_in(notes_checkout=root)
