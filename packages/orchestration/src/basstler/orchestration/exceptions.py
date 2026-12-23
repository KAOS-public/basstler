"""
The ways what the orchestration commands are given can be refused.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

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


# %% the boards of an inbox


@dataclass(kw_only=True)
class NoBoardFound(DataclassException, ValueError):
    """
    Raised when the folders given to an inbox hold no exported board.
    """

    folders: tuple[Path, ...]
    """
    The folders looked in.
    """

    def error_message(self) -> str:
        names = ", ".join(folder.as_posix() for folder in self.folders)
        return f"no exported board in {names}"

    def suggest_correction(self) -> str:
        return (
            "give a folder with one folder a board, holding its collections as "
            "items.jsonl, map.jsonl, board.jsonl and answers.jsonl"
        )
