"""
The problems a plan.yaml can be invalid for, and the refusals a plan save ends with when
the plan changed since the session read it.
"""

from __future__ import annotations

import reprlib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path, PurePath
from typing import TYPE_CHECKING, Any

from krrood.exceptions import DataclassException
from krrood.patterns.mixin import Mixin
from krrood.patterns.specificity_ranking import SpecificityRule

from basstler.class_property import classproperty
from basstler.credential_redaction import CredentialRedaction
from basstler.exit_codes import CommandFailure, ManifestToolsExitCode
from basstler.github.repository import PullRequestReference, Repository
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.handover_options import PlanHandoverOption
from basstler.plan.model import (
    DependencyReferenceSyntax,
    ManifestKey,
    PlanDocument,
    TextValue,
)

if TYPE_CHECKING:
    from basstler.plan.merge import PlanPart

# %% the plan changed since it was read


@dataclass(kw_only=True)
class ConcurrentEditError(CommandFailure, DataclassException, RuntimeError):
    """
    Raised when another writer changed a part of the plan the session also changed,
    since the session read it, to a different value.
    """

    @classproperty
    def exit_code(cls) -> ManifestToolsExitCode:
        """:return: The status this kind of error ends a command with."""
        return ManifestToolsExitCode.CHANGED_SINCE_READ

    plan_identifier: str
    """
    The plan being saved.
    """
    parts: tuple[PlanPart, ...]
    """
    Every part both writers changed, in the order the plan holds them.
    """

    def error_message(self) -> str:
        return (
            f"plan {self.plan_identifier!r} changed since it was read, in parts this "
            f"save also changes: {', '.join(part.description for part in self.parts)}"
        )

    def suggest_correction(self) -> str:
        return (
            "Read the plan again, apply the edit to what is there now, and save that."
        )


@dataclass(kw_only=True)
class PlanRemovedSinceReadError(CommandFailure, DataclassException, RuntimeError):
    """
    Raised when the plan the session read is no longer on the notes branch.
    """

    @classproperty
    def exit_code(cls) -> ManifestToolsExitCode:
        """:return: The status this kind of error ends a command with."""
        return ManifestToolsExitCode.CHANGED_SINCE_READ

    plan_identifier: str
    """
    The plan being saved.
    """

    def error_message(self) -> str:
        return (
            f"plan {self.plan_identifier!r} was removed from the notes branch since it "
            "was read"
        )

    def suggest_correction(self) -> str:
        return (
            "A plan is removed once every item has landed; check the notes branch "
            "before saving it again."
        )


@dataclass(kw_only=True)
class PlanEditedSinceReadError(CommandFailure, DataclassException, RuntimeError):
    """
    Raised when a save would remove a plan with its last item, and with it what was
    changed in the plan since the session read it.
    """

    @classproperty
    def exit_code(cls) -> ManifestToolsExitCode:
        """:return: The status this kind of error ends a command with."""
        return ManifestToolsExitCode.CHANGED_SINCE_READ

    plan_identifier: str
    """
    The plan being saved.
    """
    parts: tuple[PlanPart, ...]
    """
    Every part changed since, in the order the plan holds them.
    """

    def error_message(self) -> str:
        return (
            f"no item of plan {self.plan_identifier!r} is left, so this save would "
            "remove the plan, and with it what changed in it since it was read: "
            f"{', '.join(part.description for part in self.parts)}"
        )

    def suggest_correction(self) -> str:
        return (
            "Read the plan again and move what must outlive it elsewhere, or add the "
            "item it is for; saving what you then read removes the plan."
        )


@dataclass(kw_only=True)
class MergeDisagreesError(CommandFailure, DataclassException, RuntimeError):
    """
    Raised when the merged manifest does not read back as the merge decided, so writing
    it would change parts neither writer changed.
    """

    @classproperty
    def exit_code(cls) -> ManifestToolsExitCode:
        """:return: The status this kind of error ends a command with."""
        return ManifestToolsExitCode.MERGE_DISAGREES

    plan_identifier: str
    """
    The plan being saved.
    """
    parts: tuple[PlanPart, ...]
    """
    Every part whose merged value differs from the one the merge chose.
    """

    def error_message(self) -> str:
        return (
            f"merging the save of plan {self.plan_identifier!r} would change "
            f"{', '.join(part.description for part in self.parts)} unexpectedly"
        )

    def suggest_correction(self) -> str:
        return (
            "Save from a fresh read of the plan, so there is nothing to merge, and "
            "report the manifest that failed to merge."
        )


# %% a plan nothing was added to


@dataclass(kw_only=True)
class NewPlanWithoutItemsError(CommandFailure, DataclassException, ValueError):
    """
    Raised when a plan the notes branch does not hold is saved without any item.
    """

    @classproperty
    def exit_code(cls) -> ManifestToolsExitCode:
        """:return: The status this kind of error ends a command with."""
        return ManifestToolsExitCode.INVALID_MANIFEST

    plan_identifier: str
    """
    The plan being saved.
    """

    def error_message(self) -> str:
        return f"the new plan {self.plan_identifier!r} has no items"

    def suggest_correction(self) -> str:
        return "Add its first item to plan.yaml, then save it."


# %% the repository's rules


@dataclass(kw_only=True)
class UnknownRepositoryRuleError(DataclassException, LookupError):
    """
    Raised when a rule is asked for that the repository's rules do not hold.
    """

    identifier: str
    """
    The id that was asked for.
    """

    known_identifiers: tuple[str, ...]
    """
    The ids the repository's rules hold, in order.
    """

    def error_message(self) -> str:
        return f"the repository's plan rules hold no rule {self.identifier!r}"

    def suggest_correction(self) -> str:
        return f"Use one of: {', '.join(self.known_identifiers) or 'none yet'}."


@dataclass(kw_only=True)
class RepeatedRuleIdentifierError(DataclassException, ValueError):
    """
    Raised when two of the repository's rules share an id.
    """

    identifiers: tuple[str, ...]
    """
    Every id more than one rule holds.
    """

    def error_message(self) -> str:
        return f"rule ids used more than once: {', '.join(self.identifiers)}"

    def suggest_correction(self) -> str:
        return "give each rule an id of its own"


# %% reading plan.yaml


@dataclass(kw_only=True)
class YamlBooleanCoercionError(DataclassException, ValueError):
    """
    Raised when a plan.yaml field that must be a string was parsed as a ``bool``:

    PyYAML's YAML 1.1 resolver reads bare tokens like ``no`` or ``on`` as booleans.
    """

    manifest_path: Path
    """
    The plan.yaml the field is in.
    """

    field_name: str
    """
    The field that was parsed as a boolean.
    """

    value: bool
    """
    The boolean it was parsed as.
    """

    def error_message(self) -> str:
        return (
            f"{self.manifest_path}: field {self.field_name!r} was parsed as the "
            f"boolean {self.value!r} instead of a string"
        )

    def suggest_correction(self) -> str:
        return (
            f'quote its value in plan.yaml (e.g. {self.field_name}: "no") to avoid '
            "PyYAML's YAML 1.1 bare-token coercion"
        )


# %% the index of the plans' branches


@dataclass(kw_only=True)
class MalformedBranchIndexError(DataclassException, ValueError):
    """
    Raised when a line of the index of the plans' branches is not a branch and a plan.
    """

    index_path: PurePath
    """
    The index, relative to the notes branch's root.
    """

    line: str
    """
    The line.
    """

    def error_message(self) -> str:
        return (
            f"{self.index_path.as_posix()}: expected a branch and a plan's id with one "
            f"tab between them on every line, got {self.line!r}"
        )

    def suggest_correction(self) -> str:
        return "save any plan again, which writes the whole index anew"


# %% the plan's tracking issue


@dataclass(kw_only=True)
class TrackingIssueAlreadyRecordedError(DataclassException, RuntimeError):
    """
    Raised when a tracking issue is to be opened for a plan that already records one.
    """

    plan_identifier: str
    """
    The plan's id.
    """

    tracking_issue: int
    """
    The number of the tracking issue the plan records.
    """

    def error_message(self) -> str:
        return (
            f"plan {self.plan_identifier!r} already records tracking issue "
            f"#{self.tracking_issue}"
        )

    def suggest_correction(self) -> str:
        return (
            "Use the recorded issue, or remove tracking_issue from the plan first if "
            "that issue is gone."
        )


# %% plan validation


@dataclass(kw_only=True)
class ValidationProblem(DataclassException):
    """A single problem found while validating a plan.yaml - see plan-schema.md.

    One subclass per validation rule, carrying the fields that rule cares about;
    :class:`PlanValidator` raises them together as one :class:`PlanValidationError`.
    """

    def suggest_correction(self) -> str:
        """
        No validation rule suggests a correction of its own.
        """
        return ""

    @property
    def item_blocker(self) -> str | None:
        """
        What the plan's page shows as a blocker on the offending item, which publishes
        the plan anyway; ``None`` when the problem leaves the plan out.
        """
        return None

    @property
    def prevents_reading(self) -> bool:
        """
        Whether the value it names leaves the plan impossible to read, by another plan
        depending on it too.
        """
        return False


@dataclass(kw_only=True)
class InvalidManifestRoot(ValidationProblem):
    """The manifest didn't parse to a mapping - an empty file (``yaml.safe_load``
    returns ``None``) or a manifest whose top level is a list or scalar."""

    actual_value: Any
    """
    Whatever the manifest actually parsed to.
    """

    @property
    def prevents_reading(self) -> bool:
        """
        :attr:`ValidationProblem.prevents_reading`, of this problem's value.
        """
        return True

    def error_message(self) -> str:
        return f"plan.yaml must parse to a mapping, got {type(self.actual_value).__name__}: {self.actual_value!r}"


@dataclass(kw_only=True)
class InvalidSchemaVersion(ValidationProblem):
    """
    The manifest's ``schema_version`` is missing or not :attr:`supported_version`.
    """

    actual_value: Any
    """
    Whatever ``schema_version`` actually held.
    """

    @classproperty
    def supported_version(cls) -> int:
        """
        The only ``schema_version`` a plan.yaml may declare.
        """
        return 1

    def error_message(self) -> str:
        return (
            f"schema_version must be {self.supported_version}, "
            f"got {self.actual_value!r}"
        )


@dataclass(kw_only=True)
class InvalidLandedItemCount(ValidationProblem):
    """
    The manifest's ``landed_item_count`` is not a whole number of at least zero.
    """

    actual_value: Any
    """
    Whatever ``landed_item_count`` actually held.
    """

    def error_message(self) -> str:
        return (
            f"landed_item_count must be a whole number of at least 0, "
            f"got {self.actual_value!r}"
        )


@dataclass(kw_only=True)
class DuplicateItemId(ValidationProblem):
    """
    Two or more items resolve to the same effective id.
    """

    duplicate_identifiers: list[str]
    """
    Every identifier that occurred more than once, in order.
    """

    def error_message(self) -> str:
        return f"duplicate item id(s): {self.duplicate_identifiers}"


@dataclass(kw_only=True)
class ItemWithoutIdentifier(ValidationProblem):
    """
    An item has neither an id nor a branch to be identified by.
    """

    plan_identifier: Any
    """
    The id of the plan holding the item, as loaded.
    """

    position: int
    """
    The item's place in the plan's list of items, the first being 1.
    """

    title: Any
    """
    The item's title, as loaded.
    """

    def error_message(self) -> str:
        return (
            f"{PlanDocument.MANIFEST} of plan {self.plan_identifier!r}: item "
            f"{self.position} of its items, titled {self.title!r}, has neither an id "
            f"nor a branch"
        )

    def suggest_correction(self) -> str:
        """
        :meth:`ValidationProblem.suggest_correction`, for an item nothing names.
        """
        return (
            "Give the item an id, name the branch its work happens on, or remove the "
            "item."
        )


@dataclass(kw_only=True)
class SharedBranch(ValidationProblem):
    """
    More than one item names the same branch, though a branch carries the work of
    exactly one item.
    """

    branch: str
    """
    The branch named more than once.
    """

    claiming_items: list[str]
    """
    Every item naming it: a bare id for an item of the validated plan, a ``<plan-
    id>/<item- id>`` reference for one in another plan.
    """

    def error_message(self) -> str:
        return (
            f"branch {self.branch!r} is named by several items: {self.claiming_items}"
        )

    def suggest_correction(self) -> str:
        """
        Unlike :meth:`ValidationProblem.suggest_correction`, names the item to keep the
        branch on.
        """
        return (
            "Keep the branch on the one item that owns it; fold each other item into "
            "it, or leave the branch off that item and say in its notes that it lands "
            "there."
        )


@dataclass(kw_only=True)
class BranchNotText(ValidationProblem):
    """
    An item's ``branch`` is written without quotes and YAML read it as another value,
    such as a number, which no longer tells the name git knows.
    """

    item_identifier: Any
    """
    The offending item's effective id, as loaded.
    """

    branch: Any
    """
    What YAML read the branch as.
    """

    def error_message(self) -> str:
        return (
            f"item {self.item_identifier!r} has a branch that YAML read as "
            f"{self.branch!r}, not as text: write it in quotes, exactly as git names "
            f'it, such as {ManifestKey.BRANCH.key}: "1.10"'
        )


@dataclass(kw_only=True)
class ValueNotText(ValidationProblem):
    """
    A value only text can fill was read by YAML as another value.
    """

    plan_identifier: Any
    """
    The id of the plan holding the value, as loaded.
    """

    item_identifier: Any
    """
    The offending item's effective id, its title where its id is what is refused, or
    ``None`` when the plan itself holds the value.
    """

    text_value: TextValue
    """
    The value that is no text.
    """

    written: Any
    """
    What YAML read it as.
    """

    @property
    def prevents_reading(self) -> bool:
        """
        :attr:`ValidationProblem.prevents_reading`, of this problem's value.
        """
        return True

    def error_message(self) -> str:
        item = (
            "" if self.item_identifier is None else f", item {self.item_identifier!r}"
        )
        return (
            f"plan {self.plan_identifier!r}{item}: {self.text_value.key.key} is not "
            f"text (YAML reads it as {type(self.written).__name__}): "
            f"{self.text_value.wanted}"
        )


@dataclass(kw_only=True)
class PlanPartProblem(ValidationProblem):
    """
    A problem with a key of a plan, or of an entry of one of its lists.
    """

    plan_identifier: Any
    """
    The offending plan's id, as loaded, ``None`` when it has none.
    """

    key: ManifestKey
    """
    The offending key.
    """

    listed: ManifestKey | None
    """
    The key of the list whose entry holds :attr:`key`, ``None`` for the plan's own.
    """

    @property
    def prevents_reading(self) -> bool:
        """
        :attr:`ValidationProblem.prevents_reading`, of this problem's value.
        """
        return True

    @property
    def subject(self) -> str:
        """
        :return: The plan and the key, as a message names them.
        """
        within = "" if self.listed is None else f"an entry of {self.listed.key}: "
        return f"plan {self.plan_identifier!r}: {within}{self.key.key}"


@dataclass(kw_only=True)
class MissingManifestKey(PlanPartProblem):
    """
    A key every plan, or every entry of a list, holds is left out.
    """

    def error_message(self) -> str:
        return f"{self.subject} is missing"


@dataclass(kw_only=True)
class UnreadableValue(PlanPartProblem):
    """
    A value of a kind that neither the rules nor the site build can read.
    """

    written: Any
    """
    What the manifest holds.
    """

    def error_message(self) -> str:
        return f"{self.subject} cannot be read as {type(self.written).__name__}"


@dataclass(kw_only=True)
class MalformedRepositoryName(ValidationProblem):
    """
    A ``default_repository`` that is missing or no ``owner/name``, or an item's
    ``repository`` that is no ``owner/name``.
    """

    plan_identifier: Any
    """
    The offending plan's id, as loaded.
    """

    item_identifier: Any
    """
    The offending item's effective id, as loaded, ``None`` for the plan's default.
    """

    written: str | None
    """
    What the manifest holds, ``None`` when it holds nothing.
    """

    @property
    def prevents_reading(self) -> bool:
        """
        :attr:`ValidationProblem.prevents_reading`, of this problem's value.
        """
        return True

    def error_message(self) -> str:
        subject = (
            f"plan {self.plan_identifier!r}: {ManifestKey.DEFAULT_REPOSITORY.key}"
            if self.item_identifier is None
            else f"item {self.item_identifier!r}: {ManifestKey.REPOSITORY.key}"
        )
        if not self.written:
            return f"{subject} is missing or empty: write it as owner/name"
        return f"{subject} {self.written!r} is not owner/name"


@dataclass(kw_only=True)
class UnreadablePullRequestNumber(ValidationProblem):
    """
    An item's ``pull_request_number`` is no number the site build takes.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    number: Any
    """
    What is written as the number.
    """

    plan_identifier: Any = field(default=None, compare=False)
    """
    The id of the plan holding the item, as loaded.
    """

    @property
    def prevents_reading(self) -> bool:
        """
        :attr:`ValidationProblem.prevents_reading`, of this problem's value.
        """
        return True

    def error_message(self) -> str:
        written = (
            reprlib.repr(self.number)
            if isinstance(self.number, str)
            else f"read by YAML as {type(self.number).__name__}"
        )
        return (
            f"plan {self.plan_identifier!r}, item {self.item_identifier!r} has "
            f"{ManifestKey.PULL_REQUEST_NUMBER.key} {written}: write "
            f"its number alone, above 0, such as 11, or null while it has none"
        )


@dataclass(kw_only=True)
class RemovedItemStillNamed(ValidationProblem):
    """
    A save removes an item that another plan's item still names.
    """

    reference_text: str
    """
    The removed item, as ``<plan-id>/<item-id>``.
    """

    named_by: list[str]
    """
    Each other plan's item naming it, as ``<plan-id>/<item-id>``.
    """

    def error_message(self) -> str:
        return f"{self.reference_text!r} is removed but still named by {self.named_by}"

    def suggest_correction(self) -> str:
        """
        :meth:`ValidationProblem.suggest_correction`, for the plans still naming the
        item.
        """
        return (
            "point each of them at the item's new <plan-id>/<item-id>, or drop it "
            "there, and save them before removing it; mark a finished item done instead"
        )


@dataclass(kw_only=True)
class UnknownTrack(ValidationProblem):
    """
    An item's ``track`` doesn't resolve to a declared track.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    track: Any
    """
    Whatever ``track`` actually held.
    """

    @property
    def prevents_reading(self) -> bool:
        """
        :attr:`ValidationProblem.prevents_reading`, of this problem's value.
        """
        return isinstance(self.track, (list, dict, set))

    def error_message(self) -> str:
        return f"item {self.item_identifier!r} has unknown track {self.track!r}"


@dataclass(kw_only=True)
class UnknownStatus(ValidationProblem):
    """
    An item's ``status`` isn't one of :class:`ItemStatus`'s values.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    status: Any
    """
    Whatever ``status`` actually held.
    """

    @property
    def prevents_reading(self) -> bool:
        """
        :attr:`ValidationProblem.prevents_reading`, of this problem's value.
        """
        return True

    def error_message(self) -> str:
        return f"item {self.item_identifier!r} has unknown status {self.status!r}"


@dataclass(kw_only=True)
class UnknownRecommendedModel(ValidationProblem):
    """
    The model an item recorded in place of a difficulty isn't one of
    :class:`ModelAlias`'s values.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    recommended_model: Any
    """
    Whatever ``recommended_model`` actually held.
    """

    def error_message(self) -> str:
        return (
            f"item {self.item_identifier!r} has unknown recommended_model "
            f"{self.recommended_model!r}"
        )


@dataclass(kw_only=True)
class UnknownManifestValue(ValidationProblem):
    """
    A ``kind``, ``focus``, ``size``, ``verdict`` or ``difficulty`` holds a value outside
    those it accepts.
    """

    key: ManifestKey
    """
    The key holding the value.
    """

    value: Any
    """
    Whatever the key actually held.
    """

    item_identifier: str | None
    """
    The offending item's effective id, or ``None`` when the plan itself holds it.
    """

    @property
    def prevents_reading(self) -> bool:
        """
        :attr:`ValidationProblem.prevents_reading`, of this problem's value.
        """
        return self.key in (ManifestKey.KIND, ManifestKey.DIFFICULTY)

    def error_message(self) -> str:
        owner = (
            "the plan" if self.item_identifier is None else repr(self.item_identifier)
        )
        return f"{owner} has unknown {self.key.key} {self.value!r}"


@dataclass(kw_only=True)
class MissingRequiredKey(ValidationProblem):
    """
    A new item lacks a key the playbook requires of new items.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    key: ManifestKey
    """
    The key the item must set.
    """

    def error_message(self) -> str:
        return f"new item {self.item_identifier!r} has no {self.key.key}"

    def suggest_correction(self) -> str:
        """
        :meth:`ValidationProblem.suggest_correction`, for the missing key.
        """
        return (
            f"set {self.key.key} in plan.yaml (see plugin/skills/plan-create/"
            "plan-schema.md), or leave it out of the playbook's new item requirements"
        )


@dataclass(kw_only=True)
class InvalidFocus(ValidationProblem):
    """
    A plan's ``focus`` is not a list of area names, or an item's is neither an area name
    nor a list.
    """

    value: Any
    """
    Whatever ``focus`` actually held.
    """

    item_identifier: str | None
    """
    The offending item's effective id, or ``None`` when the plan itself holds it.
    """

    @property
    def prevents_reading(self) -> bool:
        """
        :attr:`ValidationProblem.prevents_reading`, of this problem's value.
        """
        return self.item_identifier is None

    def error_message(self) -> str:
        owner = (
            "the plan" if self.item_identifier is None else repr(self.item_identifier)
        )
        return f"{owner} has a focus of the wrong shape: {self.value!r}"

    def suggest_correction(self) -> str:
        """
        :meth:`ValidationProblem.suggest_correction`, for the plan's or the item's
        focus.
        """
        if self.item_identifier is None:
            return "write the plan's focus as a list, one area name per entry"
        return "give the item the name of the one area it serves"


@dataclass(kw_only=True)
class MalformedHandoverRecord(ValidationProblem):
    """
    A plan's ``handed_over`` is not a receiver's login with, at most, the address of the
    pull request the plan was offered in.
    """

    value: Any
    """
    Whatever ``handed_over`` actually held.
    """

    def error_message(self) -> str:
        return f"the plan's handed_over cannot be read: {self.value!r}"

    def suggest_correction(self) -> str:
        """
        Unlike :meth:`ValidationProblem.suggest_correction`, says how to write the
        record.
        """
        return (
            "write handed_over as a mapping of receiver_login, the receiver's GitHub "
            "login, and pull_request_url, the address of the handover pull request, if "
            "there is one"
        )


@dataclass(kw_only=True)
class ItemServesSeveralAreas(ValidationProblem):
    """
    An item's ``focus`` lists several areas, where an item serves one.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    areas: list[Any]
    """
    The areas the item's ``focus`` lists.
    """

    def error_message(self) -> str:
        return f"item {self.item_identifier!r} serves several areas: {self.areas!r}"

    def suggest_correction(self) -> str:
        """
        :meth:`ValidationProblem.suggest_correction`, for an item serving several areas.
        """
        return (
            "split the item into one item per area, each doing that area's part of the "
            "work; never drop areas until one is left, which hides work the item still "
            "does"
        )


@dataclass(kw_only=True)
class MissingDifficulty(ValidationProblem):
    """
    A new item carries no ``difficulty``.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    def error_message(self) -> str:
        return f"new item {self.item_identifier!r} has no difficulty"

    def suggest_correction(self) -> str:
        """
        Unlike :meth:`ValidationProblem.suggest_correction`, names the difficulties and
        where one is set.
        """
        return (
            f"judge how hard the item is ({', '.join(ItemDifficulty)}; see "
            "plugin/skills/plan-recommend-models/difficulty.md): set "
            "difficulty in plan.yaml, or pass --difficulty to "
            "basstler.plan.item_bootstrap's record or update"
        )


@dataclass(kw_only=True)
class InvalidDependsOn(ValidationProblem):
    """
    An item's ``depends_on`` isn't a list.

    A plain string is iterable character-by-character in Python, so without this check a
    string ``depends_on`` would silently be misread as one dependency per character
    instead of failing loudly.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    actual_type: type
    """
    The type ``depends_on`` actually held, instead of ``list``.
    """

    @property
    def prevents_reading(self) -> bool:
        """
        :attr:`ValidationProblem.prevents_reading`, of this problem's value.
        """
        return True

    def error_message(self) -> str:
        return f"item {self.item_identifier!r} depends_on must be a list, got {self.actual_type.__name__}"


@dataclass(kw_only=True)
class InvalidBlockers(ValidationProblem):
    """
    An item's ``blockers`` isn't a list.

    A plain string is iterable character-by-character in Python, so without this check a
    string ``blockers`` would silently be misread as one blocker per character instead
    of failing loudly.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    actual_type: type
    """
    The type ``blockers`` actually held, instead of ``list``.
    """

    @property
    def prevents_reading(self) -> bool:
        """
        :attr:`ValidationProblem.prevents_reading`, of this problem's value.
        """
        return True

    def error_message(self) -> str:
        return f"item {self.item_identifier!r} blockers must be a list, got {self.actual_type.__name__}"


@dataclass(kw_only=True)
class InvalidExternalDependencies(ValidationProblem):
    """
    An item's ``external_dependencies`` isn't a list of records of items left out of the
    plan's handover.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    actual: Any
    """
    The list, or the entry of it, that is not what ``external_dependencies`` holds.
    """

    @property
    def prevents_reading(self) -> bool:
        """
        :attr:`ValidationProblem.prevents_reading`, of this problem's value.
        """
        return True

    def error_message(self) -> str:
        return (
            f"item {self.item_identifier!r} external_dependencies must be a list of "
            f"records of the items stacked on, got {self.actual!r}"
        )


@dataclass(kw_only=True)
class InvalidSources(ValidationProblem):
    """
    An item's ``sources`` isn't a list of pages, each with a title and a web address.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    actual: Any
    """
    The list, or the entry of it, that is not what ``sources`` holds.
    """

    @property
    def prevents_reading(self) -> bool:
        """
        :attr:`ValidationProblem.prevents_reading`, of this problem's value.
        """
        return True

    def error_message(self) -> str:
        return (
            f"item {self.item_identifier!r} sources must be a list of pages, each with "
            f"a title, an http or https url and optionally its relevance, got "
            f"{self.actual!r}"
        )


@dataclass(kw_only=True)
class UnknownDependency(ValidationProblem):
    """
    An item's ``depends_on`` names an id that doesn't resolve to another item.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    dependency_identifier: str
    """
    The unresolvable id named in ``depends_on``.
    """

    @property
    def prevents_reading(self) -> bool:
        """
        :attr:`ValidationProblem.prevents_reading`, of this problem's value.
        """
        return not isinstance(self.dependency_identifier, str)

    def error_message(self) -> str:
        return f"item {self.item_identifier!r} depends_on unknown id {self.dependency_identifier!r}"


@dataclass(kw_only=True)
class UnknownDependencyPlan(ValidationProblem):
    """
    An item's ``depends_on`` names a plan that isn't in the plans directory.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    dependency_identifier: str
    """
    The whole reference, as the manifest wrote it.
    """

    def error_message(self) -> str:
        return f"item {self.item_identifier!r} depends_on {self.dependency_identifier!r}, whose plan is not in the plans directory"


@dataclass(kw_only=True)
class SelfPlanReference(ValidationProblem):
    """
    An item's ``depends_on`` qualifies an id with this plan's own id.

    The bare id already names that item, so admitting the qualified form would give one
    edge two spellings.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    dependency_identifier: str
    """
    The whole reference, as the manifest wrote it.
    """

    def error_message(self) -> str:
        return f"item {self.item_identifier!r} depends_on {self.dependency_identifier!r}, which is this plan - name it by its bare id"


@dataclass(kw_only=True)
class ItemDependsOnOwnPlan(ValidationProblem):
    """
    An item's ``depends_on`` names every item of the plan holding it.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    dependency_identifier: str
    """
    The whole reference, as the manifest wrote it.
    """

    def error_message(self) -> str:
        return f"item {self.item_identifier!r} depends_on {self.dependency_identifier!r}, which is the plan holding it - an item can depend on every item of another plan only"


@dataclass(kw_only=True)
class MalformedExperiment(ValidationProblem, SpecificityRule, ABC):
    """
    A plan's or an item's ``experiment`` does not list the questions it answers; each
    subclass is one way it fails to.
    """

    value: Any
    """
    Whatever ``experiment`` actually held.
    """

    item_identifier: str | None
    """
    The offending item's effective id, or ``None`` when the plan itself holds it.
    """

    @classmethod
    def from_experiment(
        cls, *, experiment: Any, item_identifier: str | None
    ) -> MalformedExperiment | None:
        """
        :param experiment: The value a manifest gives ``experiment``.
        :param item_identifier: The item holding it, or ``None`` for the plan.
        :return: What is wrong with the value, or ``None`` when it lists its questions.
        """
        problem = cls.most_applicable(experiment=experiment)
        if problem is None:
            return None
        return problem(value=experiment, item_identifier=item_identifier)

    @classmethod
    def questions_in(cls, *, experiment: Any) -> list[str]:
        """
        :param experiment: The value a manifest gives ``experiment``, ``None`` when it
            gives none.
        :return: The questions it lists, none when it is missing or malformed.
        """
        if experiment is None or cls.most_applicable(experiment=experiment) is not None:
            return []
        return list(experiment)

    @property
    def item_blocker(self) -> str | None:
        """
        The problem and its correction, on an item's experiment; a plan's own leaves the
        plan out, as :meth:`ValidationProblem.item_blocker` does.
        """
        if self.item_identifier is None:
            return None
        return f"{self.error_message()} - {self.suggest_correction()}"

    @classproperty
    @abstractmethod
    def fault(cls) -> str:
        """
        What is wrong with the value, completing "the experiment ...".
        """

    def error_message(self) -> str:
        owner = (
            "the plan" if self.item_identifier is None else repr(self.item_identifier)
        )
        return f"the experiment of {owner}, {self.value!r}, {self.fault}"


@dataclass(kw_only=True)
class ExperimentNotAList(MalformedExperiment):
    """
    The value is a single value, such as ``true`` or one bare question.
    """

    @classproperty
    def fault(cls) -> str:
        return "is not a list of questions"

    @classmethod
    def applies(cls, *, experiment: Any) -> bool:
        return not isinstance(experiment, list)

    def suggest_correction(self) -> str:
        """
        :meth:`ValidationProblem.suggest_correction`, for an experiment that is no list.
        """
        return "write each question the experiment answers as one '- ' entry beneath experiment:"


@dataclass(kw_only=True)
class ExperimentWithoutQuestions(MalformedExperiment):
    """
    The list is empty.
    """

    @classproperty
    def fault(cls) -> str:
        return "lists no question"

    @classmethod
    def applies(cls, *, experiment: Any) -> bool:
        return experiment == []

    def suggest_correction(self) -> str:
        """
        :meth:`ValidationProblem.suggest_correction`, for an experiment with no
        question.
        """
        return "add the question the experiment answers as a '- ' entry, or remove experiment:"


@dataclass(kw_only=True)
class ExperimentQuestionNotText(MalformedExperiment):
    """
    An entry is a number, a list or a mapping.
    """

    @classproperty
    def fault(cls) -> str:
        return "holds a question that is not text"

    @classmethod
    def applies(cls, *, experiment: Any) -> bool:
        return isinstance(experiment, list) and not all(
            isinstance(question, str) for question in experiment
        )

    def suggest_correction(self) -> str:
        """
        :meth:`ValidationProblem.suggest_correction`, for a question that is no text.
        """
        return "write every entry beneath experiment: as the text of one question"


@dataclass(kw_only=True)
class EmptyExperimentQuestion(MalformedExperiment):
    """
    Every entry is text, and one is empty.
    """

    @classproperty
    def fault(cls) -> str:
        return "holds an empty question"

    @classmethod
    def applies(cls, *, experiment: Any) -> bool:
        return (
            isinstance(experiment, list)
            and all(isinstance(question, str) for question in experiment)
            and not all(experiment)
        )

    def suggest_correction(self) -> str:
        """
        :meth:`ValidationProblem.suggest_correction`, for an empty question.
        """
        return "write the question beneath experiment: or remove its empty '- ' entry"


@dataclass(kw_only=True)
class VerdictWithoutExperiment(ValidationProblem):
    """
    An item marked as a verdict depends on no item or plan marked as an experiment.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    def error_message(self) -> str:
        return f"verdict item {self.item_identifier!r} depends_on no experiment - add the experiment item, or {DependencyReferenceSyntax.every_item_of(plan_id='<plan-id>')} for an experiment plan, to its depends_on"


@dataclass(kw_only=True)
class MalformedDependencyReference(ValidationProblem):
    """
    An item's ``depends_on`` entry is neither a bare id, ``<plan-id>/<item-id>`` nor
    ``<plan-id>/*``.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    dependency_identifier: str
    """
    The entry, as the manifest wrote it.
    """

    def error_message(self) -> str:
        return f"item {self.item_identifier!r} depends_on malformed reference {self.dependency_identifier!r}"


@dataclass(kw_only=True)
class MissingPlanDirectory(ValidationProblem):
    """
    An item's ``depends_on`` reaches into another plan, with no plans directory given to
    resolve it against.

    Accepting it unchecked would let a reference nothing can resolve count as satisfied,
    which is the fault this form exists to remove.
    """

    item_identifier: str
    """
    The offending item's effective id.
    """

    dependency_identifier: str
    """
    The reference that could not be resolved.
    """

    def error_message(self) -> str:
        return f"item {self.item_identifier!r} depends_on {self.dependency_identifier!r} in another plan, but no plans directory was given to resolve it against"


@dataclass(kw_only=True)
class UnknownWave(ValidationProblem):
    """
    A track's ``wave`` doesn't resolve to a declared wave.
    """

    track_identifier: str
    """
    The offending track's id.
    """

    wave: Any
    """
    Whatever ``wave`` actually held.
    """

    def error_message(self) -> str:
        return f"track {self.track_identifier!r} has unknown wave {self.wave!r}"


@dataclass(kw_only=True)
class PlanInAnotherRepository(ValidationProblem):
    """
    The plan is saved from a checkout of a repository other than the one its work is
    for.
    """

    plan_identifier: Any
    """
    The plan's id.
    """

    default_repository: Repository
    """
    The repository the plan's work is for, its ``default_repository``.
    """

    checkout_repository: Repository
    """
    The repository the ``origin`` of the checkout saving the plan names.
    """

    def error_message(self) -> str:
        return (
            f"plan {self.plan_identifier!r} is for {self.default_repository} but was "
            f"to be saved from a checkout of {self.checkout_repository}"
        )

    def suggest_correction(self) -> str:
        """
        Unlike :meth:`ValidationProblem.suggest_correction`, names the checkout to save
        from.
        """
        return f"Save the plan from a checkout of {self.default_repository}."


@dataclass(kw_only=True)
class OriginNamesNoRepository(ValidationProblem):
    """
    The ``origin`` of the checkout saving the plan names no ``owner/name``, so the
    repository the plan is for cannot be compared against it.
    """

    origin_url: str
    """
    The URL of ``origin``, as configured; empty when the checkout has no ``origin``.
    """

    def error_message(self) -> str:
        return CredentialRedaction.from_environment().redacted(
            text=f"this checkout's origin {self.origin_url!r} names no owner/name repository"
        )

    def suggest_correction(self) -> str:
        """
        Unlike :meth:`ValidationProblem.suggest_correction`, names the remote to set.
        """
        return "Set origin to the GitHub URL of the plan's repository."


@dataclass(kw_only=True)
class DependencyCycle(ValidationProblem):
    """
    A ``depends_on`` chain loops back on itself.

    Undetected, a cycle causes affected items to silently disappear from the rendered
    dependency stack instead of being reported.
    """

    cycle_identifiers: list[str]
    """
    The item ids forming the cycle, in order, with the first id repeated at the end to
    show where it closes.
    """

    def error_message(self) -> str:
        return f"depends_on cycle: {' -> '.join(self.cycle_identifiers)}"


@dataclass(kw_only=True)
class PlanValidationError(CommandFailure, DataclassException):
    """Raised when a plan.yaml fails schema validation - see plan-schema.md."""

    @classproperty
    def exit_code(cls) -> ManifestToolsExitCode:
        """:return: The status this kind of error ends a command with."""
        return ManifestToolsExitCode.INVALID_MANIFEST

    problems: list[ValidationProblem]
    """
    Every problem found, so a broken manifest is reported in one pass rather than one
    problem at a time.
    """

    def error_message(self) -> str:
        return "; ".join(problem.error_message() for problem in self.problems)

    def suggest_correction(self) -> str:
        return "; ".join(
            correction
            for correction in (
                problem.suggest_correction() for problem in self.problems
            )
            if correction
        )


# %% handing plans over


@dataclass(kw_only=True)
class PlanOutsideHandoverError(DataclassException, ValueError):
    """
    Raised when a handed-over plan depends on an item of a plan the handover leaves out,
    which the receiver could then never resolve.
    """

    plan_identifier: str
    """
    The handed-over plan holding the dependency.
    """

    missing_plan_identifiers: tuple[str, ...]
    """
    Every plan its items depend on that the handover leaves out.
    """

    def error_message(self) -> str:
        return (
            f"plan {self.plan_identifier!r} depends on items of plans the handover "
            f"leaves out: {', '.join(self.missing_plan_identifiers)}"
        )

    def suggest_correction(self) -> str:
        return (
            "Hand those plans over together with it, or pass "
            f"{PlanHandoverOption.WITHOUT_DEPENDENCIES} to hand it over alone."
        )


@dataclass(kw_only=True)
class HandoverPlanCycleError(DataclassException, ValueError):
    """
    Raised when handed-over plans depend on each other in a cycle, so no plan can be
    saved before the others it names.
    """

    plan_identifiers: tuple[str, ...]
    """
    The handed-over plans.
    """

    def error_message(self) -> str:
        return (
            "the handed-over plans depend on each other in a cycle: "
            f"{', '.join(self.plan_identifiers)}"
        )

    def suggest_correction(self) -> str:
        return (
            "Move the items that close the cycle into one plan, then hand the plans "
            "over again."
        )


@dataclass(kw_only=True)
class PlanAlreadyTrackedError(DataclassException, FileExistsError):
    """
    Raised when the receiving notes branch already holds a plan the handover carries.
    """

    plan_identifier: str
    """
    The plan both hold.
    """

    def error_message(self) -> str:
        return f"the notes branch already holds plan {self.plan_identifier!r}"

    def suggest_correction(self) -> str:
        return (
            "Import into a notes branch without that plan, or edit the plan that is "
            "there instead of importing it again."
        )


@dataclass(kw_only=True)
class HandoverPullRequestNotChosenError(DataclassException, LookupError):
    """
    Raised when the open handover pull requests of a repository do not settle which to
    take over: none is open, the one asked for is not, or several are and neither one
    nor all of them was asked for.
    """

    repository: Repository
    """
    The repository the handover pull requests were looked for on.
    """

    offered: tuple[PullRequestReference, ...]
    """
    Every handover pull request open there.
    """

    requested_number: int | None
    """
    The pull request asked for, ``None`` when none was.
    """

    def error_message(self) -> str:
        offered = "".join(
            f"\n  #{pull_request.number}: {pull_request.url}"
            for pull_request in self.offered
        )
        if not self.offered:
            return f"{self.repository.full_name} has no open handover pull request"
        if self.requested_number is not None:
            return (
                f"#{self.requested_number} is no open handover pull request on "
                f"{self.repository.full_name}; open there:{offered}"
            )
        return (
            f"{self.repository.full_name} has {len(self.offered)} open handover pull "
            f"requests:{offered}"
        )

    def suggest_correction(self) -> str:
        if not self.offered:
            return (
                "Ask the sender to offer the plans to this repository with "
                "'basstler plan-handover offer', or import the directory they sent."
            )
        return (
            f"Take them all over with {PlanHandoverOption.ALL}, or name the one to "
            f"take over with {PlanHandoverOption.PULL_REQUEST}."
        )


@dataclass(kw_only=True)
class PlanStillNamedError(DataclassException, ValueError):
    """
    Raised when a plan to be removed from the notes branch holds an item that a plan
    staying there still depends on.
    """

    plan_identifier: str
    """
    The plan to be removed.
    """

    named_by: tuple[str, ...]
    """
    Every item staying on the notes branch that depends on one of its items, as ``<plan-
    id>/<item-id>``.
    """

    def error_message(self) -> str:
        return (
            f"plan {self.plan_identifier!r} is still depended on by "
            f"{', '.join(self.named_by)}"
        )

    def suggest_correction(self) -> str:
        return (
            "Drop those dependencies, or remove the plans holding them together with "
            "it."
        )


# %% model scale tables


@dataclass(kw_only=True)
class HasOwnScaleName(Mixin):
    """
    Adds the name a setting picks a person's own scale by.
    """

    own_scale_name: str
    """
    The value of ``scale`` that stands beside a table.
    """


@dataclass(kw_only=True)
class ChoicesWithoutValueError(DataclassException, ValueError):
    """
    Raised when a scale setting writes ``choices`` without a table.
    """

    def error_message(self) -> str:
        return "choices has no value: write the table under it"

    def suggest_correction(self) -> str:
        return ""


@dataclass(kw_only=True)
class DifficultyWithoutChoiceError(DataclassException, ValueError):
    """
    Raised when a person's own model table leaves a difficulty out.
    """

    difficulties: tuple[ItemDifficulty, ...]
    """
    Every difficulty the table has no model and effort for.
    """

    def error_message(self) -> str:
        return f"no model and effort for: {', '.join(self.difficulties)}"

    def suggest_correction(self) -> str:
        return ""


@dataclass(kw_only=True)
class ChoicesNotMatchingScaleError(HasOwnScaleName, DataclassException, ValueError):
    """
    Raised when a scale setting gives a table beside a named scale, or picks its own
    scale without giving one.
    """

    def error_message(self) -> str:
        return f"choices must be given exactly when scale is {self.own_scale_name}"

    def suggest_correction(self) -> str:
        return ""


@dataclass(kw_only=True)
class ModelScaleTableMissingError(HasOwnScaleName, DataclassException, ValueError):
    """
    Raised when a file given as a person's own model table holds no table.
    """

    table_file: Path
    """
    The file that was given.
    """

    def error_message(self) -> str:
        return f"{self.table_file} holds no table of your own"

    def suggest_correction(self) -> str:
        return (
            f"Write `scale: {self.own_scale_name}` and, under `choices:`, a `model` "
            "and an `effort` for every difficulty."
        )
