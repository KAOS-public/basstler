"""
What the owner can answer on their own day, and the document each answer is stored as.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Field

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel
from basstler.recommender.page_document import PageDocumentNamed
from basstler.recommender.page_documents import (
    AnswerNeed,
    FeedbackAction,
    FeedbackDocument,
    HasAnswerTimes,
    PageDay,
    QuestionAnswerDocument,
)

# %% what the owner gives


@dataclass(frozen=True, kw_only=True)
class GivenAnswer:
    """
    What the owner gives with the press of a button.
    """

    given_on: date
    """
    Their day then.
    """

    at: datetime
    """
    When the answer was first given.
    """

    changed_at: datetime | None = None
    """
    When it was given again, ``None`` the first time.
    """

    sentence: str | None = None
    """
    What they wrote, ``None`` for nothing.
    """

    day: date | None = None
    """
    The day they chose, ``None`` for none.
    """


# %% what can be answered


class OfferedAnswer(ValidatedJSONModel, ABC):
    """
    One button that answers something.
    """

    path: PageDocumentNamed
    """
    The document the answer is stored as.
    """

    label: str
    """
    What the button reads.
    """

    confirmation: str
    """
    The line that takes the place of what was answered.
    """

    @classproperty
    @abstractmethod
    def document_kind(cls) -> type[HasAnswerTimes]:
        """
        What the document holds.
        """

    @property
    @abstractmethod
    def identifier(self) -> str:
        """
        The answer's own name among all of a day.
        """

    @abstractmethod
    def is_complete_with(self, *, given: GivenAnswer) -> bool:
        """
        :param given: What the owner gives.
        :return: Whether that is all the answer needs.
        """

    @abstractmethod
    def document_of(self, *, given: GivenAnswer) -> HasAnswerTimes:
        """
        :param given: What the owner gives.
        :return: The answer as it is stored.
        """

    @abstractmethod
    def is_given_by(self, *, document: HasAnswerTimes) -> bool:
        """
        :param document: A stored document that was not taken back.
        :return: Whether it holds this answer.
        """


class OfferedFeedback(OfferedAnswer):
    """
    A button that takes a task out of sight.
    """

    item: str
    """
    The task's document among the recommendations.
    """

    day: PageDay
    """
    The day whose page offers it.
    """

    action: FeedbackAction
    """
    What the button says of the task.
    """

    kind: Literal["feedback"] = "feedback"
    """
    Tells the answer's shape apart in a file.
    """

    @classproperty
    def document_kind(cls) -> type[FeedbackDocument]:
        return FeedbackDocument

    @property
    def identifier(self) -> str:
        return self.path.text

    def is_complete_with(self, *, given: GivenAnswer) -> bool:
        return True

    def document_of(self, *, given: GivenAnswer) -> FeedbackDocument:
        return FeedbackDocument(
            item=self.item,
            day=self.day,
            action=self.action,
            at=given.at,
            changed_at=given.changed_at,
        )

    def is_given_by(self, *, document: HasAnswerTimes) -> bool:
        return True


class OfferedOption(OfferedAnswer):
    """
    One answer to a question.
    """

    option: str
    """
    The option, as the question names it.
    """

    explanation: str = ""
    """
    What choosing it means, in more words than the button has.
    """

    needs: AnswerNeed | None = None
    """
    What has to be given with it, ``None`` for nothing.
    """

    kind: Literal["option"] = "option"
    """
    Tells the answer's shape apart in a file.
    """

    @classproperty
    def document_kind(cls) -> type[QuestionAnswerDocument]:
        return QuestionAnswerDocument

    @property
    def identifier(self) -> str:
        return f"{self.path.text}/{self.option}"

    def is_complete_with(self, *, given: GivenAnswer) -> bool:
        match self.needs:
            case AnswerNeed.DAY:
                return given.day is not None and given.day >= given.given_on
            case AnswerNeed.SENTENCE:
                return bool((given.sentence or "").strip())
        return True

    def document_of(self, *, given: GivenAnswer) -> QuestionAnswerDocument:
        return QuestionAnswerDocument(
            option=self.option,
            note=given.sentence,
            day=given.day,
            at=given.at,
            changed_at=given.changed_at,
        )

    def is_given_by(self, *, document: HasAnswerTimes) -> bool:
        return (
            isinstance(document, QuestionAnswerDocument)
            and document.option == self.option
        )


AnyOfferedAnswer = Annotated[
    OfferedFeedback | OfferedOption, Field(discriminator="kind")
]
"""
Every answer a day can offer.
"""
