"""
The refusals an item-bootstrap command ends with.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass

from krrood.exceptions import DataclassException

from basstler.class_property import classproperty
from basstler.credential_redaction import CredentialRedaction
from basstler.exit_codes import CommandFailure
from basstler.locations import PluginLocation
from basstler.plan.item_bootstrap.vocabulary import PlanItemBootstrapExitCode
from basstler.plan.model import (
    HandoverRecord,
    ManifestKey,
    PlanDocument,
)

# %% failures


@dataclass(kw_only=True)
class BootstrapError(CommandFailure, DataclassException, ABC):
    """
    Base for every refusal this tool reports, each carrying its own exit status.
    """


@dataclass(kw_only=True)
class UnknownPlanError(BootstrapError):
    """
    Raised when the named plan has no manifest on the personal-notes branch.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.UNKNOWN_PLAN

    plan_identifier: str
    """
    The plan that could not be found.
    """

    manifest_path: str
    """
    Where its manifest was looked for.
    """

    def error_message(self) -> str:
        return (
            f"no plan {self.plan_identifier!r} on the personal-notes branch "
            f"({self.manifest_path} is not there)"
        )

    def suggest_correction(self) -> str:
        return "Run /plan-create to bootstrap it, or check the plan id for a typo."


@dataclass(kw_only=True)
class UnknownItemError(BootstrapError):
    """
    Raised when the named item is absent from an otherwise resolvable plan.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.UNKNOWN_ITEM

    plan_identifier: str
    """
    The plan that was searched.
    """

    item_identifier: str
    """
    The item that is not in it.
    """

    def error_message(self) -> str:
        return f"no item {self.item_identifier!r} in plan {self.plan_identifier!r}"

    def suggest_correction(self) -> str:
        return (
            "If it was moved into another plan, name that plan. Otherwise record the "
            "item first - /add-plan-item decides where new work belongs, and this "
            "tool's record operation writes the entry."
        )


@dataclass(kw_only=True)
class ItemInBracketsError(BootstrapError):
    """
    Raised when the text to edit is written in brackets or braces, or as no list, not
    over lines of its own.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.ITEM_IN_BRACKETS

    line_number: int
    """
    The line of the manifest that text starts on, counted from one.
    """

    def error_message(self) -> str:
        return (
            f"line {self.line_number} of plan.yaml writes items in brackets or braces, "
            "or not as a list, which cannot be edited in place"
        )

    def suggest_correction(self) -> str:
        return (
            "Write each item as '- id: <the id>' with every other field on a line of "
            "its own, save the plan and run the command again."
        )


@dataclass(kw_only=True)
class ItemSharesValueError(BootstrapError):
    """
    Raised when an item to move shares a value with the rest of its manifest through a
    YAML anchor or alias, which reads as nothing in another file.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.ITEM_SHARES_VALUE

    item_identifier: str
    """
    The item to move.
    """

    shared_name: str
    """
    The name the value is shared under.
    """

    def error_message(self) -> str:
        return (
            f"item {self.item_identifier!r} shares the value {self.shared_name!r} with "
            "its plan.yaml through a YAML anchor or alias; nothing was changed"
        )

    def suggest_correction(self) -> str:
        return "Write the value out where it is used, save the plan and run it again."


@dataclass(kw_only=True)
class IncompleteNewItemError(BootstrapError):
    """
    Raised when an item that does not exist yet is recorded without the fields needed to
    write its entry.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.INCOMPLETE_NEW_ITEM

    item_identifier: str
    """
    The item that would have been created.
    """

    missing_keys: tuple[ManifestKey, ...]
    """
    The keys a new entry cannot omit that were not supplied.
    """

    def error_message(self) -> str:
        missing = ", ".join(manifest_key.key for manifest_key in self.missing_keys)
        return (
            f"item {self.item_identifier!r} is not in the plan yet, so recording it "
            f"needs {missing}"
        )

    def suggest_correction(self) -> str:
        return "Pass " + " and ".join(
            f"--{manifest_key.key.replace('_', '-')}"
            for manifest_key in self.missing_keys
        )


@dataclass(kw_only=True)
class BranchAlreadyPublishedError(BootstrapError):
    """
    Raised when the branch to open already exists on the remote, which means work is
    underway and overwriting it would discard someone's commits.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.BRANCH_ALREADY_PUBLISHED

    branch: str
    """
    The branch that is already published.
    """
    remote: str
    """
    The remote carrying it.
    """

    def error_message(self) -> str:
        return CredentialRedaction.from_environment().redacted(
            text=f"branch {self.branch!r} already exists on {self.remote!r} - it is already "
            "being worked, and republishing it would discard those commits"
        )

    def suggest_correction(self) -> str:
        return (
            "Pass --pull-request-number if its pull request already exists, or choose a "
            "branch name that is not taken."
        )


@dataclass(kw_only=True)
class PullRequestDetailsMissingError(BootstrapError):
    """
    Raised when opening the work must create a pull request but was given nothing to
    create it from.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.PULL_REQUEST_DETAILS_MISSING

    item_identifier: str
    """
    The item whose work was being opened.
    """

    def error_message(self) -> str:
        return (
            f"opening {self.item_identifier!r} has to create a pull request, but was "
            "given neither a title nor a body to create one from"
        )

    def suggest_correction(self) -> str:
        return (
            "Pass --pull-request-number for one you already created - which keeps your "
            "identity on it - or --pull-request-title and --pull-request-body."
        )


@dataclass(kw_only=True)
class PullRequestRefusedError(BootstrapError):
    """
    Raised when the remote declines to create the pull request.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.PULL_REQUEST_REFUSED

    detail: str
    """
    What the remote said.
    """

    def error_message(self) -> str:
        return f"the remote refused to create the pull request: {self.detail}"

    def suggest_correction(self) -> str:
        return (
            "The branch is published, so create the pull request yourself and re-run "
            "with --pull-request-number."
        )


@dataclass(kw_only=True)
class PullRequestUnconfirmedError(BootstrapError):
    """
    Raised when the remote does not answer the creation of the pull request, so it may
    or may not exist.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.PULL_REQUEST_UNCONFIRMED

    detail: str
    """
    What stopped the answer.
    """

    def error_message(self) -> str:
        return f"it is not known whether the pull request was created: {self.detail}"

    def suggest_correction(self) -> str:
        return (
            "The branch is published. Look on GitHub for a pull request from it, create "
            "one if there is none, and re-run with --pull-request-number."
        )


@dataclass(kw_only=True)
class PlanSaveRefusedError(BootstrapError):
    """
    Raised when the plan save rejects the edited documents, so nothing was published.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.PLAN_SAVE_REFUSED

    detail: str
    """
    What the plan save printed on its error stream.
    """

    def error_message(self) -> str:
        return f"the plan save refused the edit: {self.detail}"

    def suggest_correction(self) -> str:
        return (
            "Fix what the plan save names and run the command again; after opening, "
            "pass --pull-request-number for the pull request it already created."
        )


@dataclass(kw_only=True)
class PlanNotWrittenError(BootstrapError):
    """
    Raised when a save that reported success left the notes branch without the edit.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.PLAN_NOT_WRITTEN

    plan_identifier: str
    """
    The plan that was meant to be written.
    """
    documents: tuple[PlanDocument, ...]
    """
    The documents the notes branch does not carry the edit to.
    """

    def error_message(self) -> str:
        missing = ", ".join(document.value for document in self.documents)
        return (
            f"the plan save reported success, but plan {self.plan_identifier!r} on the "
            f"personal-notes branch does not carry the edit to {missing}"
        )

    def suggest_correction(self) -> str:
        return (
            "Read the plan off the notes branch before editing it again - another write "
            "may have landed in between."
        )


# %% refused moves


@dataclass(kw_only=True)
class PlanLeftWithoutItemsError(BootstrapError):
    """
    Raised when moving an item would leave its plan without items, which removes the
    plan.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.PLAN_LEFT_WITHOUT_ITEMS

    plan_identifier: str
    """
    The plan the item would leave.
    """

    item_identifier: str
    """
    The item that was to be moved.
    """

    def error_message(self) -> str:
        return (
            f"{self.item_identifier!r} is the last unfinished item of plan "
            f"{self.plan_identifier!r}, so moving it would remove that plan and its "
            "roadmap; nothing was changed"
        )

    def suggest_correction(self) -> str:
        return (
            "Record another item in that plan first. To give the plan up, copy what "
            "you keep of its roadmap, move the item, then save the plan with "
            f"'{ManifestKey.ITEMS.key}: []'."
        )


@dataclass(kw_only=True)
class MovedItemLandedError(BootstrapError):
    """
    Raised when the item to move is finished, so a save drops it instead of moving it.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.MOVED_ITEM_LANDED

    plan_identifier: str
    """
    The plan holding the item.
    """

    item_identifier: str
    """
    The finished item.
    """

    def error_message(self) -> str:
        return (
            f"item {self.item_identifier!r} of plan {self.plan_identifier!r} is done or "
            "its pull request merged, so there is nothing left to move; nothing was "
            "changed"
        )

    def suggest_correction(self) -> str:
        return (
            "Leave it where it is: the next save or session start drops it from its "
            "plan, with every reference to it."
        )


@dataclass(kw_only=True)
class PlanHandedOverError(BootstrapError):
    """
    Raised when an item would leave or join a plan that was handed over, whose receiver
    works on it in notes of their own.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.PLAN_HANDED_OVER

    plan_identifier: str
    """
    The handed-over plan.
    """

    record: HandoverRecord
    """
    To whom it was handed over.
    """

    def error_message(self) -> str:
        return (
            f"plan {self.plan_identifier!r} was handed over to "
            f"{self.record.receiver_login}, whose copy of it a move does not change; "
            "nothing was changed"
        )

    def suggest_correction(self) -> str:
        return (
            f"Ask {self.record.receiver_login} to change it, or, once they gave the "
            f"plan back, remove {ManifestKey.HANDED_OVER.key} from its plan.yaml, save "
            "it and run the command again."
        )


# %% the notes branch and its documents


@dataclass(kw_only=True)
class NotesBranchUnavailableError(BootstrapError):
    """
    Raised when the personal-notes branch cannot be fetched, so there is no plan data to
    read or write.
    """

    @classproperty
    def exit_code(cls) -> PlanItemBootstrapExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanItemBootstrapExitCode.UNKNOWN_PLAN

    detail: str
    """
    Why the fetch failed.
    """

    def error_message(self) -> str:
        return f"could not fetch the personal-notes branch: {self.detail}"

    def suggest_correction(self) -> str:
        return f"Run {PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.path_under_exported_root} first."


@dataclass(kw_only=True)
class PlanAddressUnavailableError(DataclassException, LookupError):
    """
    Raised when a plan has nowhere to be linked: no page on the plan site, and a notes
    remote that names no GitHub repository.
    """

    plan_identifier: str
    """
    The plan's id.
    """

    def error_message(self) -> str:
        return f"plan {self.plan_identifier!r} has no plan site page and no notes repository on GitHub"

    def suggest_correction(self) -> str:
        return (
            "Run /setup-personal-notes, which keeps the notes on a GitHub repository."
        )


@dataclass(kw_only=True)
class TopLevelKeyMissingError(DataclassException, LookupError):
    """
    Raised when a manifest lacks the top-level key a new line is to follow.
    """

    missing_key: ManifestKey
    """
    The key the manifest does not set.
    """

    def error_message(self) -> str:
        return f"the manifest sets no top-level {self.missing_key.key}"

    def suggest_correction(self) -> str:
        return (
            f"Set {self.missing_key.key} in plan.yaml (see "
            "plugin/skills/plan-create/plan-schema.md) and save the plan first."
        )
