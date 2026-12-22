"""
The concern behind each of the owner's comments: what it is about and how much of the
change it is about.
"""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from enum import StrEnum
from itertools import batched
from typing import Annotated

from pydantic import ConfigDict

from basstler.json_model import ValidatedJSONModel
from basstler.review_criteria.evidence import CommentLink, CommentUrl
from basstler.review_judge.exceptions import UnknownAnswerReferenceError
from basstler.review_judge.language_model import LanguageModel, ModelQuestion
from basstler.review_judge.owner_comments import OwnerComment
from basstler.review_judge.prompts import JudgeTemplate

# %% what a comment is about


class ConcernSubject(StrEnum):
    """
    What a comment is about.
    """

    CONCEPT_AND_DESIGN = "concept and design"
    """
    How the solution works, how its concepts are modelled, reused and extended, and what
    it can and cannot do.
    """

    CODE_QUALITY = "code quality"
    """
    How the code inside that design is written, tested and typed.
    """

    WORDING = "wording"
    """
    Names, docstrings, documentation and messages.
    """


class ConcernReach(StrEnum):
    """
    How much of a change a comment is about.
    """

    WHOLE_CHANGE = "whole change"
    """
    Its approach, or how its parts fit together or with the rest of the project.
    """

    ONE_UNIT = "one class or function"
    """
    What a class, a function or a section is for or how it works.
    """

    ONE_LINE = "one line"
    """
    A name, a type, an expression or a sentence.
    """

    @property
    def weight(self) -> int:
        """
        How much a comment of this reach counts: one on the whole change as much as ten
        on a line.
        """
        return {
            ConcernReach.WHOLE_CHANGE: 10,
            ConcernReach.ONE_UNIT: 3,
            ConcernReach.ONE_LINE: 1,
        }[self]


class CommentReading(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    What a model reads in one comment.
    """

    concern: str | None
    """
    What the owner wants of any change, in one sentence, ``None`` when the comment holds
    nothing that could come back.
    """

    subject: ConcernSubject
    """
    What it is about.
    """

    reach: ConcernReach
    """
    How much of the change it is about.
    """


class NumberedCommentReading(CommentReading):
    """
    What a model reads in one of the comments it was shown.
    """

    comment_number: int
    """
    The comment's number in the question.
    """


class CommentReadings(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    What a model reads in every comment it was shown.
    """

    readings: tuple[NumberedCommentReading, ...]
    """
    One reading per comment.
    """


class Concern(CommentReading):
    """
    The concern behind one comment, kept so that no comment is read twice.
    """

    comment: Annotated[CommentLink, CommentUrl()]
    """
    The comment.
    """


# %% reading them


@dataclass(frozen=True)
class ConcernReader:
    """
    Reads the concern behind each comment.
    """

    model: LanguageModel
    """
    Reads the comments.
    """

    comments_at_once: int = 40
    """
    How many comments are shown in one question.
    """

    questions_at_once: int = 6
    """
    How many questions are asked side by side.
    """

    quoted_line_count: int = 8
    """
    How many lines of the commented code the model is shown.
    """

    def read(self, comments: Sequence[OwnerComment]) -> list[Concern]:
        """
        :param comments: The owner's comments.
        :return: The concern behind each, in their order.
        :raises UnknownAnswerReferenceError: If the model skips a comment or reads one
            it was not shown.
        """
        with ThreadPoolExecutor(self.questions_at_once) as executor:
            return [
                concern
                for concerns in executor.map(
                    self._read_batch, batched(comments, self.comments_at_once)
                )
                for concern in concerns
            ]

    def _read_batch(self, comments: Sequence[OwnerComment]) -> list[Concern]:
        """
        :param comments: As many comments as one question shows.
        :return: The concern behind each, in their order.
        :raises UnknownAnswerReferenceError: See :meth:`read`.
        """
        answer = self.model.answer(
            ModelQuestion(
                f"reading {len(comments)} comments",
                JudgeTemplate.CONCERN_INSTRUCTIONS.render(),
                JudgeTemplate.COMMENTS.render(
                    comments=comments, quoted_line_count=self.quoted_line_count
                ),
                CommentReadings,
            )
        )
        readings = {reading.comment_number: reading for reading in answer.readings}
        if sorted(readings) != list(range(1, len(comments) + 1)):
            raise UnknownAnswerReferenceError(str(sorted(readings)), "comments")
        return [
            Concern(
                concern=readings[number].concern,
                subject=readings[number].subject,
                reach=readings[number].reach,
                comment=comment.link,
            )
            for number, comment in enumerate(comments, start=1)
        ]
