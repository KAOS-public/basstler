"""
The rows an orchestrator's board stores, as its page writes them.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any
from urllib.parse import urlsplit

from pydantic import Field, FiniteFloat

from basstler.json_model import RawValueReader, ValidatedJSONModel
from basstler.regular_expression import Separator

# %% web addresses


class SplitWebAddress(RawValueReader):
    """
    Refuses a text no web address can be read from, such as one with an open bracket.
    """

    def read(self, *, value: Any) -> Any:
        if isinstance(value, str):
            urlsplit(value)
        return value


# %% days


class IsoDay(RawValueReader):
    """
    Reads a day or time as ISO 8601 writes it, also one without dashes as a number.
    """

    def read(self, *, value: Any) -> Any:
        return None if value is None else datetime.fromisoformat(str(value))


# %% the board itself


class BoardLink(ValidatedJSONModel):
    """
    A page a board links to, such as another board.
    """

    title: str
    """
    What the link says.
    """

    url: Annotated[str, SplitWebAddress()]
    """
    The page's address.
    """


class BoardDescription(ValidatedJSONModel):
    """
    What a board says of itself and of the boards beside it.
    """

    title: str
    """
    The board's title.
    """

    boards: tuple[BoardLink, ...] = ()
    """
    Every board of the same person, the board itself included.
    """


# %% the items


class ItemKind(StrEnum):
    """
    What an item of a board is to the person.
    """

    REVIEW = "review"
    """
    A pull request ready for the person's review.
    """

    DECISION = "decision"
    """
    A question only the person answers.
    """

    HOLD = "hold"
    """
    Work that cannot go on for a reason its note gives.
    """

    RUNNING = "running"
    """
    Work a session is doing.
    """

    QUEUE = "queue"
    """
    Work not started yet, which some boards write as ``queued``.
    """

    DONE = "done"
    """
    Finished work.
    """

    NOT_KNOWN = "not known"
    """
    Any other kind: only the board itself tells what the item is.
    """

    @classmethod
    def _missing_(cls, value: object) -> ItemKind | None:
        """
        :param value: A kind no member has.
        :return: The kind it is another name of, ``None`` for what is no text.
        """
        if not isinstance(value, str):
            return None
        return cls.QUEUE if value == "queued" else cls.NOT_KNOWN

    @property
    def needs_the_person(self) -> bool:
        """
        Whether the item waits for the person's answer.
        """
        return self in (ItemKind.REVIEW, ItemKind.DECISION)

    @property
    def may_need_the_person(self) -> bool:
        """
        Whether the item waits for the person's answer, or cannot be said not to.
        """
        return self.needs_the_person or self is ItemKind.NOT_KNOWN


class AnswerOption(ValidatedJSONModel):
    """
    One answer a question offers.
    """

    text: str
    """
    The answer in words.
    """

    key: str = ""
    """
    What an orchestrator reads the answer by.
    """

    recommended: bool = False
    """
    Whether the orchestrator recommends it.
    """


class BoardItem(ValidatedJSONModel):
    """
    One item of a board.

    The fields from :attr:`asked` on are ones today's boards do not write yet.
    """

    kind: ItemKind
    """
    What the item is to the person.
    """

    title: str
    """
    The item in one line.
    """

    order: FiniteFloat = 0
    """
    The item's place on its own board, the lowest first.
    """

    url: Annotated[str | None, SplitWebAddress()] = None
    """
    The pull request, issue or page the item is about.
    """

    note: str | None = None
    """
    What the person has to know to act on the item.
    """

    options: tuple[AnswerOption, ...] = ()
    """
    The answers a question offers.
    """

    links: tuple[BoardLink, ...] = ()
    """
    Further pages to read about the item.
    """

    asked: Annotated[datetime | None, IsoDay()] = None
    """
    When the item first waited for the person.
    """

    lines: int | None = Field(default=None, ge=0)
    """
    How many lines a pull request changes.
    """

    minutes: FiniteFloat = Field(default=0, ge=0)
    """
    How many minutes the person needs to try something out before answering.
    """

    matter: str | None = None
    """
    A name two boards give the same question, so it is asked once.
    """

    worked_on: bool | None = None
    """
    Whether a session works on an item on hold; ``False`` when it would stand still
    even if all it waits for were done.
    """


# %% the answers


class BoardAnswer(ValidatedJSONModel):
    """
    The person's answer to an item: an option it offers, a note, or both.
    """

    option: str = ""
    """
    The key of the chosen option, empty when none was chosen.
    """

    note: str = ""
    """
    What the person wrote beside or instead of an option.
    """

    @property
    def is_empty(self) -> bool:
        """
        Whether the row holds no answer at all.
        """
        return not (self.option or self.note)

    def in_words(self, *, options: tuple[AnswerOption, ...]) -> str:
        """
        :param options: The answers the item offers.
        :return: What the person answered, an option by its text where the item has it.
        """
        texts = (option.text for option in options if option.key == self.option)
        chosen = next(texts, self.option)
        return ": ".join(part for part in (chosen, self.note) if part)


# %% the map


class StepStatus(StrEnum):
    """
    Where a step of a map stands.
    """

    DONE = "done"
    """
    Finished.
    """

    RUNNING = "running"
    """
    A session is doing it.
    """

    YOU = "you"
    """
    It waits for the person.
    """

    NEXT = "next"
    """
    It is the next to start.
    """

    WAITING = "waiting"
    """
    It cannot start yet.
    """

    DROPPED = "dropped"
    """
    It will not be done.
    """

    @property
    def is_finished(self) -> bool:
        """
        Whether nothing is left to do for the step.
        """
        return self in (StepStatus.DONE, StepStatus.DROPPED)

    @property
    def is_held_by_what_comes_before(self) -> bool:
        """
        Whether the step cannot go on before the steps it comes after.
        """
        return self in (StepStatus.YOU, StepStatus.NEXT, StepStatus.WAITING)


class OneOrSeveralNames(RawValueReader):
    """
    Reads names written as a list, or as one text with commas between them.
    """

    def read(self, *, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        names = (name.strip() for name in value.split(Separator.COMMA.value))
        return tuple(name for name in names if name)


class MapStep(ValidatedJSONModel):
    """
    One step of a map: a piece of work and what it comes after.
    """

    identifier: Annotated[str, Field(alias="id")]
    """
    The step's name within its map.
    """

    title: str
    """
    The step in one line.
    """

    status: StepStatus
    """
    Where the step stands.
    """

    after: Annotated[tuple[str, ...], OneOrSeveralNames()] = ()
    """
    The names of the steps that have to be finished first.
    """

    note: str | None = None
    """
    What there is to know of the step.
    """

    url: Annotated[str | None, SplitWebAddress()] = None
    """
    The pull request, issue or page the step is about.
    """


class BoardMap(ValidatedJSONModel):
    """
    One map of a board: the steps on the way to one end.
    """

    steps: tuple[Any, ...] = ()
    """
    The steps as written, each read as a :class:`MapStep` on its own.
    """


# %% the document a row is stored in


class StoredDocument(ValidatedJSONModel):
    """
    A row as a board's storage exports it.
    """

    identifier: Annotated[str, Field(alias="id")]
    """
    The row's name within its collection, or its path from the storage's root.
    """

    data: dict[str, Any] | None = None
    """
    The row itself, ``None`` where the export left it out.
    """

    updated_at: datetime | None = Field(default=None, alias="updatedAt")
    """
    When the row was last written.
    """

    @property
    def name(self) -> str:
        """
        The row's name within its collection.
        """
        return self.identifier.rpartition("/")[2]


class ExportSummary(ValidatedJSONModel):
    """
    What an export says of the rows it holds, beside or before them.
    """

    next_cursor: Annotated[str, Field(alias="nextCursor")]
    """
    Where the rows not exported yet start, empty when these are all.
    """


class ExportPage(ValidatedJSONModel):
    """
    An export whose rows are all in one document.
    """

    docs: tuple[Any, ...]
    """
    The exported rows.
    """

    next_cursor: str = Field(default="", alias="nextCursor")
    """
    Where the rows not exported yet start, empty when these are all.
    """
