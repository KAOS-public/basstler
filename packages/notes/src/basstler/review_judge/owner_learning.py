"""
Learning from every review the owner made: reading the concerns, proposing criteria for
them and counting how much each criterion matters.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from basstler.review_judge.concerns import Concern, ConcernReader
from basstler.review_judge.language_model import LanguageModel
from basstler.review_judge.learning import CatalogueLearner, LearnedProposals
from basstler.review_judge.owner_comments import OwnerReview
from basstler.review_judge.standing import ConcernSorter
from basstler.review_judge.store import JudgeStore


@dataclass(frozen=True)
class OwnerLearner:
    """
    Learns from the owner's reviews into a store.
    """

    store: JudgeStore
    """
    Keeps what is learned.
    """

    reading_model: LanguageModel
    """
    Reads the comments and sorts their concerns.
    """

    generalising_model: LanguageModel
    """
    Drafts the criteria.
    """

    def learn(self, reviews: Sequence[OwnerReview]) -> LearnedProposals:
        """
        Keep what the reviews teach in place of every earlier proposal; entries the
        owner answered stay.

        :param reviews: The reviews to learn from.
        :return: What was learned, each criterion citing every comment that raises it.
        :raises UnknownAnswerReferenceError: If a model answers about something it was
            not shown.
        """
        concerns = self._concerns_of(reviews)
        answered = self.store.answered_questions
        drafted = CatalogueLearner(self.generalising_model).learn(concerns, answered)
        standings = ConcernSorter(self.reading_model).standings(
            {
                **answered,
                **{
                    criterion.name: criterion.question for criterion in drafted.criteria
                },
            },
            concerns,
            reviews,
        )
        evidence = {standing.name: standing.evidence for standing in standings}
        learned = replace(
            drafted,
            criteria=tuple(
                replace(criterion, evidence=evidence[criterion.name])
                for criterion in drafted.criteria
                if criterion.name in evidence
            ),
        )
        self.store.replace_learned(learned)
        self.store.standings.write(standings)
        return learned

    def _concerns_of(self, reviews: Sequence[OwnerReview]) -> list[Concern]:
        """
        :param reviews: Reviews.
        :return: The concern behind each of their comments, read now unless the store
            keeps it.
        """
        comments = [comment for review in reviews for comment in review.comments]
        kept = {concern.comment: concern for concern in self.store.concerns.read()}
        unread = [comment for comment in comments if comment.link not in kept]
        read = ConcernReader(self.reading_model).read(unread)
        self.store.concerns.write([*kept.values(), *read])
        kept.update({concern.comment: concern for concern in read})
        return [kept[comment.link] for comment in comments]
