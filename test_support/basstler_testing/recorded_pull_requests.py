"""
A pull request source answering from a fixed record, for tests that must not reach
GitHub.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime

from basstler.github.account import GitHubAccount
from basstler.github.exceptions import GitHubCallFailed, GitHubUnreachableError
from basstler.github.issue import AuthoredIssue
from basstler.github.pull_request_source import PullRequestSource, RepositoryListing
from basstler.github.pull_request_state import (
    ForkLineage,
    PullRequestRecord,
)
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.repository_visibility import RepositoryVisibility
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

    fork_lineages: dict[Repository, ForkLineage] = field(default_factory=dict)
    """
    What each repository that is a fork was forked from.
    """

    upstream_listings: dict[Repository, dict[str, int]] = field(default_factory=dict)
    """
    The upstream's open pull requests of each fork whose upstream is read, by branch.
    """

    issues: dict[Repository, list[AuthoredIssue]] = field(default_factory=dict)
    """
    The open issues of each repository that has any.
    """

    listing_failures: dict[Repository, dict[RepositoryListing, str]] = field(
        default_factory=dict
    )
    """
    Why each listing of a repository that cannot be read cannot be.
    """

    visibilities: dict[Repository, RepositoryVisibility] = field(default_factory=dict)
    """
    Who can read each repository the source can tell that of.
    """

    reading_account: GitHubAccount | None = None
    """
    The account GitHub is read with, ``None`` when it is unknown.
    """

    personal_accounts: dict[str, GitHubAccount] = field(default_factory=dict)
    """
    The account of each login that belongs to a person and can be read.
    """

    looked_up: list[PullRequestReference] = field(default_factory=list)
    """
    Every pull request asked for, in order.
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

    def fork_lineage_of(self, *, repository: Repository) -> ForkLineage | None:
        """
        :meth:`PullRequestSource.fork_lineage_of`, answered from :attr:`fork_lineages`.
        """
        return self.fork_lineages.get(repository)

    def upstream_pull_requests_of(
        self, *, fork: Repository, lineage: ForkLineage
    ) -> dict[str, int] | None:
        """
        :meth:`PullRequestSource.upstream_pull_requests_of`, answered from
        :attr:`upstream_listings`.
        """
        return self.upstream_listings.get(fork)

    def open_issues(self, *, repository: Repository) -> list[AuthoredIssue]:
        """
        :meth:`PullRequestSource.open_issues`, answered from :attr:`issues`.
        """
        return self.issues.get(repository, [])

    def listing_failures_of(
        self, *, repository: Repository
    ) -> Mapping[RepositoryListing, str]:
        """
        :meth:`PullRequestSource.listing_failures_of`, answered from
        :attr:`listing_failures`.
        """
        return self.listing_failures.get(repository, {})

    def visibility_of(self, *, repository: Repository) -> RepositoryVisibility:
        """
        :meth:`PullRequestSource.visibility_of`, answered from :attr:`visibilities`.
        """
        return self.visibilities.get(repository, RepositoryVisibility.UNREADABLE)

    def account(self) -> GitHubAccount | None:
        """
        :meth:`PullRequestSource.account`, answered from :attr:`reading_account`.
        """
        return self.reading_account

    def personal_account(self, *, login: str) -> GitHubAccount | None:
        """
        :meth:`PullRequestSource.personal_account`, answered from
        :attr:`personal_accounts`.
        """
        return self.personal_accounts.get(login)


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
