"""
The ways the text a delegation is built from, or a change of a repository's mode, can be
refused.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from krrood.exceptions import DataclassException

from basstler.github.repository import Repository
from basstler.orchestration.mode import OrchestrationMode

# %% the shapes required


class DelegationTextShape(StrEnum):
    """
    The shape a text rendered into a delegation must have to stay in its place.
    """

    SESSION_IDENTIFIER = "a session id: session_ followed by letters and digits"
    """
    The id of a cloud session.
    """

    SINGLE_LINE = "one line of text"
    """
    An entry of a list, which cannot add a line or paragraph of its own.
    """


class ModeChangeRefusal(StrEnum):
    """
    Why a mode reserved to the notes repository's owner was refused.
    """

    NOT_THE_OWNER = "GitHub names this session's account neither owner nor admin"
    """
    The account the session works as neither owns nor administers the notes repository,
    or GitHub did not say.
    """

    CLOUD_SESSION = "it runs in a cloud session, which may hold the owner's account"
    """
    The command runs in a Claude Code cloud session, where the owner's account does not
    show the owner is present.
    """


# %% the refusals


@dataclass(kw_only=True)
class MalformedDelegationText(DataclassException, ValueError):
    """
    Raised when a text given to a delegation is not of the shape its place requires.
    """

    text: str
    """
    The text as given.
    """

    shape: DelegationTextShape
    """
    The shape it was required to have.
    """

    def error_message(self) -> str:
        return f"{self.text!r} is not {self.shape}"

    def suggest_correction(self) -> str:
        return f"give {self.shape}"


@dataclass(kw_only=True)
class ModeLooserThanSetting(DataclassException, PermissionError):
    """
    Raised when a delegation is asked for in a mode looser than its repository's
    setting.
    """

    mode: OrchestrationMode
    """
    The mode asked for.
    """

    setting: OrchestrationMode
    """
    The mode the repository's setting allows at most.
    """

    repository: Repository
    """
    The repository the delegation is for.
    """

    def error_message(self) -> str:
        return (
            f"{self.repository} is set to {self.setting}; a delegation may not be"
            f" printed in the looser {self.mode}"
        )

    def suggest_correction(self) -> str:
        return (
            f"leave out the mode, or name {self.setting} or a stricter one; only the"
            " notes repository's owner raises the setting"
        )


@dataclass(kw_only=True)
class ModeReservedToOwner(DataclassException, PermissionError):
    """
    Raised when a session sets a mode only the notes repository's owner or admins may
    set, and cannot show it is one.
    """

    mode: OrchestrationMode
    """
    The mode asked for.
    """

    repository: Repository
    """
    The repository whose mode it was to be.
    """

    notes_repository: Repository | None
    """
    The repository holding the notes branch, ``None`` when its remote names none.
    """

    login: str | None
    """
    The GitHub login the session works as, ``None`` when GitHub did not say.
    """

    reason: ModeChangeRefusal
    """
    Why it was refused.
    """

    def error_message(self) -> str:
        return (
            f"only the owner or an admin of the notes repository {self.notes_repository}"
            " may set"
            f" {self.repository} to {self.mode}: {self.reason}; this session works as"
            f" {self.login}"
        )

    def suggest_correction(self) -> str:
        if self.reason is ModeChangeRefusal.CLOUD_SESSION:
            return (
                "run the command yourself, outside a cloud session, or set"
                f" {OrchestrationMode.PRODUCTION}, which any session may"
            )
        return (
            f"ask the owner or an admin of {self.notes_repository} to set the mode, or set"
            f" {OrchestrationMode.PRODUCTION}, which anyone may"
        )
