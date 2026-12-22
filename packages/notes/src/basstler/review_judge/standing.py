"""
How much each criterion matters to the owner, counted over every comment that raises it.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial
from itertools import batched
from typing import Annotated

from pydantic import ConfigDict

from basstler.json_model import ValidatedJSONModel
from basstler.review_criteria.evidence import CommentLink, CommentUrl
from basstler.review_judge.concerns import Concern, ConcernSubject
from basstler.review_judge.exceptions import UnknownAnswerReferenceError
from basstler.review_judge.language_model import LanguageModel, ModelQuestion
from basstler.review_judge.owner_comments import OwnerReview
from basstler.review_judge.prompts import JudgeTemplate

# %% the model's answer


class SortedConcern(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    The criteria one concern falls under.
    """

    concern_number: int
    """
    The concern's number in the question.
    """

    criteria: tuple[str, ...]
    """
    Their names, the closest first; none when no criterion asks for it.
    """


class SortedConcerns(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    Every concern that falls under a criterion.
    """

    concerns: tuple[SortedConcern, ...]
    """
    The concerns; one left out falls under none.
    """


# %% the count


class CriterionStanding(ValidatedJSONModel):
    """
    How often and how strongly the owner raised one criterion.
    """

    name: str
    """
    The criterion's name.
    """

    subject: ConcernSubject
    """
    What most of its weight is about.
    """

    weight: int
    """
    The sum of its comments' :attr:`ConcernReach.weight`.
    """

    raised_on_others_work: int
    """
    How many comments raise it on pull requests somebody else opened.
    """

    raised_on_own_work: int
    """
    How many comments raise it on the owner's own pull requests.
    """

    pull_request_count: int
    """
    On how many pull requests it was raised.
    """

    evidence: tuple[Annotated[CommentLink, CommentUrl()], ...]
    """
    Those comments, the ones of the widest reach first.
    """

    @classmethod
    def count(
        cls,
        name: str,
        concerns: Sequence[Concern],
        reviews: Mapping[CommentLink, OwnerReview],
    ) -> CriterionStanding:
        """
        :param name: The criterion's name.
        :param concerns: The concerns falling under it, at least one.
        :param reviews: The review each comment was written in.
        :return: Its standing.
        """
        weight_by_subject: Counter[ConcernSubject] = Counter()
        for concern in concerns:
            weight_by_subject[concern.subject] += concern.reach.weight
        [(subject, _)] = weight_by_subject.most_common(1)
        written_in = [reviews[concern.comment] for concern in concerns]
        own = sum(review.is_own_work for review in written_in)
        return cls(
            name=name,
            subject=subject,
            weight=weight_by_subject.total(),
            raised_on_others_work=len(concerns) - own,
            raised_on_own_work=own,
            pull_request_count=len({review.pull_request for review in written_in}),
            evidence=tuple(
                concern.comment
                for concern in sorted(
                    concerns, key=lambda concern: concern.reach.weight, reverse=True
                )
            ),
        )


# %% sorting


@dataclass(frozen=True)
class ConcernSorter:
    """
    Finds the criteria each concern falls under, and counts them.
    """

    model: LanguageModel
    """
    Sorts the concerns.
    """

    concerns_at_once: int = 120
    """
    How many concerns are shown in one question.
    """

    questions_at_once: int = 6
    """
    How many questions are asked side by side.
    """

    def standings(
        self,
        questions: Mapping[str, str],
        concerns: Sequence[Concern],
        reviews: Sequence[OwnerReview],
    ) -> list[CriterionStanding]:
        """
        :param questions: What each criterion asks, by its name.
        :param concerns: The concerns to sort; one without a sentence falls under none.
        :param reviews: The reviews their comments were written in.
        :return: The standing of each criterion a concern falls under, the heaviest
            first.
        :raises UnknownAnswerReferenceError: If the model names a criterion or concern
            it was not shown.
        """
        stated = [concern for concern in concerns if concern.concern is not None]
        with ThreadPoolExecutor(self.questions_at_once) as executor:
            answers = executor.map(
                partial(self._sort, questions), batched(stated, self.concerns_at_once)
            )
            by_criterion: defaultdict[str, list[Concern]] = defaultdict(list)
            for answer in answers:
                for name, concern in answer:
                    by_criterion[name].append(concern)
        written_in = {
            comment.link: review for review in reviews for comment in review.comments
        }
        return sorted(
            (
                CriterionStanding.count(name, members, written_in)
                for name, members in by_criterion.items()
            ),
            key=lambda standing: standing.weight,
            reverse=True,
        )

    def _sort(
        self, questions: Mapping[str, str], concerns: Sequence[Concern]
    ) -> list[tuple[str, Concern]]:
        """
        :param questions: See :meth:`standings`.
        :param concerns: As many concerns as one question shows.
        :return: Each criterion's name beside a concern falling under it.
        :raises UnknownAnswerReferenceError: See :meth:`standings`.
        """
        answer = self.model.answer(
            ModelQuestion(
                f"sorting {len(concerns)} concerns",
                JudgeTemplate.SORTING_INSTRUCTIONS.render(questions=questions),
                JudgeTemplate.CONCERNS.render(concerns=concerns),
                SortedConcerns,
            )
        )
        pairs = []
        for entry in answer.concerns:
            if not 1 <= entry.concern_number <= len(concerns):
                raise UnknownAnswerReferenceError(str(entry.concern_number), "concern")
            for name in dict.fromkeys(entry.criteria):
                if name not in questions:
                    raise UnknownAnswerReferenceError(name, "criterion")
                pairs.append((name, concerns[entry.concern_number - 1]))
        return pairs
