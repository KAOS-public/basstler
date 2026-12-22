"""
The ways the text a delegation is built from can be refused.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from krrood.exceptions import DataclassException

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
