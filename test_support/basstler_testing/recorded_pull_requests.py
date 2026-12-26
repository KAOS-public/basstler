"""
A pull request source answering from a fixed record, for tests that must not reach
GitHub.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from basstler.github.account import GitHubAccount
from basstler.github.exceptions import GitHubCallFailed, GitHubUnreachableError
from basstler.github.issue import AuthoredIssue, DatedIssue
from basstler.github.pull_request_source import PullRequestSource
from basstler.github.pull_request_state import (
    ForkLineage,
    PullRequestRecord,
)
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.rest_models import (
    CommitAuthor,
    RestReview,
    WrittenReviewComment,
)
from basstler.github.states import RestPullRequestState

# %% the pull requests GitHub reports

MERGED = PullRequestRecord(
    state=RestPullRequestState.CLOSED,
    merged_at=datetime(2026, 11, 1, tzinfo=UTC),
)
"""
A pull request GitHub reports merged.
"""

OPEN = PullRequestRecord(state=RestPullRequestState.OPEN)
"""
A pull request GitHub reports still open.
"""

# %% recorded pull request state


@dataclass(kw_only=True)
class RecordedPullRequestSource(PullRequestSource):
    """
    Pull request state answered from a fixed record, noting every lookup made.
    """

    records: dict[PullRequestReference, PullRequestRecord] = field(default_factory=dict)
    """
    The pull requests that exist, by reference.
    """

    issue_urls: dict[PullRequestReference, str] = field(default_factory=dict)
    """
    The issue pages that exist, by repository and number.
    """

    read_failures: dict[Repository, GitHubCallFailed] = field(default_factory=dict)
    """
    Why each repository whose pull requests cannot be read cannot be.
    """

    issue_refusals: dict[Repository, GitHubCallFailed] = field(default_factory=dict)
    """
    Why each repository whose issues cannot be listed refuses them.
    """

    fork_lineages: dict[Repository, ForkLineage] = field(default_factory=dict)
    """
    What each repository that is a fork was forked from.
    """

    issues: dict[Repository, list[AuthoredIssue]] = field(default_factory=dict)
    """
    The open issues of each repository that has any.
    """

    dated_issues: dict[Repository, list[DatedIssue]] = field(default_factory=dict)
    """
    The issues and pull requests, open and closed, of each repository that has any.
    """

    reading_account: GitHubAccount | None = None
    """
    The account GitHub is read with, ``None`` when it is unknown.
    """

    unsent_comment_counts: dict[PullRequestReference, int] = field(default_factory=dict)
    """
    How many comments the reading account holds back on each pull request that has any.
    """

    commit_authors_by_reference: dict[PullRequestReference, frozenset[CommitAuthor]] = (
        field(default_factory=dict)
    )
    """
    Who wrote the commits of each pull request.
    """

    review_comments: dict[Repository, tuple[WrittenReviewComment, ...]] = field(
        default_factory=dict
    )
    """
    The comments posted on the pull requests of each repository that has any.
    """

    reviews: dict[PullRequestReference, list[RestReview]] = field(default_factory=dict)
    """
    The reviews of each pull request that has any, oldest first.
    """

    looked_up: list[PullRequestReference] = field(default_factory=list)
    """
    Every pull request asked for, in order.
    """

    reviews_looked_up: list[PullRequestReference] = field(default_factory=list)
    """
    Every pull request whose reviews were asked for, in order.
    """

    def pull_request(
        self, *, reference: PullRequestReference
    ) -> PullRequestRecord | None:
        self.looked_up.append(reference)
        return self.records.get(reference)

    def issue_url(self, *, repository: Repository, number: int) -> str | None:
        return self.issue_urls.get(
            PullRequestReference(repository=repository, number=number)
        )

    def read_failure_of(self, *, repository: Repository) -> GitHubCallFailed | None:
        """
        :meth:`PullRequestSource.read_failure_of`, answered from :attr:`read_failures`.
        """
        return self.read_failures.get(repository)

    def issue_refusal_of(self, *, repository: Repository) -> GitHubCallFailed | None:
        """
        :meth:`PullRequestSource.issue_refusal_of`, answered from
        :attr:`issue_refusals`.
        """
        return self.issue_refusals.get(repository)

    def fork_lineage_of(self, *, repository: Repository) -> ForkLineage | None:
        """
        :meth:`PullRequestSource.fork_lineage_of`, answered from :attr:`fork_lineages`.
        """
        return self.fork_lineages.get(repository)

    def open_issues(self, *, repository: Repository) -> list[AuthoredIssue]:
        """
        :meth:`PullRequestSource.open_issues`, answered from :attr:`issues`.
        """
        return self.issues.get(repository, [])

    def unsent_comment_count(self, *, reference: PullRequestReference) -> int:
        """
        :meth:`PullRequestSource.unsent_comment_count`, answered from
        :attr:`unsent_comment_counts`.
        """
        return self.unsent_comment_counts.get(reference, 0)

    def reviews_of(self, *, repository: Repository, number: int) -> list[RestReview]:
        """
        :meth:`PullRequestSource.reviews_of`, answered from :attr:`reviews`.
        """
        reference = PullRequestReference(repository=repository, number=number)
        self.reviews_looked_up.append(reference)
        return self.reviews.get(reference, [])

    def review_comments_of(
        self, *, reference: PullRequestReference
    ) -> tuple[WrittenReviewComment, ...]:
        """
        :meth:`PullRequestSource.review_comments_of`, answered from
        :attr:`review_comments`.
        """
        return tuple(
            comment
            for comment in self.review_comments.get(reference.repository, ())
            if comment.pull_request_number == reference.number
        )

    def review_comments_since(
        self, *, repository: Repository, moment: datetime
    ) -> tuple[WrittenReviewComment, ...]:
        """
        :meth:`PullRequestSource.review_comments_since`, answered from
        :attr:`review_comments`.
        """
        return tuple(
            comment
            for comment in self.review_comments.get(repository, ())
            if comment.sent_at >= moment
        )

    def waiting_for(
        self, *, reviewer: GitHubAccount, repository: Repository
    ) -> dict[PullRequestReference, PullRequestRecord]:
        """
        :meth:`PullRequestSource.waiting_for`, answered from :attr:`records`.
        """
        return {
            reference: record
            for reference, record in self.records.items()
            if reference.repository == repository
            and record.waits_for(reviewer=reviewer)
        }

    def commit_authors(
        self, *, reference: PullRequestReference
    ) -> frozenset[CommitAuthor] | None:
        """
        :meth:`PullRequestSource.commit_authors`, answered from
        :attr:`commit_authors_by_reference`.
        """
        return self.commit_authors_by_reference.get(reference)

    def merged_since(
        self, *, repository: Repository, moment: datetime
    ) -> dict[PullRequestReference, PullRequestRecord]:
        """
        :meth:`PullRequestSource.merged_since`, answered from :attr:`records`.
        """
        return {
            reference: record
            for reference, record in self.records.items()
            if reference.repository == repository
            and record.merged_at is not None
            and record.merged_at >= moment
        }

    def every_issue(self, *, repository: Repository) -> list[DatedIssue]:
        """
        :meth:`PullRequestSource.every_issue`, answered from :attr:`dated_issues`.
        """
        return self.dated_issues.get(repository, [])

    def account(self) -> GitHubAccount | None:
        """
        :meth:`PullRequestSource.account`, answered from :attr:`reading_account`.
        """
        return self.reading_account


# %% an unreachable GitHub


@dataclass(kw_only=True)
class UnreachablePullRequestSource(PullRequestSource):
    """
    A source whose every read gets no answer from GitHub.
    """

    failure: GitHubUnreachableError
    """
    What every read raises.
    """

    def pull_request(
        self, *, reference: PullRequestReference
    ) -> PullRequestRecord | None:
        raise self.failure

    def issue_url(self, *, repository: Repository, number: int) -> str | None:
        raise self.failure
