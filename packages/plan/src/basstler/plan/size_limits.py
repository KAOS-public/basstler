"""
The size limits every plan, item brief and pull request's progress notes are held to.
"""

from __future__ import annotations

import shutil
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum, StrEnum
from pathlib import Path

from cyclopts import App

from basstler.class_property import classproperty
from basstler.directory_tree import DirectoryTree
from basstler.exit_codes import CommandFailure, ExitCode, SizeLimitExitCode
from basstler.plan.dependencies import ItemReference, PlanReference
from basstler.plan.exceptions import NewPlanWithoutItemsError
from basstler.plan.manifest_change import ManifestChange
from basstler.plan.model import ItemSummaryKey, PlanDocument, PlanItem, PlanManifest
from basstler.regular_expression import Anchor, CharacterClass, RegularExpression
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% the limits

BRIEF_SIZE_LIMIT = 3 * 1024
"""
The most bytes an item's brief may print.
"""

LIVE_STATE_ALLOWANCE = 512
"""
The bytes of a brief left for what is read as it is printed: the item's live state, its
dependencies and the repository's rules.
"""

ITEM_ENTRY_ALLOWANCE = 1024
"""
The bytes of a brief left for the item's entry and its plan's header.
"""


@dataclass(frozen=True)
class DocumentSizeLimit:
    """
    The most of one quantity a document may hold.
    """

    description: str
    """
    What is counted, as a phrase following the count.
    """

    maximum: int
    """
    The most a document may hold.
    """


class DocumentMeasure(DocumentSizeLimit, Enum):
    """
    One quantity a document is measured by, with the most of it a document may hold.
    """

    ITEM_COUNT = ("items in the plan", 15)
    """
    A plan larger than this is two plans.
    """

    DESCRIPTION_LENGTH = ("characters in the plan's description", 600)
    """
    What the plan is for, in a paragraph.
    """

    NOTE_LENGTH = ("characters in an item's notes", 600)
    """
    What the item's next session needs: its scope and the decisions that bind it.
    """

    BLOCKER_COUNT = ("blockers on an item", 2)
    """
    The things an item currently waits on.
    """

    BLOCKER_LENGTH = ("characters in one blocker", 300)
    """
    One sentence naming what is awaited and from whom.
    """

    ROADMAP_ENTRY_COUNT = ("entries in the roadmap", 12)
    """
    The plan's standing rules, one entry each.
    """

    ROADMAP_ENTRY_LENGTH = ("characters in one roadmap entry", 400)
    """
    One standing rule and the reason it exists.
    """

    PROGRESS_LENGTH = ("characters in the progress notes", 2000)
    """
    A pull request's plan, what is done and what is next.
    """

    ITEM_ENTRY_SIZE = (
        "bytes in an item's entry as its brief prints it",
        ITEM_ENTRY_ALLOWANCE,
    )
    """
    The item's share of its brief.
    """

    STANDING_RULES_SIZE = (
        "bytes in the standing rules as a brief prints them",
        BRIEF_SIZE_LIMIT - LIVE_STATE_ALLOWANCE - ITEM_ENTRY_ALLOWANCE,
    )
    """
    The standing rules' share of every brief of the plan.
    """

    def violations(
        self, *, location: DocumentLocation, measured: int
    ) -> list[SizeViolation]:
        """
        :param location: Where the quantity was counted.
        :param measured: How much was counted.
        :return: The violation, when *measured* is over the limit; otherwise nothing.
        """
        if measured <= self.maximum:
            return []
        return [SizeViolation(measure=self, location=location, measured=measured)]

    def has_room(self, *, measured: int) -> bool:
        """
        :param measured: How much is already counted.
        :return: Whether one more would still fit within the limit.
        """
        return measured < self.maximum


# %% violations


class DocumentPart(StrEnum):
    """
    A part of a document a quantity is counted in.
    """

    PLAN = "plan"
    """
    The plan as a whole.
    """

    PLAN_DESCRIPTION = "plan description"
    """
    The plan's description.
    """

    ITEM = "item"
    """
    One of the plan's items.
    """

    ROADMAP = "roadmap"
    """
    The roadmap as a whole.
    """

    ROADMAP_ENTRY = "roadmap entry"
    """
    One of the roadmap's entries.
    """

    PROGRESS_NOTES = "progress notes"
    """
    A pull request's progress notes.
    """


class DocumentLocation(ABC):
    """
    Where in a document a quantity was counted.
    """

    @abstractmethod
    def __str__(self) -> str:
        """
        :return: The location, as a refusal names it.
        """


@dataclass(frozen=True, kw_only=True)
class WholePartLocation(DocumentLocation):
    """
    A part of a document there is only one of.
    """

    part: DocumentPart
    """
    The part of the document.
    """

    def __str__(self) -> str:
        return self.part


@dataclass(frozen=True, kw_only=True)
class ItemLocation(DocumentLocation):
    """
    One of the plan's items.
    """

    item_identifier: str
    """
    The item's id.
    """

    def __str__(self) -> str:
        return f"{DocumentPart.ITEM} {self.item_identifier!r}"


@dataclass(frozen=True, kw_only=True)
class RoadmapEntryLocation(DocumentLocation):
    """
    One of the roadmap's entries.
    """

    entry_number: int
    """
    The entry's number, counted from one.
    """

    def __str__(self) -> str:
        return f"{DocumentPart.ROADMAP_ENTRY} {self.entry_number}"


@dataclass(kw_only=True)
class Violation(Exception, ABC):
    """
    Anything that makes a document refused.
    """

    @abstractmethod
    def __str__(self) -> str:
        """
        :return: What is wrong and where, as one line.
        """


@dataclass(kw_only=True)
class SizeViolation(Violation):
    """
    One measure a document holds more of than its limit allows.
    """

    measure: DocumentMeasure
    """
    What was counted.
    """

    location: DocumentLocation
    """
    Where in the document it was counted.
    """

    measured: int
    """
    How much the document holds.
    """

    def __str__(self) -> str:
        return (
            f"{self.location}: {self.measured} {self.measure.description}, "
            f"over the limit of {self.measure.maximum}"
        )


@dataclass(kw_only=True)
class RoadmapFormatViolation(Violation):
    """
    A roadmap line that is neither the title, an entry, nor an entry's continuation.
    """

    line_number: int
    """
    The line's number, counted from one.
    """

    line: str
    """
    The line as written.
    """

    def __str__(self) -> str:
        return (
            f"roadmap line {self.line_number} is not a '- ' entry or its indented "
            f"continuation: {self.line[:80]!r}"
        )


@dataclass(frozen=True)
class DocumentSummary:
    """
    How a refusal names a document, and what it tells the author to keep.
    """

    description: str
    """
    The document, as a phrase.
    """

    content_to_keep: str
    """
    What the document is for, which is all it should hold.
    """


class LimitedDocument(DocumentSummary, Enum):
    """
    A document the limits are enforced on, with what to keep when it is refused.
    """

    PLAN = ("the plan", "the next step, what blocks it and the plan's standing rules")
    """
    A plan's manifest and roadmap.
    """

    PROGRESS_NOTES = ("the progress notes", "the plan, what is done and what is next")
    """
    A pull request's progress notes.
    """


@dataclass(kw_only=True)
class DocumentOverLimitError(CommandFailure):
    """
    Raised when a document breaks one of its limits.
    """

    @classproperty
    def exit_code(cls) -> SizeLimitExitCode:
        """:return: The status this kind of error ends a command with."""
        return SizeLimitExitCode.OVER_LIMIT

    document: LimitedDocument
    """
    The document that was refused.
    """

    violations: list[Violation]
    """
    Every limit the document breaks.
    """

    plan_identifier: str | None = None
    """
    The plan refused, ``None`` for a document that is no plan's.
    """

    def __str__(self) -> str:
        """
        :return: One line per violation, then what the document should hold instead.
        """
        plan_name = f" {self.plan_identifier!r}" if self.plan_identifier else ""
        return "\n".join(
            [f"Refusing to save {self.document.description}{plan_name}:"]
            + [f"  {violation}" for violation in self.violations]
            + [
                f"Keep only {self.document.content_to_keep}; history belongs in git "
                "and on the pull requests."
            ]
        )


# %% the documents


class MeasuredDocument(ABC):
    """
    A document held to the limits.
    """

    @property
    @abstractmethod
    def limited_document(self) -> LimitedDocument:
        """
        :return: Which document this is, as a refusal names it.
        """

    @property
    def plan_identifier(self) -> str | None:
        """
        :return: The plan this document is, ``None`` when it is no plan.
        """
        return None

    @abstractmethod
    def violations(self) -> list[Violation]:
        """
        :return: Every limit the document breaks that it is refused for.
        """

    def warnings(self) -> list[Violation]:
        """
        :return: Every limit the document breaks that it is not refused for.
        """
        return []

    def check(self) -> None:
        """
        :raises DocumentOverLimitError: If the document breaks a limit.
        """
        violations = self.violations()
        if violations:
            raise DocumentOverLimitError(
                document=self.limited_document,
                violations=violations,
                plan_identifier=self.plan_identifier,
            )


class RoadmapMarker(StrEnum):
    """
    What a roadmap line starts with, before its text.
    """

    TITLE = "# "
    """
    Opens the roadmap's heading.
    """

    ENTRY = "- "
    """
    Opens an entry, a Markdown list item.
    """

    CONTINUATION = "  "
    """
    Indents a further line of an entry, below its text.
    """


class RoadmapLine(Enum):
    """
    The shapes a roadmap line may take, as the pattern each one matches.
    """

    TITLE = RegularExpression.sequence(
        Anchor.LINE_START, RoadmapMarker.TITLE, CharacterClass.NON_WHITESPACE
    ).compiled()
    """
    The roadmap's one heading, its first line.

    >>> RoadmapLine.TITLE.matches(line="# Roadmap")
    True
    """

    ENTRY = RegularExpression.sequence(
        Anchor.LINE_START, RoadmapMarker.ENTRY, CharacterClass.NON_WHITESPACE
    ).compiled()
    """
    The first line of an entry.

    >>> RoadmapLine.ENTRY.matches(line="- A rule every item follows.")
    True
    """

    CONTINUATION = RegularExpression.sequence(
        Anchor.LINE_START, RoadmapMarker.CONTINUATION, CharacterClass.NON_WHITESPACE
    ).compiled()
    """
    A further line of the entry above it, indented below its text.

    >>> RoadmapLine.CONTINUATION.matches(line="  and goes on here.")
    True
    """

    def matches(self, *, line: str) -> bool:
        """
        :param line: One roadmap line.
        :return: Whether the line has this shape.
        """
        return self.value.match(line) is not None


@dataclass(frozen=True, kw_only=True)
class Roadmap:
    """
    A plan's ``roadmap.md``: a title, then the plan's standing rules as a list of
    entries.
    """

    entries: list[str]
    """
    Each entry with its line wrapping undone.
    """

    format_violations: list[RoadmapFormatViolation]
    """
    The lines that fit none of the roadmap's shapes.
    """

    @classmethod
    def from_text(cls, *, text: str) -> Roadmap:
        """
        :param text: The roadmap as written.
        :return: Its entries, and every line that is not part of one.
        """
        entries: list[str] = []
        format_violations: list[RoadmapFormatViolation] = []
        for line_number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            if line_number == 1 and RoadmapLine.TITLE.matches(line=line):
                continue
            if RoadmapLine.ENTRY.matches(line=line):
                entries.append(line.removeprefix(RoadmapMarker.ENTRY).strip())
            elif RoadmapLine.CONTINUATION.matches(line=line) and entries:
                entries[-1] = f"{entries[-1]} {line.strip()}"
            else:
                format_violations.append(
                    RoadmapFormatViolation(line_number=line_number, line=line)
                )
        return cls(entries=entries, format_violations=format_violations)

    @property
    def summary(self) -> dict[str, list[str]]:
        """
        The entries, as an item's summary holds them.
        """
        return {ItemSummaryKey.STANDING_RULES.value: self.entries}

    @property
    def printed_size(self) -> int:
        """
        The bytes :attr:`summary` takes as YAML.
        """
        return len(PlanManifest.summary_text(summary=self.summary).encode("utf-8"))

    def violations(self) -> list[Violation]:
        """
        :return: Every limit the roadmap breaks.
        """
        violations: list[Violation] = list(self.format_violations)
        violations += DocumentMeasure.ROADMAP_ENTRY_COUNT.violations(
            location=WholePartLocation(part=DocumentPart.ROADMAP),
            measured=len(self.entries),
        )
        for number, entry in enumerate(self.entries, start=1):
            violations += DocumentMeasure.ROADMAP_ENTRY_LENGTH.violations(
                location=RoadmapEntryLocation(entry_number=number), measured=len(entry)
            )
        return violations


@dataclass(frozen=True, kw_only=True)
class Plan(MeasuredDocument):
    """
    A plan's manifest and roadmap, measured together.
    """

    manifest: PlanManifest
    """
    The plan's items and their state.
    """

    roadmap: Roadmap
    """
    The plan's standing rules.
    """

    stored_manifest: PlanManifest | None = None
    """
    The manifest this plan replaces, when one is already saved. An item identical to
    its stored entry is not being changed by the save.
    """

    @property
    def limited_document(self) -> LimitedDocument:
        return LimitedDocument.PLAN

    @property
    def plan_identifier(self) -> str:
        """
        :return: The plan's id.
        """
        return self.manifest.identifier

    def item_is_changed(self, *, item: PlanItem) -> bool:
        """
        :param item: One of this plan's items.
        :return: Whether the save changes it: it is new, or differs from its stored entry.
        """
        if self.stored_manifest is None:
            return True
        return item not in self.stored_manifest.items

    def item_violations(self, *, item: PlanItem) -> list[Violation]:
        """
        :param item: One of this plan's items.
        :return: Every limit the item breaks.
        """
        location = ItemLocation(item_identifier=item.identifier)
        violations: list[Violation] = []
        violations += DocumentMeasure.NOTE_LENGTH.violations(
            location=location, measured=len(item.notes)
        )
        violations += DocumentMeasure.BLOCKER_COUNT.violations(
            location=location, measured=len(item.blockers)
        )
        for blocker in item.blockers:
            violations += DocumentMeasure.BLOCKER_LENGTH.violations(
                location=location, measured=len(blocker)
            )
        return violations

    def manifest_violations(self) -> list[Violation]:
        """
        :return: Every limit the manifest breaks, except in an item the save leaves
            unchanged.
        """
        manifest = self.manifest
        violations: list[Violation] = []
        violations += DocumentMeasure.ITEM_COUNT.violations(
            location=WholePartLocation(part=DocumentPart.PLAN),
            measured=len(manifest.items),
        )
        violations += DocumentMeasure.DESCRIPTION_LENGTH.violations(
            location=WholePartLocation(part=DocumentPart.PLAN_DESCRIPTION),
            measured=len(manifest.description),
        )
        for item in manifest.items:
            if self.item_is_changed(item=item):
                violations += self.item_violations(item=item)
        return violations

    def violations(self) -> list[Violation]:
        return self.manifest_violations() + self.roadmap.violations()

    def brief_size_violations(self) -> list[Violation]:
        """
        :return: Every share of an item's brief the plan takes more of than its limit,
            except in an item the save leaves unchanged; a plan is never refused for one.
        """
        violations = DocumentMeasure.STANDING_RULES_SIZE.violations(
            location=WholePartLocation(part=DocumentPart.ROADMAP),
            measured=self.roadmap.printed_size,
        )
        for item in self.manifest.items:
            if self.item_is_changed(item=item):
                violations += DocumentMeasure.ITEM_ENTRY_SIZE.violations(
                    location=ItemLocation(item_identifier=item.identifier),
                    measured=len(self.manifest.item_summary(item=item).encode("utf-8")),
                )
        return violations

    def warnings(self) -> list[Violation]:
        """
        :return: Every limit broken by an item the save leaves unchanged, which stays
            as it was saved.
        """
        return [
            violation
            for item in self.manifest.items
            if not self.item_is_changed(item=item)
            for violation in self.item_violations(item=item)
        ]


@dataclass(frozen=True, kw_only=True)
class ProgressNotes(MeasuredDocument):
    """
    A pull request's progress notes.
    """

    text: str
    """
    The notes as written.
    """

    @classmethod
    def from_file(cls, *, path: Path) -> ProgressNotes:
        """
        :param path: A file holding a pull request's progress notes.
        :return: The notes it holds.
        """
        return cls(text=TextFile(path=path).read())

    @property
    def limited_document(self) -> LimitedDocument:
        return LimitedDocument.PROGRESS_NOTES

    def violations(self) -> list[Violation]:
        return DocumentMeasure.PROGRESS_LENGTH.violations(
            location=WholePartLocation(part=DocumentPart.PROGRESS_NOTES),
            measured=len(self.text.strip()),
        )


# %% staging a plan


class StagedPlan(StrEnum):
    """
    What staging a plan's files left at their destination.
    """

    SAVED = "saved"
    """
    The pruned manifest and the roadmap were written.
    """

    REMOVED = "removed"
    """
    No item was left, so the plan's directory was deleted.
    """


@dataclass(frozen=True, kw_only=True)
class PlanFiles:
    """
    A plan's manifest and roadmap.
    """

    manifest: Path
    """
    The plan's ``plan.yaml``.
    """

    roadmap: Path
    """
    The plan's ``roadmap.md``.
    """

    def stage(
        self, *, destination: PlanFiles, holds_to_limits: bool = True
    ) -> StagedPlan:
        """
        Write the plan, without its landed items, to *destination*, or delete its directory
        when no item is left; an item already saved unchanged, and a plan taking too much of an
        item's brief, are warned about rather than refused.

        :param destination: Where the plan is saved; both files share one directory.
        :param holds_to_limits: Whether a plan over a limit is refused.
        :raises DocumentOverLimitError: If the pruned plan breaks a limit, other than
            in an unchanged item.
        :raises NewPlanWithoutItemsError: If the plan has no items and was never saved.
        :return: Which of the two happened.
        """
        written_text = TextFile(path=self.manifest).read()
        original = PlanManifest.from_yaml(text=written_text, path=self.manifest)
        if not original.items and not destination.manifest.exists():
            raise NewPlanWithoutItemsError(plan_identifier=original.identifier)
        manifest = original.without_landed_items()
        if not manifest.items:
            DirectoryTree(root=destination.manifest.parent).remove()
            self.release_dependents(plan=original, destination=destination)
            return StagedPlan.REMOVED
        stored = (
            PlanManifest.from_file(path=destination.manifest)
            if destination.manifest.exists()
            else None
        )
        plan = Plan(
            manifest=manifest,
            roadmap=Roadmap.from_text(text=TextFile(path=self.roadmap).read()),
            stored_manifest=stored,
        )
        if holds_to_limits:
            plan.check()
        for warning in plan.warnings():
            logger.warning(
                f"Saving anyway, as this save leaves it as it was: {warning}"
            )
        for violation in plan.brief_size_violations():
            logger.warning(
                f"Saving anyway, though briefs keep {LIVE_STATE_ALLOWANCE} of their "
                f"{BRIEF_SIZE_LIMIT} bytes for live state: {violation}"
            )
        destination.manifest.parent.mkdir(parents=True, exist_ok=True)
        if original.landed_identifiers:
            ManifestChange(written_text=written_text, changed_manifest=manifest).write(
                path=destination.manifest
            )
        else:
            shutil.copyfile(self.manifest, destination.manifest)
        shutil.copyfile(self.roadmap, destination.roadmap)
        self.release_dependents(plan=original, destination=destination)
        return StagedPlan.SAVED

    def release_dependents(self, *, plan: PlanManifest, destination: PlanFiles) -> None:
        """
        Stop every other plan beside *destination* depending on an item of *plan* that
        has landed, or on *plan* as a whole once all its items have, since what landed
        is removed and the entry would no longer resolve.

        :param plan: The plan being saved, with its landed items still in it.
        :param destination: Where the plan is saved; its directory's siblings hold the
            other plans.
        """
        landed_references = {
            ItemReference(item_identifier=identifier, plan_id=plan.identifier).text
            for identifier in plan.landed_identifiers
        }
        if plan.landed_identifiers and not plan.without_landed_items().items:
            landed_references.add(PlanReference(plan_id=plan.identifier).text)
        plans_directory = destination.manifest.parent.parent
        for manifest_path in sorted(plans_directory.glob(f"*/{PlanDocument.MANIFEST}")):
            if manifest_path == destination.manifest:
                continue
            written_text = TextFile(path=manifest_path).read()
            dependent = PlanManifest.from_yaml(text=written_text, path=manifest_path)
            released = dependent.without_dependencies(identifiers=landed_references)
            if released != dependent:
                ManifestChange(
                    written_text=written_text, changed_manifest=released
                ).write(path=manifest_path)


# %% command line


class SizeLimitCommand(StrEnum):
    """
    The subcommands this module's command line runs.
    """

    CHECK_PROGRESS = "check-progress"
    """
    Refuse progress notes over their limit.
    """


size_limits_app = App(
    name="basstler.plan.size_limits",
    help="Hold plans and progress notes to their size limits on save.",
)
"""
This module's command line: one command per :class:`SizeLimitCommand`.
"""


@size_limits_app.command(name=SizeLimitCommand.CHECK_PROGRESS)
def check_progress(progress_path: Path, /) -> SizeLimitExitCode:
    """
    Refuse progress notes over their limit.

    :param progress_path: The progress notes to check.
    """
    ProgressNotes.from_file(path=progress_path).check()
    return SizeLimitExitCode.SUCCESS


def main() -> ExitCode:
    """
    Run the invoked command, ending with the status a refusal carries.

    :return: The process exit code.
    """
    try:
        return size_limits_app(sys.argv[1:], result_action="return_value")
    except CommandFailure as error:
        logger.error(f"{error}")
        return error.exit_code


if __name__ == "__main__":
    sys.exit(main())
