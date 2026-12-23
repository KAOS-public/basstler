"""
Data and texts somebody else wrote: read without stopping at what is damaged, and
printed so that they cannot pass for the command's own words.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, TypeAdapter

from basstler.json_model import ValidatedJSONModel

CONTROL_CHARACTER_CATEGORY = "C"
"""
The Unicode category of the characters that show nothing themselves: those controlling a
terminal, changing the writing direction or having no meaning.
"""

# %% data that may be damaged


class OutsideJSONModel(ValidatedJSONModel):
    """
    A model of data that may be damaged or of another form.
    """

    @classmethod
    def read_or_none(cls, *, data: object) -> Self | None:
        """
        :param data: What was found where the model's object belongs.
        :return: The parsed model, ``None`` when the data does not have its form.
        """
        read = TypeAdapter(
            Annotated[cls | object, Field(union_mode="left_to_right")]
        ).validate_python(data)
        return read if isinstance(read, cls) else None


class UnreadablePart(StrEnum):
    """
    Something the command could not read and passed over, with the word for several.
    """

    several: str
    """
    What more than one of them is called.
    """

    def __new__(cls, value: str, several: str) -> Self:
        """
        :param value: What one of them is called.
        :param several: What more than one of them is called.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.several = several
        return member

    TRANSCRIPT_LINE = "line of the transcript", "lines of the transcript"
    """
    A line that is cut, empty or of a form this program does not know.
    """

    SESSION_LIST = "session list", "session lists"
    """
    A page of the sessions.
    """

    SESSION_ROW = "row of the session list", "rows of the session list"
    """
    One session of a list.
    """

    SESSION_EVENTS = "reading of a session's events", "readings of sessions' events"
    """
    A result of listing a session's events, or the newest event in it.
    """

    SESSION_CALL = (
        "message or other call that names no session id",
        "messages or other calls that name no session id",
    )
    """
    A call acting on a session, which one it does not say.
    """

    ANSWERS = "reading of a board's answers", "readings of boards' answers"
    """
    The last reading of a board's answers.
    """

    ANSWER_MEMORY = "memory of handled answers", "memories of handled answers"
    """
    The file remembering which answers were handled, all of which are new again.
    """

    def counted(self, *, count: int) -> str:
        """
        :param count: How many there are.
        :return: The number with the word for it.
        """
        return f"{count} {self if count == 1 else self.several}"


# %% a text in quotation marks


@dataclass(frozen=True)
class OutsideText:
    """
    A text somebody else wrote, printed as data.
    """

    text: str
    """
    The text as written.
    """

    @property
    def single_line(self) -> str:
        """
        The text on one line, without characters that show nothing themselves.
        """
        return "".join(
            character
            for character in " ".join(self.text.split())
            if not unicodedata.category(character).startswith(
                CONTROL_CHARACTER_CATEGORY
            )
        )

    @property
    def quoted(self) -> str:
        """
        The whole text in quotation marks, on one line.
        """
        return json.dumps(self.single_line, ensure_ascii=False)

    def quoted_beginning(self, *, longest: int = 120) -> str:
        """
        :param longest: How many characters are printed.
        :return: The text in quotation marks, with how much of it is left out.
        """
        left = len(self.single_line) - longest
        if left <= 0:
            return self.quoted
        beginning = json.dumps(self.single_line[:longest], ensure_ascii=False)
        return f"{beginning} (and {left} more characters)"
