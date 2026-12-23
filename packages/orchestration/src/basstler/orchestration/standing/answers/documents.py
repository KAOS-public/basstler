"""
The user's answers on a board, as the tool listing its database's documents gives them.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cached_property
from hashlib import sha256
from typing import Annotated, Any, Self

from pydantic import ConfigDict, Field

from basstler.orchestration.standing.outside_text import OutsideJSONModel, OutsideText
from basstler.orchestration.standing.paged_reading import ReadPage
from basstler.orchestration.standing.transcript import ToolCall

ANSWERS_COLLECTION = "answers"
"""
The collection of a board's database the user's answers are kept in.
"""

MARK_LENGTH = 8
"""
How many characters tell two versions of one answer apart.
"""

# %% one answer


class AnswerContent(OutsideJSONModel, config=ConfigDict(extra="forbid")):
    """
    What the user answered, in the one form this program knows.
    """

    option: str
    """
    The option chosen.
    """

    note: str | None = None
    """
    What the user added.
    """

    at: str | None = None
    """
    When it was answered.
    """


class AnswerVersion(OutsideJSONModel):
    """
    One version of an answer of the user.
    """

    board: str
    """
    The board it was given on.
    """

    item_identifier: str
    """
    The board's item answered.
    """

    mark: str
    """
    What tells this version from every other one, an answer deleted and given again
    included.
    """

    @property
    def reference(self) -> str:
        """
        What the version is confirmed as handled by.
        """
        return f"{OutsideText(self.item_identifier).single_line}:{self.mark}"


class AnswerDocument(OutsideJSONModel):
    """
    One answer as the board's database holds it.
    """

    item_identifier: Annotated[str, Field(alias="id")]
    """
    The board's item answered.
    """

    version: Any = None
    """
    How often the answer was written since it was last deleted.
    """

    updated_at: Annotated[Any, Field(alias="updatedAt")] = None
    """
    When it was written.
    """

    data: Any = None
    """
    The answer.
    """

    is_too_large: Annotated[bool, Field(alias="tooLarge")] = False
    """
    Whether the tool left :attr:`data` out.
    """

    @property
    def content(self) -> AnswerContent | None:
        """
        What the user answered, ``None`` when it has another form.
        """
        return AnswerContent.read_or_none(data=self.data)

    @property
    def raw_text(self) -> str:
        """
        The answer's data as it was given.
        """
        return json.dumps(self.data, ensure_ascii=False)

    def version_on(self, *, board: str) -> AnswerVersion:
        """
        :param board: The board it was given on.
        :return: Which version of which answer it is.
        """
        written = json.dumps(
            [self.version, self.updated_at, self.data, self.is_too_large],
            sort_keys=True,
        )
        return AnswerVersion(
            board=board,
            item_identifier=self.item_identifier,
            mark=sha256(written.encode()).hexdigest()[:MARK_LENGTH],
        )


# %% a page of answers


class AnswerListArguments(OutsideJSONModel):
    """
    What the answers were asked for by.
    """

    board: Annotated[str, Field(alias="slug")]
    """
    The board's artifact.
    """

    collection: str
    """
    The collection read.
    """

    cursor: str | None = None
    """
    The page asked for, empty or ``None`` for the first.
    """


class AnswerListSummary(OutsideJSONModel):
    """
    What precedes the answers of a page.
    """

    next_cursor: Annotated[str | None, Field(alias="nextCursor")]
    """
    What the next page is asked for by, empty or ``None`` on the last one.
    """

    count: int | None = None
    """
    How many answers the page holds.
    """

    documents: Annotated[list[Any], Field(alias="docs")] = Field(default_factory=list)
    """
    The answers it holds itself, none in every result seen so far.
    """


@dataclass(frozen=True, kw_only=True)
class AnswerPage(ReadPage):
    """
    One page of a board's answers.
    """

    board: str
    """
    The board read.
    """

    summary: AnswerListSummary | None
    """
    What preceded the answers, ``None`` when it could not be read.
    """

    documents: tuple[AnswerDocument, ...]
    """
    The answers that could be read.
    """

    @classmethod
    def from_call(cls, *, call: ToolCall) -> Self | None:
        """
        :param call: A call listing documents.
        :return: The page it answered, ``None`` when it did not ask for answers.
        """
        arguments = AnswerListArguments.read_or_none(data=call.use.arguments)
        if arguments is None or arguments.collection != ANSWERS_COLLECTION:
            return None
        objects = call.read.objects
        summary = AnswerListSummary.read_or_none(data=objects[0]) if objects else None
        listed = [*summary.documents, *objects[1:]] if summary else objects
        documents = tuple(
            document
            for document in (AnswerDocument.read_or_none(data=data) for data in listed)
            if document
        )
        return cls(
            asked_for_by=arguments.cursor or None,
            read_at=call.at,
            is_damaged=call.read.is_damaged
            or summary is None
            or len(documents) < len(listed)
            or len(documents) < (summary.count or 0),
            board=arguments.board,
            summary=summary,
            documents=documents,
        )

    @property
    def next_page_key(self) -> str | None:
        """
        :attr:`ReadPage.next_page_key`, as the summary names it.
        """
        return (self.summary and self.summary.next_cursor) or None

    @cached_property
    def missing_answer_count(self) -> int:
        """
        How many answers the page counts but does not show.
        """
        counted = (self.summary and self.summary.count) or 0
        return max(counted - len(self.documents), 0)
