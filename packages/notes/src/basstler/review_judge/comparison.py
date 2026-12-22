"""
Comparing what the judge predicted with what the owner wrote.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated

from pydantic import ConfigDict, Field

from basstler.github.repository import PullRequestReference, Repository
from basstler.github.wire_form import PullRequestNumber
from basstler.json_model import ValidatedJSONModel
from basstler.review_criteria.evidence import CommentLink, CommentUrl
from basstler.review_judge.exceptions import UnknownAnswerReferenceError
from basstler.review_judge.judging import Judgement, SensitiveArea
from basstler.review_judge.language_model import LanguageModel, ModelQuestion
from basstler.review_judge.owner_comments import ChangeSize, OwnerReview
from basstler.review_judge.prompts import JudgeTemplate

# %% how close a prediction came


class Closeness(StrEnum):
    """
    How close the nearest prediction came to something the owner wrote or decided.
    """

    SAME_POINT = "same point"
    """
    It asks for the same thing about the same code: the owner was spared the comment.
    """

    SAME_CONCERN_ELSEWHERE = "same concern elsewhere"
    """
    It raises the concern about other code, or asks for another fix: still a miss.
    """

    NONE = "none"
    """
    No prediction came near.
    """


class ClosestPrediction(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    The prediction nearest to one thing the owner wrote or decided.
    """

    closeness: Closeness
    """
    How near it came.
    """

    prediction_number: int | None
    """
    Its number, ``None`` when none came near.
    """

    reason: str
    """
    What matches, or what is missing.
    """

    @property
    def is_caught(self) -> bool:
        """
        Whether the prediction spared the owner the point.
        """
        return self.closeness is Closeness.SAME_POINT


# %% the model's answer


class CommentMatch(ClosestPrediction):
    """
    The nearest prediction to one of the owner's comments, by its number.
    """

    comment_number: int
    """
    The comment's number in the question.
    """


class DecisionMatch(ClosestPrediction):
    """
    A decision the owner took, and the nearest prediction to it.
    """

    decision: str
    """
    What the owner decided.
    """


class ComparisonDraft(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    Every match the model finds.
    """

    comments: tuple[CommentMatch, ...]
    """
    One match per comment of the owner.
    """

    decisions: tuple[DecisionMatch, ...]
    """
    One match per decision the owner took.
    """

    def ensure_complete(self, comment_count: int, prediction_count: int) -> None:
        """
        :param comment_count: How many comments of the owner were shown.
        :param prediction_count: How many predictions were shown.
        :raises UnknownAnswerReferenceError: If a comment is left out or named twice, or
            a prediction named that was not shown.
        """
        if sorted(match.comment_number for match in self.comments) != list(
            range(1, comment_count + 1)
        ):
            raise UnknownAnswerReferenceError(
                str([match.comment_number for match in self.comments]), "comments"
            )
        for match in (*self.comments, *self.decisions):
            number = match.prediction_number
            if number is not None and not 1 <= number <= prediction_count:
                raise UnknownAnswerReferenceError(str(number), "prediction")


# %% one pull request compared


class CommentOutcome(ClosestPrediction):
    """
    What became of one comment of the owner.
    """

    comment: Annotated[CommentLink, CommentUrl()]
    """
    The comment.
    """

    is_prompted: bool
    """
    See :attr:`OwnerComment.is_prompted`.
    """


class Comparison(ValidatedJSONModel):
    """
    One pull request's predictions beside the owner's review of it.
    """

    pull_request: Annotated[
        PullRequestReference, Field(alias="number"), PullRequestNumber()
    ]
    """
    The pull request.
    """

    sensitive_areas: tuple[SensitiveArea, ...]
    """
    The sensitive areas it touches, as the judge saw them.
    """

    comments: tuple[CommentOutcome, ...]
    """
    What became of each comment of the owner.
    """

    decisions: tuple[DecisionMatch, ...]
    """
    What became of each decision the owner took.
    """

    raised: int
    """
    How many points the judge raised.
    """

    size: ChangeSize
    """
    How big the pull request is.
    """

    def points_matched(self, *closeness: Closeness) -> frozenset[int]:
        """
        :param closeness: How close a match has to be to count.
        :return: The numbers of the points matched that closely by something the owner
            wrote or decided.
        """
        return frozenset(
            match.prediction_number
            for match in (*self.comments, *self.decisions)
            if match.prediction_number is not None and match.closeness in closeness
        )


# %% comparing


@dataclass(frozen=True)
class ReviewComparer:
    """
    Compares judgements with the owner's reviews.
    """

    model: LanguageModel
    """
    Tells whether two wordings make the same point.
    """

    quoted_line_count: int = 12
    """
    How many lines of the commented code the model is shown.
    """

    def compare(
        self,
        judgement: Judgement,
        review: OwnerReview,
        answers: Sequence[str] = (),
    ) -> Comparison:
        """
        :param judgement: What was predicted.
        :param review: What the owner wrote on the pull request.
        :param answers: The posts recording the decisions the owner took on it.
        :return: What was caught, missed and raised without need.
        :raises UnknownAnswerReferenceError: If the model skips a comment of the owner's
            or names a prediction never made.
        """
        comments = review.comments
        draft = self.model.answer(
            ModelQuestion(
                f"comparing #{judgement.pull_request.number}",
                JudgeTemplate.COMPARISON_INSTRUCTIONS.render(),
                JudgeTemplate.COMPARED.render(
                    judgement=judgement,
                    comments=comments,
                    quoted_line_count=self.quoted_line_count,
                    answers=answers,
                ),
                ComparisonDraft,
            )
        )
        draft.ensure_complete(len(comments), len(judgement.points))
        return Comparison(
            pull_request=judgement.pull_request,
            sensitive_areas=judgement.sensitive_areas,
            comments=tuple(
                CommentOutcome(
                    closeness=match.closeness,
                    prediction_number=match.prediction_number,
                    reason=match.reason,
                    comment=comments[match.comment_number - 1].link,
                    is_prompted=comments[match.comment_number - 1].is_prompted,
                )
                for match in sorted(
                    draft.comments, key=lambda match: match.comment_number
                )
            ),
            decisions=draft.decisions,
            raised=len(judgement.points),
            size=review.size,
        )


# %% the report


@dataclass(frozen=True)
class ReviewTally:
    """
    Counts over the pull requests of one row of the report.
    """

    comparisons: tuple[Comparison, ...]
    """
    The pull requests counted.
    """

    def comments(
        self, closeness: Closeness | None = None, is_prompted: bool | None = None
    ) -> int:
        """
        :param closeness: Count only comments the nearest prediction came this close to.
        :param is_prompted: Count only comments the review page worded, or only the
            others.
        :return: How many comments the owner wrote.
        """
        return sum(
            closeness in (None, outcome.closeness)
            and is_prompted in (None, outcome.is_prompted)
            for comparison in self.comparisons
            for outcome in comparison.comments
        )

    def decisions(self, closeness: Closeness | None = None) -> int:
        """
        :param closeness: Count only decisions the nearest prediction came this close
            to.
        :return: How many decisions the owner took.
        """
        return sum(
            closeness in (None, outcome.closeness)
            for comparison in self.comparisons
            for outcome in comparison.decisions
        )

    @property
    def raised(self) -> int:
        """
        How many points the judge raised.
        """
        return sum(comparison.raised for comparison in self.comparisons)

    @property
    def raised_as_the_owner_did(self) -> int:
        """
        How many of them the owner raised or decided too.
        """
        return sum(
            len(comparison.points_matched(Closeness.SAME_POINT))
            for comparison in self.comparisons
        )

    @property
    def raised_alone(self) -> int:
        """
        How many of them nothing the owner wrote or decided is near to.
        """
        return sum(
            comparison.raised
            - len(
                comparison.points_matched(
                    Closeness.SAME_POINT, Closeness.SAME_CONCERN_ELSEWHERE
                )
            )
            for comparison in self.comparisons
        )


@dataclass(frozen=True)
class RepositoryReport:
    """
    What the judge caught, missed and raised without need in one repository.
    """

    repository: Repository
    """
    The repository.
    """

    total: ReviewTally
    """
    Every pull request compared.
    """

    by_area: dict[SensitiveArea | None, ReviewTally]
    """
    The pull requests touching each sensitive area, under ``None`` those touching none.

    A pull request touching several is counted under each.
    """

    by_size: dict[ChangeSize, ReviewTally]
    """
    The pull requests of each size.
    """

    @classmethod
    def from_comparisons(
        cls, comparisons: Iterable[Comparison]
    ) -> tuple[RepositoryReport, ...]:
        """
        :param comparisons: Pull requests compared, of any repositories.
        :return: One report per repository, in the order they first appear.
        """
        compared = tuple(comparisons)
        repositories = dict.fromkeys(
            comparison.pull_request.repository for comparison in compared
        )
        return tuple(
            cls._of_repository(
                repository,
                tuple(
                    comparison
                    for comparison in compared
                    if comparison.pull_request.repository == repository
                ),
            )
            for repository in repositories
        )

    @classmethod
    def _of_repository(
        cls, repository: Repository, comparisons: tuple[Comparison, ...]
    ) -> RepositoryReport:
        """
        :param repository: A repository.
        :param comparisons: Its pull requests compared.
        :return: Its report.
        """
        touched = Counter(
            area
            for comparison in comparisons
            for area in comparison.sensitive_areas or (None,)
        )
        return cls(
            repository,
            ReviewTally(comparisons),
            {
                area: ReviewTally(
                    tuple(
                        comparison
                        for comparison in comparisons
                        if area in (comparison.sensitive_areas or (None,))
                    )
                )
                for area in (*SensitiveArea, None)
                if touched[area]
            },
            {
                size: ReviewTally(
                    tuple(
                        comparison
                        for comparison in comparisons
                        if comparison.size is size
                    )
                )
                for size in ChangeSize
            },
        )

    @property
    def markdown(self) -> str:
        """
        The report as Markdown.
        """
        return JudgeTemplate.COMPARISON_REPORT.render(report=self, closeness=Closeness)
