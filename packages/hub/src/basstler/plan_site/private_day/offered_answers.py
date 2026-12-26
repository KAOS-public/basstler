"""
What the owner can answer on their own day, and the document each answer is stored as.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Field

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel
from basstler.recommender.page_document import PageDocumentNamed
from basstler.recommender.page_documents import (
    AnswerNeed,
    FeedbackAction,
    FeedbackDetail,
    FeedbackDocument,
    HasAnswerTimes,
    PageDay,
    PreferenceDocument,
    QuestionAnswerDocument,
    RemarkDocument,
)
from basstler.recommender.private_inputs import PreferenceDirection
from basstler.recommender.wording import FullDay

CHOSEN_DAY = "{day}"
"""
Stands in a line for the day the owner chose.
"""

# %% how a question is headed


@dataclass(frozen=True, kw_only=True)
class QuestionHeading:
    """
    The title of a question, which says what there is to choose.
    """

    choice: str
    """
    The answers, as a question without its mark.
    """

    subject: str
    """
    What it is about.
    """

    @property
    def text(self) -> str:
        """
        The choice, then the subject between quotation marks.
        """
        return f"{self.choice}: \u201c{self.subject}\u201d?"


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

    replaced: HasAnswerTimes | None = None
    """
    The answer that held in the same document, ``None`` for none.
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
    The line that takes the place of what was answered, with :data:`CHOSEN_DAY` where
    the day the owner chose is named.
    """

    explanation: str = field(default="", kw_only=True)
    """
    What choosing it means, in more words than the button has, or what it asks for.
    """

    needs: AnswerNeed | None = field(default=None, kw_only=True)
    """
    What has to be given with it, ``None`` for nothing.
    """

    @staticmethod
    def line_about(*, title: str, outcome: str) -> str:
        """
        :param title: What the page calls what was answered.
        :param outcome: What the answer does, in sentences.
        :return: The line saying both.
        """
        return f"{title}{' ' if title.endswith('?') else ': '}{outcome}"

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

    def is_complete_with(self, *, given: GivenAnswer) -> bool:
        """
        :param given: What the owner gives.
        :return: Whether that is all the answer needs.
        """
        match self.needs:
            case AnswerNeed.DAY:
                return given.day is not None and given.day >= given.given_on
            case AnswerNeed.SENTENCE:
                return bool((given.sentence or "").strip())
        return True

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

    @abstractmethod
    def line_of(self, *, document: HasAnswerTimes) -> str:
        """
        :param document: A stored document that holds this answer.
        :return: :attr:`confirmation` with what the owner gave.
        """

    @staticmethod
    def _with_sentence(*, line: str, sentence: str | None) -> str:
        """
        :param line: A line.
        :param sentence: What the owner wrote, ``None`` for nothing.
        :return: The line with their words, as they are where they wrote none.
        """
        return f"{line} \u201c{sentence.strip()}\u201d" if sentence else line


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

    def document_of(self, *, given: GivenAnswer) -> FeedbackDocument:
        return FeedbackDocument(
            item=self.item,
            day=self.day,
            action=self.action,
            detail=FeedbackDetail(note=given.sentence),
            at=given.at,
            changed_at=given.changed_at,
        )

    def is_given_by(self, *, document: HasAnswerTimes) -> bool:
        return True

    def line_of(self, *, document: FeedbackDocument) -> str:
        return self._with_sentence(
            line=self.confirmation, sentence=document.detail.note
        )


class OfferedOption(OfferedAnswer):
    """
    One answer to a question.
    """

    option: str
    """
    The option, as the question names it.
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

    def line_of(self, *, document: QuestionAnswerDocument) -> str:
        line = self.confirmation
        if document.day is not None:
            line = line.replace(CHOSEN_DAY, FullDay(day=document.day).text)
        return self._with_sentence(line=line, sentence=document.note)


class OfferedWish(OfferedAnswer):
    """
    A button for more or less of one area. Both of an area share a document, so that
    only one of them holds.
    """

    direction: PreferenceDirection
    """
    Whether more or less of it is wanted.
    """

    area_name: str
    """
    The area, as the policy names it.
    """

    kind: Literal["wish"] = "wish"
    """
    Tells the answer's shape apart in a file.
    """

    @classproperty
    def document_kind(cls) -> type[PreferenceDocument]:
        return PreferenceDocument

    @property
    def identifier(self) -> str:
        return f"{self.path.text}/{self.direction}"

    def document_of(self, *, given: GivenAnswer) -> PreferenceDocument:
        replaced = given.replaced
        return PreferenceDocument(
            text=f"{self.direction} {self.area_name}",
            direction=self.direction,
            area=self.area_name,
            at=given.at,
            changed_at=given.changed_at,
            replaced_direction=(
                replaced.direction
                if isinstance(replaced, PreferenceDocument)
                and replaced.direction != self.direction
                else None
            ),
        )

    def is_given_by(self, *, document: HasAnswerTimes) -> bool:
        return (
            isinstance(document, PreferenceDocument)
            and document.direction == self.direction
        )

    def line_of(self, *, document: PreferenceDocument) -> str:
        return self.confirmation


class OfferedRemark(OfferedAnswer):
    """
    The field for what the owner would change.
    """

    kind: Literal["remark"] = "remark"
    """
    Tells the answer's shape apart in a file.
    """

    @classproperty
    def document_kind(cls) -> type[RemarkDocument]:
        return RemarkDocument

    @property
    def identifier(self) -> str:
        return self.path.text

    def document_of(self, *, given: GivenAnswer) -> RemarkDocument:
        return RemarkDocument(
            text=given.sentence.strip(), at=given.at, changed_at=given.changed_at
        )

    def is_given_by(self, *, document: HasAnswerTimes) -> bool:
        return True

    def line_of(self, *, document: RemarkDocument) -> str:
        return self._with_sentence(line=self.confirmation, sentence=document.text)


AnyOfferedAnswer = Annotated[
    OfferedFeedback | OfferedOption | OfferedWish | OfferedRemark,
    Field(discriminator="kind"),
]
"""
Every answer a day can offer.
"""
