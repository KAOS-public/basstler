"""
Testing the judge on reviews the owner already made, learning only from older ones.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import partial
from math import ceil

from basstler.git.commit import GitCommit
from basstler.github.repository import Repository
from basstler.review_criteria.catalogue import CriterionWording
from basstler.review_judge.change import ChangeReader
from basstler.review_judge.comparison import Comparison, ReviewComparer
from basstler.review_judge.judgement_log import JudgementLog
from basstler.review_judge.judging import BriefEntry, Judge, JudgeBrief
from basstler.review_judge.language_model import LanguageModel
from basstler.review_judge.owner_comments import ChangeSize, OwnerReview
from basstler.review_judge.owner_learning import OwnerLearner
from basstler.review_judge.reviewed_pull_request import ReviewedPullRequestReader

# %% the split


@dataclass(frozen=True)
class HeldOutReviews:
    """
    One owner's reviews, split into those learned from and those tested on.
    """

    learned_from: tuple[OwnerReview, ...]
    """
    What the owner wrote before the split, of any repository.
    """

    held_out: tuple[OwnerReview, ...]
    """
    The reviews begun at or after the split of their repository, by date.
    """

    @classmethod
    def split_at(
        cls,
        moments: Mapping[Repository, datetime],
        reviews: Iterable[OwnerReview],
    ) -> HeldOutReviews:
        """
        :param moments: The moment splitting the reviews of each repository.
        :param reviews: The owner's reviews.
        :return: The split.
        """
        learned_from: list[OwnerReview] = []
        held_out: list[OwnerReview] = []
        for review in reviews:
            moment = moments[review.pull_request.repository]
            older = tuple(
                comment for comment in review.comments if comment.written_at < moment
            )
            if older:
                learned_from.append(replace(review, comments=older))
            else:
                held_out.append(review)
        return cls(
            tuple(learned_from),
            tuple(sorted(held_out, key=lambda review: review.comments[0].written_at)),
        )

    @classmethod
    def newest(
        cls,
        reviews: Iterable[OwnerReview],
        share: float,
        untouched_share: float = 0.0,
    ) -> HeldOutReviews:
        """
        :param reviews: The owner's reviews.
        :param share: The share of each repository's reviews to test on.
        :param untouched_share: The share newer than those, neither learned from nor
            tested on, so that a later test can still use them.
        :return: The newest reviews of each repository held out, by when they began.
        """
        by_repository: defaultdict[Repository, list[OwnerReview]] = defaultdict(list)
        for review in sorted(reviews, key=lambda review: review.comments[0].written_at):
            by_repository[review.pull_request.repository].append(review)
        touched = {
            repository: every[: len(every) - ceil(len(every) * untouched_share)]
            for repository, every in by_repository.items()
        }
        return cls.split_at(
            {
                repository: older[-ceil(len(by_repository[repository]) * share)]
                .comments[0]
                .written_at
                for repository, older in touched.items()
            },
            [review for older in touched.values() for review in older],
        )

    def with_fewer_big_ones(self, step: int) -> HeldOutReviews:
        """
        :param step: Which of the big pull requests to keep: one in so many, by date.
        :return: The split, testing on every small pull request and those big ones only.
        """
        big = [review for review in self.held_out if review.size is ChangeSize.BIG]
        kept = {review.pull_request for review in big[::step]}
        return replace(
            self,
            held_out=tuple(
                review
                for review in self.held_out
                if review.size is ChangeSize.SMALL or review.pull_request in kept
            ),
        )


# %% the comparison without anything learned


def brief_without_learning() -> JudgeBrief:
    """
    :return: What a judge that learned nothing judges by: one question any reviewer
        asks.
    """
    wording = CriterionWording(
        question="What would a careful reviewer ask to change or explain?",
        passes_when="a careful reviewer has nothing to say",
        applies_when="always",
    )
    return JudgeBrief((BriefEntry("careful-review", wording, True),), ())


# %% the test


@dataclass(frozen=True)
class Backtest:
    """
    Learns from the older of an owner's reviews and judges the held-out pull requests as
    they were when the owner first commented.
    """

    reviews: HeldOutReviews
    """
    What is learned from and what is tested on.
    """

    learner: OwnerLearner
    """
    Learns from the older reviews, into a store apart from the judge's own.
    """

    model: LanguageModel
    """
    Judges and compares.
    """

    changes: Mapping[Repository, ChangeReader]
    """
    Reads the held-out changes of each repository tested on.
    """

    reviewed: ReviewedPullRequestReader
    """
    Reads what was decided on each.
    """

    judgements_at_once: int = field(default=6, kw_only=True)
    """
    How many pull requests are judged side by side.
    """

    least_chance_in_ten: int = field(default=4, kw_only=True)
    """
    See :attr:`Judge.least_chance_in_ten`.
    """

    stand_in_count: int = field(default=20, kw_only=True)
    """
    How many of the heaviest proposals stand in for the criteria the owner would have
    confirmed.
    """

    def brief_for(self, repository: Repository) -> JudgeBrief:
        """
        :param repository: A repository tested on.
        :return: What its judge judges by once it learned from the older reviews; kept
            proposals are used again.
        """
        store = self.learner.store
        if not store.standings.read():
            self.learner.learn(self.reviews.learned_from)
        asked_there = {
            proposal.name
            for entry_set in (store.general, store.of_repository(repository))
            for proposal in entry_set.criterion_proposals
        }
        heaviest = [
            standing.name
            for standing in store.standings.read()
            if standing.name in asked_there
        ]
        return JudgeBrief.from_store(
            store,
            repository,
            [
                comment
                for review in self.reviews.learned_from
                for comment in review.comments
            ],
            heaviest[: self.stand_in_count],
        )

    def run(
        self, briefs: Mapping[Repository, JudgeBrief], now: datetime
    ) -> list[Comparison]:
        """
        :param briefs: What to judge each repository by; one without a brief is not
            tested on.
        :param now: When the test runs.
        :return: How each held-out pull request came out; one already compared in the
            learner's store is not judged again.
        """
        tested = [
            review
            for review in self.reviews.held_out
            if review.pull_request.repository in briefs
            and review.first_reviewed_commit is not None
        ]
        with ThreadPoolExecutor(self.judgements_at_once) as executor:
            return list(executor.map(partial(self._test_on, briefs, now), tested))

    def _test_on(
        self,
        briefs: Mapping[Repository, JudgeBrief],
        now: datetime,
        review: OwnerReview,
    ) -> Comparison:
        """
        :param briefs: See :meth:`run`.
        :param now: When the test runs.
        :param review: A held-out review.
        :return: How it came out.
        """
        pull_request = review.pull_request
        repository = pull_request.repository
        log = JudgementLog(self.learner.store.of_repository(repository))
        kept = log.comparison(pull_request.number)
        if kept is not None:
            return kept
        judgement = log.judgement(pull_request.number)
        if judgement is None:
            changes = self.changes[repository]
            change = changes.read(pull_request, GitCommit(review.first_reviewed_commit))
            judgement = Judge(
                self.model,
                changes,
                briefs[repository],
                least_chance_in_ten=self.least_chance_in_ten,
            ).judge(change, now)
            log.keep_judgement(judgement)
        comparison = ReviewComparer(self.model).compare(
            judgement,
            replace(review, comments=review.comments_at_first_commit),
            self.reviewed.decision_records(pull_request),
        )
        log.keep_comparison(comparison)
        return comparison
