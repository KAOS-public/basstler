"""
Where the live state of the pull requests a plan references is read from.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from http import HTTPStatus
from typing import Any

from basstler.github.account import GitHubAccount
from basstler.github.client import (
    GitHubFullClient,
    GitHubResponse,
    GitHubRestClient,
)
from basstler.github.comparison import Comparison
from basstler.github.constants import MergeableState
from basstler.github.exceptions import (
    GitHubCallFailed,
    GitHubRateLimitReached,
    GitHubRequestFailed,
)
from basstler.github.graphql_listing import AttemptedGraphQLRequest, GraphQLListing
from basstler.github.hand_written_lines import HandWrittenLines
from basstler.github.issue import (
    AuthoredIssue,
    DatedIssue,
    IssueListing,
    IssueState,
)
from basstler.github.pull_request_models import (
    OpenPullRequestThreadsResult,
    PullRequestReviewState,
)
from basstler.github.pull_request_record import (
    PullRequestField,
    PullRequestHead,
)
from basstler.github.pull_request_state import (
    ForkLineage,
    LivePullRequests,
    PullRequestRecord,
)
from basstler.github.query_documents import GraphQLDocument, QueryVariable
from basstler.github.repository import (
    HasRepository,
    IssueReference,
    PullRequestReference,
    Repository,
)
from basstler.github.repository_access import (
    GitHubPath,
    GitHubRepository,
    PullRequestListState,
)
from basstler.github.repository_details import RepositoryDetailsRead
from basstler.github.rest_models import (
    CommitAuthor,
    RestPullRequestCommit,
    RestPullRequestFile,
    RestReview,
    RestReviewThread,
    WrittenReviewComment,
)
from basstler.github.states import RestPullRequestState, ReviewState
from basstler.simultaneous_calls import SimultaneousCalls
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which reports a repository that cannot be read.
"""

READ_ACCESS_STATUSES = frozenset({HTTPStatus.NOT_FOUND, HTTPStatus.FORBIDDEN})
"""
What GitHub answers a token that is not granted a repository.
"""

ABSENT_NUMBER_STATUSES = frozenset(
    {HTTPStatus.NOT_FOUND, HTTPStatus.GONE, HTTPStatus.MOVED_PERMANENTLY}
)
"""
What GitHub answers for a number a repository it lets the token read does not have: one
never opened, one deleted, and one transferred to another repository.
"""

# %% live pull request state


class PullRequestSource(ABC):
    """
    Where the live state of the pull requests a plan references comes from.
    """

    @abstractmethod
    def pull_request(
        self, *, reference: PullRequestReference
    ) -> PullRequestRecord | None:
        """
        :param reference: The pull request to look up.
        :return: Its live state, or ``None`` if the repository has no such pull request.
        """

    def read_together(
        self, *, references: Iterable[PullRequestReference]
    ) -> Iterator[PullRequestReference]:
        """
        Read pull requests that will be asked for, several at a time where the source
        waits for its answers; one that cannot be read says so when asked for.

        :param references: The pull requests.
        :return: Each once it is read, every one once.
        """
        yield from dict.fromkeys(references)

    def changed_line_count(self, *, reference: PullRequestReference) -> int | None:
        """
        :param reference: A pull request of a repository that can be read.
        :return: How many lines it adds and deletes, ``None`` when the source cannot
            tell.
        """
        record = self.pull_request(reference=reference)
        return None if record is None else record.changed_line_count

    def hand_written_line_count(self, *, reference: PullRequestReference) -> int | None:
        """
        :param reference: A pull request of a repository that can be read.
        :return: How many lines it adds and deletes that somebody wrote, all of them
            when the source cannot tell; ``None`` when it knows no lines.
        """
        return self.changed_line_count(reference=reference)

    def review_comments_since(
        self, *, repository: Repository, moment: datetime
    ) -> tuple[WrittenReviewComment, ...]:
        """
        :param repository: A repository that can be read.
        :param moment: A moment.
        :return: Each comment on lines of its pull requests sent from then on, none
            unless the source lists them.
        """
        return ()

    def reviews_of(self, *, repository: Repository, number: int) -> list[RestReview]:
        """
        :param repository: A repository that can be read.
        :param number: The number of one of its pull requests.
        :return: Its reviews, oldest first, with the reading account's unsent one; none
            unless the source lists them.
        """
        return []

    def review_comments_of(
        self, *, reference: PullRequestReference
    ) -> tuple[WrittenReviewComment, ...]:
        """
        :param reference: A pull request of a repository that can be read.
        :return: Each comment on its lines, without when its review was sent; none
            unless the source lists them.
        """
        return ()

    def unsent_comment_count(self, *, reference: PullRequestReference) -> int:
        """
        :param reference: A pull request of a repository that can be read.
        :return: How many comments, its summary included, a review holds that the
            reading account began and never sent; 0 unless the source finds one.
        """
        return 0

    def commit_authors(
        self, *, reference: PullRequestReference
    ) -> frozenset[CommitAuthor] | None:
        """
        :param reference: A pull request of a repository that can be read.
        :return: Everybody who wrote a commit of it, ``None`` when the
            source cannot tell.
        """
        return None

    def merged_since(
        self, *, repository: Repository, moment: datetime
    ) -> dict[PullRequestReference, PullRequestRecord]:
        """
        :param repository: A repository.
        :param moment: A moment.
        :return: Each of its pull requests merged from then on, none unless the source
            lists them.
        """
        return {}

    def waiting_for(
        self, *, reviewer: GitHubAccount, repository: Repository
    ) -> dict[PullRequestReference, PullRequestRecord]:
        """
        :param reviewer: An account.
        :param repository: A repository.
        :return: Each open pull request there that the account opened or is asked to
            review, none unless the source lists them.
        """
        return {}

    @abstractmethod
    def issue_url(self, *, repository: Repository, number: int) -> str | None:
        """
        :param repository: The repository the issue or pull request is opened on.
        :param number: Its number.
        :return: Its web page, or ``None`` if the repository has no such number.
        """

    def read_failure_of(self, *, repository: Repository) -> GitHubRequestFailed | None:
        """
        :param repository: A repository a plan's items name.
        :return: The refusal of the token's access to it, or of any call for now by the
            rate limit, or ``None`` if it can be read; ``None`` unless the source finds
            otherwise.
        """
        return None

    def issue_refusal_of(self, *, repository: Repository) -> GitHubCallFailed | None:
        """
        :param repository: A repository that can be read.
        :return: Why the last listing of its issues asked for came back empty, ``None``
            when nothing kept it back.
        """
        return None

    def fork_lineage_of(self, *, repository: Repository) -> ForkLineage | None:
        """
        :param repository: A repository that can be read.
        :return: What it was forked from, or ``None`` if it is not a fork, or the source
            cannot tell.
        """
        return None

    def upstream_pull_requests_of(
        self, *, fork: Repository, lineage: ForkLineage
    ) -> dict[str, int] | None:
        """
        :param fork: A repository that can be read and is a fork.
        :param lineage: What it was forked from.
        :return: The number of the open upstream pull request opened from each of its
            branches, or ``None`` when the source did not read the upstream.
        """
        return None

    def open_issues(self, *, repository: Repository) -> list[AuthoredIssue]:
        """
        :param repository: A repository whose work is ranked.
        :return: Its open issues, pull requests left out.
        """
        return []

    def every_issue(self, *, repository: Repository) -> list[DatedIssue]:
        """
        :param repository: A repository.
        :return: Its issues and pull requests, open and closed; none when the source
            cannot list them.
        """
        return []

    def open_issues_opened_by(
        self, *, author: GitHubAccount, repository: Repository
    ) -> list[DatedIssue]:
        """
        :param author: An account.
        :param repository: A repository that can be read.
        :return: Its open issues and pull requests the account opened; none when the
            source cannot list them.
        """
        return [
            issue
            for issue in self.every_issue(repository=repository)
            if issue.closed_at is None and issue.author.is_same_account(other=author)
        ]

    def issue(self, *, reference: IssueReference) -> DatedIssue | None:
        """
        :param reference: An issue or pull request of a repository that can be read.
        :return: It as it is now, ``None`` when the repository has no such one or the
            source cannot tell.
        """
        return next(
            (
                issue
                for issue in self.every_issue(repository=reference.repository)
                if issue.number == reference.number
            ),
            None,
        )

    def account(self) -> GitHubAccount | None:
        """
        :return: The account the source reads GitHub with, ``None`` when the source
            cannot tell.
        """
        return None

    def live_pull_requests_of(
        self, *, references: Iterable[PullRequestReference]
    ) -> LivePullRequests:
        """
        :param references: The pull requests to read.
        :return: The live state of each of them, and why each repository that cannot be
            read cannot be; a number the repository does not have is left out.
        """
        live_pull_requests = LivePullRequests()
        for reference in references:
            failure = self.read_failure_of(repository=reference.repository)
            if failure is not None:
                live_pull_requests.read_failures[reference.repository] = failure
                continue
            lineage = self.fork_lineage_of(repository=reference.repository)
            if (
                lineage is not None
                and reference.repository not in live_pull_requests.fork_lineages
            ):
                live_pull_requests.fork_lineages[reference.repository] = lineage
                upstream_pull_requests = self.upstream_pull_requests_of(
                    fork=reference.repository, lineage=lineage
                )
                if upstream_pull_requests is None:
                    live_pull_requests.forks_with_unread_upstream.add(
                        reference.repository
                    )
                live_pull_requests.upstream_pull_requests[reference.repository] = (
                    upstream_pull_requests or {}
                )
            record = self.pull_request(reference=reference)
            if record is not None:
                live_pull_requests.pull_requests_by_repository.setdefault(
                    reference.repository, {}
                )[str(reference.number)] = record
        return live_pull_requests


@dataclass(kw_only=True)
class GitHubPullRequestSource(PullRequestSource):
    """
    Pull request state read from the GitHub REST API, once per repository.

    A repository's pull requests are listed in bulk on first use and kept, so a site
    covering many plans costs a handful of requests rather than one per item, unless
    :attr:`lists_pull_requests` is off. A number not listed is read on its own. A
    repository whose details cannot be read is not listed.
    """

    client: GitHubFullClient
    """
    How the requests reach GitHub.
    """

    repository_details: dict[Repository, GitHubResponse] = field(default_factory=dict)
    """
    The answer to the read of each repository's details asked about so far.
    """

    listed_repositories: set[Repository] = field(default_factory=set)
    """
    Every repository whose pull requests have been listed into :attr:`pull_requests`.
    """

    pull_requests: dict[PullRequestReference, PullRequestRecord] = field(
        default_factory=dict
    )
    """
    Every pull request read so far, listed or read on its own.
    """

    reads_check_states: bool = True
    """
    Whether the check state of an open pull request is read; off, it stays unknown.
    """

    reads_mergeable_states: bool = False
    """
    Whether the mergeable state of an open pull request out of draft is read, which
    takes a request of its own; off, it stays unknown.
    """

    reads_draft_mergeable_states: bool = False
    """
    Whether the mergeable state of an open draft is read as well.
    """

    reads_upstream_pull_requests: bool = True
    """
    Whether a fork's upstream is listed for the open pull requests opened from the
    fork's branches; off, none are found and the upstream is never called.
    """

    reads_changed_line_counts: bool = False
    """
    Whether the lines an open pull request changes are read, which takes a request of
    its own; off, they stay unknown.
    """

    reads_review_threads: bool = False
    """
    Whether the unresolved review threads of open pull requests are read, a listing per
    repository; off, they stay unknown.
    """

    issue_refusals: dict[Repository, GitHubCallFailed] = field(default_factory=dict)
    """
    What each repository answered that refused a listing of its issues, other than one
    that has none.
    """

    own_reads: dict[PullRequestReference, PullRequestRecord | None] = field(
        default_factory=dict
    )
    """
    Every pull request read on its own so far, ``None`` for one that cannot be read.
    """

    full_reads: dict[PullRequestReference, PullRequestRecord | None] = field(
        default_factory=dict
    )
    """
    Every pull request asked for so far with all that is read of it, ``None`` for one
    its repository does not have.
    """

    simultaneous_calls: SimultaneousCalls = field(default_factory=SimultaneousCalls)
    """
    How pull requests are read side by side.
    """

    review_states: dict[
        Repository, dict[PullRequestReference, PullRequestReviewState]
    ] = field(default_factory=dict)
    """
    The reviews and review threads of each open pull request, by the repository listed
    for them.
    """

    lists_pull_requests: bool = True
    """
    Whether a repository's pull requests are listed in bulk on first use; off, each is
    read on its own.
    """

    @classmethod
    def from_environment(
        cls,
        *,
        client: GitHubFullClient | None = None,
        reads_check_states: bool = True,
        reads_mergeable_states: bool = False,
        reads_draft_mergeable_states: bool = False,
        reads_upstream_pull_requests: bool = True,
        lists_pull_requests: bool = True,
        reads_changed_line_counts: bool = False,
        reads_review_threads: bool = False,
    ) -> GitHubPullRequestSource:
        """
        :param client: How the requests reach GitHub, ``None`` for a client of its own.
        :param reads_check_states: Whether open pull requests' check states are read.
        :param reads_mergeable_states: Whether open pull requests' mergeable states are
            read.
        :param reads_draft_mergeable_states: Whether open drafts' are read as well.
        :param reads_upstream_pull_requests: Whether a fork's upstream pull requests are
            read.
        :param lists_pull_requests: Whether a repository's pull requests are listed in
            bulk.
        :param reads_changed_line_counts: Whether open pull requests' changed lines are
            read.
        :param reads_review_threads: Whether open pull requests' review threads are
            read.
        :return: A source authenticating with whichever credential the environment
            carries.
        """
        return cls(
            client=client or GitHubRestClient(),
            reads_check_states=reads_check_states,
            reads_mergeable_states=reads_mergeable_states,
            reads_draft_mergeable_states=reads_draft_mergeable_states,
            reads_upstream_pull_requests=reads_upstream_pull_requests,
            reads_changed_line_counts=reads_changed_line_counts,
            reads_review_threads=reads_review_threads,
            lists_pull_requests=lists_pull_requests,
        )

    def client_for(self, *, repository: Repository) -> GitHubRepository:
        """
        :param repository: The repository to call.
        :return: A client for it.
        """
        return GitHubRepository(repository=repository, client=self.client)

    def read_failure_of(self, *, repository: Repository) -> GitHubRequestFailed | None:
        """
        See :meth:`PullRequestSource.read_failure_of`: the refusal of the repository's
        details, asked once and reported when refused.

        :raises GitHubCallFailed: If the read fails other than by a refused access or
            the rate limit.
        """
        if repository in self.repository_details:
            return self.repository_details[repository].failure
        details = self.client.attempt_get(path=f"/{repository.api_path}")
        failure = details.failure
        if failure is not None and not (
            isinstance(failure, GitHubRateLimitReached)
            or (
                isinstance(failure, GitHubRequestFailed)
                and failure.status in READ_ACCESS_STATUSES
            )
        ):
            raise failure
        self.repository_details[repository] = details
        if failure is not None:
            logger.warning(
                f"{failure.describe_unread_repository(repository=repository)} - its "
                "pull requests are left out"
            )
        return failure

    def fork_lineage_of(self, *, repository: Repository) -> ForkLineage | None:
        """
        :meth:`PullRequestSource.fork_lineage_of`, read from the repository's details.
        """
        if self.read_failure_of(repository=repository) is not None:
            return None
        return (
            RepositoryDetailsRead(repository=repository)
            .parse(body=self.repository_details[repository].body)
            .lineage
        )

    def upstream_pull_requests_of(
        self, *, fork: Repository, lineage: ForkLineage
    ) -> dict[str, int] | None:
        """
        :meth:`PullRequestSource.upstream_pull_requests_of`, ``None`` unless
        :attr:`reads_upstream_pull_requests`, and for an upstream the token is not
        granted, which is reported.
        """
        if not self.reads_upstream_pull_requests:
            return None
        upstream = lineage.upstream_repository
        refusal = self.client.attempt_get(
            path=f"/{PullRequestListState.OPEN.path_on(repository=upstream)}"
        ).failure
        if (
            isinstance(refusal, GitHubRequestFailed)
            and not isinstance(refusal, GitHubRateLimitReached)
            and refusal.status in READ_ACCESS_STATUSES
        ):
            logger.warning(
                f"{refusal.describe_unread_repository(repository=upstream)} - its "
                f"pull requests opened from {fork} are not found"
            )
            return None
        return PullRequestHead.numbers_by_branch(
            records=self.client_for(repository=upstream).open_pull_requests(),
            repository=fork,
        )

    def read_together(
        self, *, references: Iterable[PullRequestReference]
    ) -> Iterator[PullRequestReference]:
        """
        :meth:`PullRequestSource.read_together`, what one repository's pull requests
        share before any of them.
        """
        wanted = tuple(dict.fromkeys(references))
        repositories = tuple(
            dict.fromkeys(wanted_one.repository for wanted_one in wanted)
        )
        tuple(
            self.simultaneous_calls.answers(
                call=self._read_what_pull_requests_share, items=repositories
            )
        )
        yield from self.simultaneous_calls.answers(call=self._read_ahead, items=wanted)
        unsettled = tuple(
            reference
            for reference in wanted
            if self._is_conflict_unknown(reference=reference)
        )
        tuple(self.simultaneous_calls.answers(call=self._read_ahead, items=unsettled))

    def _read_what_pull_requests_share(self, repository: Repository) -> None:
        """
        :param repository: A repository whose pull requests are read next.
        """
        if self.read_failure_of(repository=repository) is not None:
            return
        if self.lists_pull_requests:
            self.list_pull_requests_of(repository=repository)
        if self.reads_review_threads:
            self.review_states_of(repository=repository)

    def _read_ahead(self, reference: PullRequestReference) -> PullRequestReference:
        """
        :param reference: A pull request, which no other thread reads.
        :return: It, read if its repository can be.
        """
        if self.read_failure_of(repository=reference.repository) is None:
            self.pull_request(reference=reference)
        return reference

    def pull_request(
        self, *, reference: PullRequestReference
    ) -> PullRequestRecord | None:
        if reference not in self.full_reads:
            self.full_reads[reference] = self._read_in_full(reference=reference)
        elif self._is_conflict_unknown(reference=reference):
            self.own_reads.pop(reference, None)
            self.full_reads[reference].mergeable_state = self.mergeable_state(
                reference=reference
            )
        return self.full_reads[reference]

    def _is_conflict_unknown(self, *, reference: PullRequestReference) -> bool:
        """
        :param reference: A pull request.
        :return: Whether GitHub, when it was read in full, did not know yet whether it
            conflicts with its base.
        """
        record = self.full_reads.get(reference)
        return record is not None and record.mergeable_state is MergeableState.UNKNOWN

    def _read_in_full(
        self, *, reference: PullRequestReference
    ) -> PullRequestRecord | None:
        """
        :param reference: The pull request to look up.
        :return: Its live state with all that is asked of it, or ``None`` if the
            repository has no such pull request.
        """
        record = self.listed_or_read(reference=reference)
        if record is None:
            return None
        if self.reads_check_states and record.has_unread_checks:
            record.check_state = self.client_for(
                repository=reference.repository
            ).check_state(commit=record.head_commit)
        if (self.reads_mergeable_states and record.has_unread_mergeable_state) or (
            self.reads_draft_mergeable_states and record.is_open and record.draft
        ):
            record.mergeable_state = self.mergeable_state(reference=reference)
        if self.reads_changed_line_counts and record.is_open:
            record.changed_line_count = self.changed_line_count(reference=reference)
        if self.reads_review_threads and record.is_open:
            self.read_review_state_into(record=record, reference=reference)
        if record.landed_upstream is None:
            record.landed_upstream = self.landed_upstream(
                repository=reference.repository, record=record
            )
        return record

    def mergeable_state(
        self, *, reference: PullRequestReference
    ) -> MergeableState | None:
        """
        :param reference: An open pull request.
        :return: What reading it on its own says about its conflicts - a listing leaves
            that out - or ``None`` when it cannot be read or GitHub reports none.
        """
        own_read = self.read_on_its_own(reference=reference)
        return None if own_read is None else own_read.mergeable_state

    def changed_line_count(self, *, reference: PullRequestReference) -> int | None:
        """
        Read from the pull request on its own, since a listing leaves it out.
        """
        own_read = self.read_on_its_own(reference=reference)
        return None if own_read is None else own_read.changed_line_count

    def hand_written_line_count(self, *, reference: PullRequestReference) -> int | None:
        """
        :meth:`PullRequestSource.hand_written_line_count`, by the files GitHub lists,
        which are at most 3000.
        """
        repository, number = reference.repository, reference.number
        return HandWrittenLines(
            files=tuple(
                RestPullRequestFile.from_json(data=entry)
                for entry in self.client.get_entries(
                    path=f"/{repository.pull_request_files_path(number=number)}"
                )
            )
        ).count

    def review_comments_since(
        self, *, repository: Repository, moment: datetime
    ) -> tuple[WrittenReviewComment, ...]:
        """
        :meth:`PullRequestSource.review_comments_since`, without those only changed
        since.
        """
        if self.read_failure_of(repository=repository) is not None:
            return ()
        changed = [
            WrittenReviewComment.from_json(data=entry)
            for entry in self.client.get_entries(
                path=f"/{repository.written_review_comments_path(moment=moment)}"
            )
        ]
        reviewed = sorted(
            {
                comment.pull_request_number
                for comment in changed
                if comment.review_identifier is not None
            }
        )
        submissions_of_each = self.simultaneous_calls.answers(
            call=lambda number: self.submission_by_review(
                repository=repository, number=number
            ),
            items=reviewed,
        )
        submissions = dict(zip(reviewed, submissions_of_each, strict=True))
        dated = (
            replace(
                comment,
                submitted_at=submissions.get(comment.pull_request_number, {}).get(
                    comment.review_identifier
                ),
            )
            for comment in changed
        )
        return tuple(comment for comment in dated if comment.sent_at >= moment)

    def submission_by_review(
        self, *, repository: Repository, number: int
    ) -> dict[int | None, datetime]:
        """
        :param repository: A repository that can be read.
        :param number: The number of one of its pull requests.
        :return: When each of its reviews was sent, by the review's identifier.
        """
        return {
            review.identifier: review.sent_at
            for review in self.reviews_of(repository=repository, number=number)
            if review.sent_at is not None
        }

    def reviews_of(self, *, repository: Repository, number: int) -> list[RestReview]:
        """
        :meth:`PullRequestSource.reviews_of`, in one listing.
        """
        return [
            RestReview.from_json(data=entry)
            for entry in self.client.get_entries(
                path=f"/{repository.pull_request_reviews_path(number=number)}"
            )
        ]

    def review_comments_of(
        self, *, reference: PullRequestReference
    ) -> tuple[WrittenReviewComment, ...]:
        """
        :meth:`PullRequestSource.review_comments_of`, in one listing.
        """
        path = reference.repository.pull_request_comments_path(number=reference.number)
        return tuple(
            WrittenReviewComment.from_json(data=entry)
            for entry in self.client.get_entries(path=f"/{path}")
        )

    def unsent_comment_count(self, *, reference: PullRequestReference) -> int:
        """
        :meth:`PullRequestSource.unsent_comment_count`, which GitHub tells the reviewer
        alone.
        """
        repository, number = reference.repository, reference.number
        return sum(
            bool(review.body)
            + len(
                self.client.get_entries(
                    path=f"/{repository.review_comments_path(number=number, review_identifier=review.identifier)}"
                )
            )
            for review in self.reviews_of(repository=repository, number=number)
            if review.state is ReviewState.PENDING
        )

    def commit_authors(
        self, *, reference: PullRequestReference
    ) -> frozenset[CommitAuthor] | None:
        """
        :meth:`PullRequestSource.commit_authors`, of the first 250 commits, which is as
        many as GitHub lists.
        """
        repository, number = reference.repository, reference.number
        return frozenset(
            RestPullRequestCommit.from_json(data=entry).commit.author
            for entry in self.client.get_entries(
                path=f"/{repository.pull_request_commits_path(number=number)}"
            )
        )

    def merged_since(
        self, *, repository: Repository, moment: datetime
    ) -> dict[PullRequestReference, PullRequestRecord]:
        """
        :meth:`PullRequestSource.merged_since`, by the merges GitHub itself recorded.
        """
        if self.read_failure_of(repository=repository) is not None:
            return {}
        self.list_pull_requests_of(repository=repository)
        return {
            reference: record
            for reference, record in self.pull_requests.items()
            if reference.repository == repository
            and record.merged_at is not None
            and record.merged_at >= moment
        }

    def waiting_for(
        self, *, reviewer: GitHubAccount, repository: Repository
    ) -> dict[PullRequestReference, PullRequestRecord]:
        """
        :meth:`PullRequestSource.waiting_for`, each read in full.
        """
        if self.read_failure_of(repository=repository) is not None:
            return {}
        self.list_pull_requests_of(repository=repository)
        waiting = [
            reference
            for reference, record in self.pull_requests.items()
            if reference.repository == repository
            and record.waits_for(reviewer=reviewer)
        ]
        return {
            reference: self.pull_request(reference=reference)
            for reference in self.read_together(references=waiting)
        }

    def read_on_its_own(
        self, *, reference: PullRequestReference
    ) -> PullRequestRecord | None:
        """
        :param reference: A pull request.
        :return: It as GitHub answers a read of it alone, asked once, or ``None`` when
            it cannot be read.
        """
        if reference not in self.own_reads:
            api_record = self.read_if_present(
                path=f"/{reference.repository.pull_request_path(number=reference.number)}"
            )
            self.own_reads[reference] = (
                None
                if api_record is None
                else PullRequestRecord.from_api(api_record=api_record)
            )
        return self.own_reads[reference]

    def read_review_state_into(
        self, *, record: PullRequestRecord, reference: PullRequestReference
    ) -> None:
        """
        Fill in how many reviews an open pull request has and how many of its review
        threads are unresolved; when GitHub refused to list them, the threads are read
        of this pull request alone and the reviews stay unread.

        :param record: The pull request's record.
        :param reference: The pull request, of a repository that can be read.
        """
        review_state = self.review_states_of(repository=reference.repository).get(
            reference
        )
        if review_state is None:
            openings = self.unresolved_thread_openings_of(reference=reference)
            record.unresolved_thread_openings = openings
            record.unresolved_review_thread_count = (
                None if openings is None else len(openings)
            )
            return
        thread_page = review_state.thread_page
        record.review_count = review_state.review_count
        record.unresolved_review_thread_count = thread_page.unresolved_count
        record.unresolved_thread_openings = thread_page.unresolved_openings

    def review_states_of(
        self, *, repository: Repository
    ) -> dict[PullRequestReference, PullRequestReviewState]:
        """
        :param repository: A repository that can be read.
        :return: :meth:`list_review_states_of` it, listed once.
        """
        if repository not in self.review_states:
            self.review_states[repository] = self.list_review_states_of(
                repository=repository
            )
        return self.review_states[repository]

    def unresolved_thread_openings_of(
        self, *, reference: PullRequestReference
    ) -> tuple[int | None, ...] | None:
        """
        :param reference: A pull request of a repository that can be read.
        :return: The comment that began each of its unresolved review threads, ``None``
            when its threads cannot be read, which is reported.
        """
        path = reference.repository.review_threads_path(number=reference.number)
        answer = self.client.attempt_get(path=f"/{path}")
        if answer.failure is not None:
            logger.warning(
                f"cannot read the review threads of {reference}: "
                f"{answer.failure.error_message()}"
            )
            return None
        threads = [RestReviewThread.from_json(data=entry) for entry in answer.body]
        return tuple(thread.opening for thread in threads if not thread.is_resolved)

    def list_review_states_of(
        self, *, repository: Repository
    ) -> dict[PullRequestReference, PullRequestReviewState]:
        """
        :param repository: A repository that can be read.
        :return: The reviews and review threads of each of its open pull requests; a
            page GitHub refuses is left out, which is reported.
        """
        listing = GraphQLListing(
            query=GraphQLDocument.OPEN_PULL_REQUEST_THREADS.read(),
            read_page=lambda result: (
                OpenPullRequestThreadsResult.from_json(
                    data=result, read=HasRepository(repository=repository)
                ).page
            ),
            connections={
                QueryVariable.PULL_REQUEST_CURSOR: lambda page: page.page_info
            },
            variables={
                QueryVariable.OWNER: repository.owner,
                QueryVariable.NAME: repository.name,
            },
        )
        attempt = listing.attempt_pages(
            attempt=lambda request: AttemptedGraphQLRequest.send(
                github=self.client, request=request
            )
        )
        if attempt.refusals:
            logger.warning(
                f"cannot list the review threads of {repository}'s open pull "
                f"requests, so they stay unknown: {'; '.join(attempt.refusals)}"
            )
        return {
            pull_request.reference: pull_request
            for page in attempt.pages
            for pull_request in page.pull_requests
        }

    def landed_upstream(
        self, *, repository: Repository, record: PullRequestRecord
    ) -> bool | None:
        """
        Ask GitHub whether an open pull request's work is already in the upstream.

        :param repository: The repository the pull request is opened on.
        :param record: The pull request.
        :return: Whether every commit of its head is in the upstream's default branch
            and it has a commit beyond its own base, which a branch with nothing of its
            own does not; ``None`` when that is not asked of it, or GitHub cannot say.
        """
        lineage = self.fork_lineage_of(repository=repository)
        if (
            lineage is None
            or record.state is not RestPullRequestState.OPEN
            or record.head_commit is None
            or record.base is None
        ):
            return None
        in_upstream = self.comparison(
            repository=repository,
            base=f"{lineage.upstream_repository.owner}:{lineage.upstream_default_branch}",
            head=record.head_commit,
        )
        if in_upstream is None:
            return None
        if not in_upstream.head_is_contained_in_base:
            return False
        beyond_base = self.comparison(
            repository=repository, base=record.base, head=record.head_commit
        )
        if beyond_base is None:
            return None
        return beyond_base.ahead_by > 0

    def comparison(
        self, *, repository: Repository, base: str, head: str
    ) -> Comparison | None:
        """
        :param repository: The repository holding the head.
        :param base: What the head is compared with.
        :param head: The commit compared.
        :return: GitHub's comparison, ``None`` when it cannot be read, which is
            reported.
        """
        path = f"/{repository.compare_path(base=base)}...{head}"
        answer = self.client.attempt_get(path=path)
        if answer.failure is not None:
            logger.warning(
                f"cannot compare {head} with {base} in {repository} ({path}), so it "
                f"is not known whether its pull request has landed: "
                f"{answer.failure.error_message()}"
            )
            return None
        return Comparison.from_json(data=answer.body)

    def listed_or_read(
        self, *, reference: PullRequestReference
    ) -> PullRequestRecord | None:
        """
        :param reference: The pull request to look up.
        :return: Its state as its repository's listing gave it, read on its own when the
            listing missed it or nothing is listed, or ``None`` if the repository has no
            such pull request or cannot be read.
        """
        if self.read_failure_of(repository=reference.repository) is not None:
            return None
        if self.lists_pull_requests:
            self.list_pull_requests_of(repository=reference.repository)
        if reference not in self.pull_requests:
            api_record = self.read_if_present(
                path=f"/{reference.repository.pull_request_path(number=reference.number)}"
            )
            if api_record is None:
                return None
            self.pull_requests[reference] = PullRequestRecord.from_api(
                api_record=api_record
            )
        return self.pull_requests[reference]

    def issue_url(self, *, repository: Repository, number: int) -> str | None:
        """
        See :meth:`PullRequestSource.issue_url`; ``None`` also when the repository
        cannot be read.
        """
        if self.read_failure_of(repository=repository) is not None:
            return None
        api_record = self.read_if_present(
            path=f"/{repository.issue_path(number=number)}"
        )
        if api_record is None:
            return None
        return PullRequestField.HTML_URL.read(record=api_record, number=number)

    def open_issues(self, *, repository: Repository) -> list[AuthoredIssue]:
        """
        See :meth:`PullRequestSource.open_issues`; none, which is reported, when the
        repository cannot be read or refuses the listing.
        """
        listed = (
            AuthoredIssue.from_json(data=entry)
            for entry in self._issue_entries(
                repository=repository, listing=IssueListing()
            )
        )
        return [issue for issue in listed if issue.listed_pull_request is None]

    def every_issue(self, *, repository: Repository) -> list[DatedIssue]:
        """
        See :meth:`PullRequestSource.every_issue`; a listing that is refused is
        reported.
        """
        return [
            DatedIssue.from_json(data=entry)
            for entry in self._issue_entries(
                repository=repository, listing=IssueListing(state=IssueState.ALL)
            )
        ]

    def open_issues_opened_by(
        self, *, author: GitHubAccount, repository: Repository
    ) -> list[DatedIssue]:
        """
        :meth:`PullRequestSource.open_issues_opened_by`, as GitHub picks them.
        """
        return [
            DatedIssue.from_json(data=entry)
            for entry in self._issue_entries(
                repository=repository, listing=IssueListing(creator=author.login)
            )
        ]

    def issue(self, *, reference: IssueReference) -> DatedIssue | None:
        """
        :meth:`PullRequestSource.issue`, read on its own.
        """
        path = reference.repository.issue_path(number=reference.number)
        entry = self.read_if_present(path=f"/{path}")
        return None if entry is None else DatedIssue.from_json(data=entry)

    def issue_refusal_of(self, *, repository: Repository) -> GitHubCallFailed | None:
        """
        :meth:`PullRequestSource.issue_refusal_of`, from :attr:`issue_refusals`.
        """
        return self.issue_refusals.get(repository)

    def _issue_entries(
        self, *, repository: Repository, listing: IssueListing
    ) -> list[dict[str, Any]]:
        """
        :param repository: A repository.
        :param listing: What to list of its issues.
        :return: The entries GitHub lists, none for a repository that cannot be read or
            refuses the listing, as one without issues does, which is reported and kept
            in :attr:`issue_refusals`.
        """
        if self.read_failure_of(repository=repository) is not None:
            return []
        listing_path = f"/{repository.issue_listing_path(query=listing.query)}"
        first_page = self.client.attempt_get(path=listing_path)
        if first_page.failure is not None:
            has_none = (
                isinstance(first_page.failure, GitHubRequestFailed)
                and first_page.failure.status == HTTPStatus.GONE
            )
            if not has_none:
                self.issue_refusals[repository] = first_page.failure
            logger.warning(
                f"cannot list the issues of {repository}, so they are left out: "
                f"{first_page.failure.error_message()}"
            )
            return []
        if not first_page.has_next_page:
            return first_page.body
        return self.client.get_entries(path=listing_path)

    def account(self) -> GitHubAccount | None:
        """
        See :meth:`PullRequestSource.account`.

        A credential GitHub names no account for, as an Actions token is, is reported.
        """
        answer = self.client.attempt_get(path=str(GitHubPath.AUTHENTICATED_USER))
        if answer.failure is not None:
            logger.warning(
                "cannot tell which account reads GitHub, so no issue counts as "
                f"assigned to you: {answer.failure.error_message()}"
            )
            return None
        return GitHubAccount.from_json(data=answer.body)

    def list_pull_requests_of(self, *, repository: Repository) -> None:
        """
        Read every pull request on a repository into :attr:`pull_requests`, once.

        :param repository: The repository to list.
        """
        if repository in self.listed_repositories:
            return
        for api_record in self.client_for(repository=repository).all_pull_requests():
            number = PullRequestField.NUMBER.read(record=api_record)
            self.pull_requests[
                PullRequestReference(repository=repository, number=number)
            ] = PullRequestRecord.from_api(api_record=api_record)
        self.listed_repositories.add(repository)

    def read_if_present(self, *, path: str) -> Mapping[str, Any] | None:
        """
        Make one read, treating an absent resource as an answer rather than a failure.

        :param path: The REST path of an issue or pull request of a repository that can
            be read.
        :return: The response, or ``None`` if the repository does not have it.
        :raises GitHubRequestFailed: If the API refused the read for any other reason.
        """
        answer = self.client.attempt_get(path=path)
        if (
            isinstance(answer.failure, GitHubRequestFailed)
            and answer.failure.status in ABSENT_NUMBER_STATUSES
        ):
            return None
        return answer.raise_if_failed()
