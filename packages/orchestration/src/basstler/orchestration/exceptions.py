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


# %% the refusal


@dataclass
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


@dataclass
class ModeReservedToOwner(DataclassException, PermissionError):
    """
    Raised when someone other than the notes repository's owner sets a mode only the
    owner may set.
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

    def error_message(self) -> str:
        return (
            f"only the owner of the notes repository {self.notes_repository} may set"
            f" {self.repository} to {self.mode}; this session works as {self.login}"
        )

    def suggest_correction(self) -> str:
        return (
            f"ask the owner of {self.notes_repository} to set the mode, or set"
            f" {OrchestrationMode.PRODUCTION}, which anyone may"
        )
