"""
A look at the work of the owner's lists alone, between two looks at everything.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Set
from dataclasses import dataclass, replace
from datetime import date
from functools import cached_property

from basstler.github.account import GitHubAccount
from basstler.github.issue import DatedIssue
from basstler.github.pull_request_state import PullRequestRecord
from basstler.github.repository import (
    IssueReference,
    PullRequestReference,
    Repository,
)
from basstler.github.rest_models import WrittenReviewComment
from basstler.plan.dependencies import ItemReference
from basstler.plan_site.work_observation.state_gathering import (
    PlannedPiece,
    StateGathering,
)
from basstler.recommender.observations import (
    Observations,
    ObservedWork,
    PaperDay,
    SentReview,
)
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.work_reference import WorkReference, WorkReferenceText


@dataclass(frozen=True, kw_only=True)
class ListedWorkLook(StateGathering):
    """
    A look at the work of the lists that is not over, at the work of no plan the page
    showed last and at the issues that go first; everything else stays as the last look
    at everything saw it.
    """

    def observations(self) -> Observations:
        """
        :meth:`StateGathering.observations`, as of the last look at everything but for
        the work looked at.
        """
        previous = self.look.previous
        if not self.listed_works and not self.priority_issue_authors:
            return previous
        seen = super().observations()
        return replace(
            previous,
            works=self._works_with(seen=seen.works),
            sent_reviews=self._reviews_with(seen=seen.sent_reviews),
            waiting_pull_requests=self._waiting_with(seen=seen.waiting_pull_requests),
            merges_by_others=tuple(
                {
                    merged.reference: merged
                    for merged in (*previous.merges_by_others, *seen.merges_by_others)
                }.values()
            ),
            priority_issues=seen.priority_issues,
        )

    # %% what is looked at

    @cached_property
    def listed_works(self) -> frozenset[WorkReference]:
        """
        What the lists held and the work of no plan the page showed last, without what
        was seen to be over.
        """
        last_day = max((entry.last_day for entry in self.shown.entries), default=None)
        shown = (
            *(task.work for day in self.shown.days for task in day.tasks),
            *(
                entry.work
                for entry in self.shown.entries
                if isinstance(entry.work, IssueReference) and entry.last_day == last_day
            ),
        )
        work_by_name = self.look.previous.work_by_name
        return frozenset(
            work
            for work in shown
            if (seen := work_by_name.get(self._name_of(work=work))) is None
            or seen.certain_end is None
        )

    @staticmethod
    def _name_of(*, work: WorkReference) -> str:
        """
        :param work: A piece of work.
        :return: Its name in lower case.
        """
        return WorkReferenceText().caseless_name_of(reference=work)

    @cached_property
    def works_looked_at(self) -> frozenset[WorkReference]:
        """
        Each of :attr:`listed_works`, a pull request of a plan's item as that item.
        """
        return frozenset(
            self._reference_by_pull_request.get(self._pull_request_of(work=work), work)
            for work in self.listed_works
        )

    @cached_property
    def pull_requests_looked_at(self) -> frozenset[PullRequestReference]:
        """
        The issues and pull requests among :attr:`works_looked_at` that are of no plan,
        either as a pull request.
        """
        return frozenset(
            PullRequestReference(repository=work.repository, number=work.number)
            for work in self.works_looked_at
            if isinstance(work, IssueReference)
        )

    @cached_property
    def pieces_looked_at(self) -> tuple[PlannedPiece, ...]:
        """
        :attr:`StateGathering.pieces_looked_at`, those of the lists alone.
        """
        return tuple(
            piece for piece in self.pieces if piece.reference in self.works_looked_at
        )

    @cached_property
    def dropped_looked_at(self) -> tuple[ItemReference, ...]:
        """
        :attr:`StateGathering.dropped_looked_at`, those of the lists alone.
        """
        return tuple(
            reference
            for reference in super().dropped_looked_at
            if reference in self.works_looked_at
        )

    @property
    def repositories_looked_at(self) -> Iterable[Repository]:
        """
        :attr:`StateGathering.repositories_looked_at`, those of the lists, and all of
        them when an account's issues go first, which may be in any.
        """
        return (
            *(super().repositories_looked_at if self.priority_issue_authors else ()),
            *(piece.repository for piece in self.pieces_looked_at),
            *(reference.repository for reference in self.pull_requests_looked_at),
            *(reference.repository for reference in self._review_days_by_pull_request),
        )

    @cached_property
    def _record_by_pull_request(self) -> dict[PullRequestReference, PullRequestRecord]:
        """
        What GitHub says now of each pull request looked at that can be read.
        """
        self._read_together(references=self.pull_requests_looked_at)
        return {
            reference: record
            for reference in self.pull_requests_looked_at
            if self.pull_requests.read_failure_of(repository=reference.repository)
            is None
            and (record := self.pull_requests.pull_request(reference=reference))
            is not None
        }

    def merges_looked_at(
        self, *, repository: Repository
    ) -> dict[PullRequestReference, PullRequestRecord]:
        """
        :meth:`StateGathering.merges_looked_at`, those of the lists alone.
        """
        return {
            reference: record
            for reference, record in self._record_by_pull_request.items()
            if reference.repository == repository
            and record.merged_at is not None
            and record.merged_at >= self._first_counted_merge
        }

    def waiting_looked_at(
        self, *, repository: Repository, owner: GitHubAccount
    ) -> dict[PullRequestReference, PullRequestRecord]:
        """
        :meth:`StateGathering.waiting_looked_at`, those of the lists alone.
        """
        return {
            reference: record
            for reference, record in self._record_by_pull_request.items()
            if reference.repository == repository and record.waits_for(reviewer=owner)
        }

    def issues_among(
        self, *, repository: Repository, awaited: Set[IssueReference]
    ) -> Iterator[DatedIssue]:
        """
        :meth:`StateGathering.issues_among`, those of the lists alone, each read on its
        own.
        """
        issues = self.look.simultaneous_calls.answers(
            call=lambda reference: self.pull_requests.issue(reference=reference),
            items=tuple(
                reference
                for reference in awaited
                if reference.repository == repository and reference in self.listed_works
            ),
        )
        return (issue for issue in issues if issue is not None)

    def candidates_for_priority(
        self, *, repository: Repository
    ) -> Iterator[DatedIssue]:
        """
        :meth:`StateGathering.candidates_for_priority`, read by who opened them.
        """
        for author in self.priority_issue_authors:
            yield from self.pull_requests.open_issues_opened_by(
                author=author, repository=repository
            )

    def comments_looked_at(
        self, *, repository: Repository
    ) -> tuple[WrittenReviewComment, ...]:
        """
        :meth:`StateGathering.comments_looked_at`, none: a comment outside a review a
        list asked for waits for the look at everything.
        """
        return ()

    @cached_property
    def _review_days_by_pull_request(self) -> dict[PullRequestReference, set[date]]:
        """
        :attr:`StateGathering._review_days_by_pull_request`, of :attr:`works_looked_at`.
        """
        return {
            reference: days
            for reference, days in super()._review_days_by_pull_request.items()
            if reference in self.pull_requests_looked_at
            or self._reference_by_pull_request.get(reference) in self.works_looked_at
        }

    def _paper_days(self) -> Iterator[PaperDay]:
        """
        :meth:`StateGathering._paper_days`, those known already.
        """
        yield from self.look.previous.paper_days

    # %% what is kept

    def _works_with(
        self, *, seen: tuple[ObservedWork, ...]
    ) -> tuple[ObservedWork, ...]:
        """
        :param seen: The work seen now.
        :return: It with the work of the last look that was not looked at.
        """
        names = {self._name_of(work=work) for work in self.works_looked_at}
        kept = (
            work for work in self.look.previous.works if work.work_name not in names
        )
        return tuple({work.work_name: work for work in (*kept, *seen)}.values())

    def _reviews_with(self, *, seen: tuple[SentReview, ...]) -> tuple[SentReview, ...]:
        """
        :param seen: The reviews read now.
        :return: They with those read before, which say nothing any more of the newest
            commit of a pull request read now.
        """
        kept = (
            replace(
                review,
                covers_newest_commit=review.covers_newest_commit
                and self._pull_request_of(work=review.pull_request)
                not in self._listed_reviews,
            )
            for review in self.look.previous.sent_reviews
        )
        return tuple(
            {review.distinguishing_name: review for review in (*kept, *seen)}.values()
        )

    def _waiting_with(
        self, *, seen: tuple[SeenPullRequest, ...]
    ) -> tuple[SeenPullRequest, ...]:
        """
        :param seen: The waiting pull requests read now.
        :return: They with those of the last look that were not looked at.
        """
        kept = (
            waiting
            for waiting in self.look.previous.waiting_pull_requests
            if waiting.reference not in self.pull_requests_looked_at
        )
        return tuple(
            {waiting.reference: waiting for waiting in (*kept, *seen)}.values()
        )
