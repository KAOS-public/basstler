"""
Testing the judge on reviews the owner already made, learning only from older ones.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial

from basstler.github.repository import PullRequestReference, Repository
from basstler.review_comments.records import PullRequestReviewRecord
from basstler.review_criteria.catalogue import CriterionWording
from basstler.review_judge.change import ChangeReader
from basstler.review_judge.comparison import Comparison, ReviewComparer
from basstler.review_judge.judgement_log import JudgementLog
from basstler.review_judge.judging import BriefEntry, Judge, JudgeBrief
from basstler.review_judge.language_model import LanguageModel
from basstler.review_judge.learning import CatalogueLearner
from basstler.review_judge.owner_comments import OwnerComment, OwnerCommentReader
from basstler.review_judge.reviewed_pull_request import ReviewedPullRequestReader
from basstler.review_judge.store import JudgeStore

# %% the split


@dataclass(frozen=True)
class HeldOutReviews:
    """
    One owner's reviews, split at a moment into those learned from and those tested on.
    """

    learned_from: tuple[OwnerComment, ...]
    """
    What the owner wrote before the moment.
    """

    held_out: dict[PullRequestReference, tuple[OwnerComment, ...]]
    """
    The comments of each pull request the owner first commented on at or after it.
    """

    @classmethod
    def split_at(
        cls,
        moment: datetime,
        records: Iterable[PullRequestReviewRecord],
        reader: OwnerCommentReader,
        until: datetime | None = None,
    ) -> HeldOutReviews:
        """
        :param moment: The moment splitting them.
        :param records: The saved review threads.
        :param reader: Reads the owner's comments out of them.
        :param until: Leaves out the pull requests first commented on from then on.
        :return: The split. A pull request reviewed on both sides is not tested on, and
            only what was written before the moment is learned from.
        """
        saved = tuple(records)
        every_comment = {
            record.pull_request: tuple(reader.comments_of(record)) for record in saved
        }
        return cls(
            tuple(reader.comments_of_every(saved, before=moment)),
            {
                pull_request: comments
                for pull_request, comments in sorted(
                    every_comment.items(),
                    key=lambda reviewed: reviewed[0].number,
                )
                if comments
                and comments[0].written_at >= moment
                and (until is None or comments[0].written_at < until)
            },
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

    repository: Repository
    """
    The repository the reviews were made in.
    """

    reviews: HeldOutReviews
    """
    What is learned from and what is tested on.
    """

    model: LanguageModel
    """
    Learns, judges and compares.
    """

    changes: ChangeReader
    """
    Reads the held-out changes.
    """

    reviewed: ReviewedPullRequestReader
    """
    Reads at which commit each was reviewed and what was decided on it.
    """

    store: JudgeStore
    """
    Keeps what this test learned, predicted and compared, apart from the judge's own
    store.
    """

    judgements_at_once: int = field(default=6, kw_only=True)
    """
    How many pull requests are judged side by side.
    """

    stand_in_count: int = field(default=10, kw_only=True)
    """
    How many of the proposals with the most evidence stand in for the criteria the owner
    would have confirmed.
    """

    def learn(self) -> JudgeBrief:
        """
        :return: What the judge judges by once it learned from the older reviews; kept
            proposals are used again.
        """
        repository_set = self.store.of_repository(self.repository)
        if not repository_set.criterion_proposals:
            learned = CatalogueLearner(self.model).learn(self.reviews.learned_from)
            repository_set.replace_proposals(learned.criteria, learned.decision_kinds)
            repository_set.replace_habits(learned.habits)
        by_evidence = sorted(
            repository_set.criterion_proposals,
            key=lambda proposal: len(proposal.evidence),
            reverse=True,
        )
        return JudgeBrief.from_store(
            self.store,
            self.repository,
            self.reviews.learned_from,
            [proposal.name for proposal in by_evidence[: self.stand_in_count]],
        )

    def run(self, brief: JudgeBrief, now: datetime) -> list[Comparison]:
        """
        :param brief: What to judge by.
        :param now: When the test runs.
        :return: How each held-out pull request came out; one already compared in
            :attr:`store` is not judged again.
        """
        with ThreadPoolExecutor(self.judgements_at_once) as executor:
            return list(
                executor.map(
                    partial(self._test_on, brief, now),
                    self.reviews.held_out.keys(),
                    self.reviews.held_out.values(),
                )
            )

    def _test_on(
        self,
        brief: JudgeBrief,
        now: datetime,
        pull_request: PullRequestReference,
        comments: Sequence[OwnerComment],
    ) -> Comparison:
        """
        :param brief: What to judge by.
        :param now: When the test runs.
        :param pull_request: A held-out pull request.
        :param comments: What the owner wrote on it.
        :return: How it came out.
        """
        log = JudgementLog(self.store.of_repository(self.repository))
        kept = log.comparison(pull_request.number)
        if kept is not None:
            return kept
        reviewed = self.reviewed.first_reviewed(pull_request, comments)
        judgement = log.judgement(pull_request.number)
        if judgement is None:
            change = self.changes.read(pull_request, reviewed.commit)
            judgement = Judge(self.model, self.changes, brief).judge(change, now)
            log.keep_judgement(judgement)
        comparison = ReviewComparer(self.model).compare(
            judgement, reviewed.comments, self.reviewed.decision_records(pull_request)
        )
        log.keep_comparison(comparison)
        return comparison
