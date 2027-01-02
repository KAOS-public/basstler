"""
Where the live state of the pull requests a plan references is read from.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from http import HTTPStatus
from typing import Any

from krrood.patterns.interface import Interface

from basstler.git.commit import GitCommit
from basstler.github.account import GitHubAccount, PersonalGitHubAccountProfile
from basstler.github.client import (
    GitHubFullClient,
    GitHubResponse,
    GitHubRestClient,
)
from basstler.github.comparison import Comparison
from basstler.github.constants import MergeableState
from basstler.github.exceptions import GitHubRateLimitReached, GitHubRequestFailed
from basstler.github.graphql_listing import (
    AttemptedGraphQLRequest,
    GraphQLListing,
    ListingAttempt,
)
from basstler.github.issue import AuthoredIssue, AuthoredIssuePage, IssueListing
from basstler.github.pull_request_models import (
    OpenPullRequestThreadsResult,
    PullRequestReviewState,
)
from basstler.github.pull_request_record import (
    PullRequestField,
    PullRequestHead,
)
from basstler.github.pull_request_state import (
    ChangedLineCounts,
    ForkLineage,
    LivePullRequests,
    PullRequestRecord,
)
from basstler.github.query_documents import GraphQLDocument, QueryVariable
from basstler.github.repository import (
    HasRepository,
    PullRequestReference,
    Repository,
)
from basstler.github.repository_access import (
    GitHubPath,
    GitHubRepository,
    PullRequestListState,
)
from basstler.github.repository_details import RepositoryDetailsRead
from basstler.github.repository_visibility import RepositoryVisibility
from basstler.github.states import RestPullRequestState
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

# %% what is listed of a repository


class RepositoryListing(StrEnum):
    """
    What is listed of a whole repository, whose refusal leaves work unseen.
    """

    ISSUES = "issues"
    """
    Its open issues.
    """

    PULL_REQUESTS = "pull requests"
    """
    Its pull requests.
    """

    REVIEW_THREADS = "review threads"
    """
    The review threads of its open pull requests.
    """

    UPSTREAM_PULL_REQUESTS = "upstream pull requests"
    """
    The pull requests its own wait on in the repositories upstream of it.
    """


# %% live pull request state


class PullRequestSource(Interface):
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

    def listing_failures_of(
        self, *, repository: Repository
    ) -> Mapping[RepositoryListing, str]:
        """
        :param repository: A repository.
        :return: Why each listing of it asked for so far that could not be read whole
            could not be; empty unless the source finds otherwise. Issues turned off are
            no failure.
        """
        return {}

    def visibility_of(self, *, repository: Repository) -> RepositoryVisibility:
        """
        :param repository: A repository a site publishes.
        :return: Who can read it; unreadable unless the source can tell.
        """
        return RepositoryVisibility.UNREADABLE

    def account(self) -> GitHubAccount | None:
        """
        :return: The account the source reads GitHub with, ``None`` when the source
            cannot tell.
        """
        return None

    def personal_account(self, *, login: str) -> GitHubAccount | None:
        """
        :param login: The name an account signs in with.
        :return: The account, ``None`` unless it is known to be a person's.
        """
        return None

    def merged_since(
        self, *, repository: Repository, moment: datetime
    ) -> dict[PullRequestReference, PullRequestRecord] | None:
        """
        :param repository: A repository.
        :param moment: The earliest merge to count, with its time zone.
        :return: Its pull requests merged from then on, as GitHub recorded their merges,
            ``None`` when the source cannot tell.
        """
        return None

    def changed_line_counts(
        self, *, reference: PullRequestReference
    ) -> ChangedLineCounts | None:
        """
        :param reference: A pull request of a repository that can be read.
        :return: The lines it adds and deletes, ``None`` when the source cannot tell.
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

    listing_failures: dict[Repository, dict[RepositoryListing, str]] = field(
        default_factory=dict
    )
    """
    Why each listing of a repository that could not be read whole so far could not be.
    """

    own_reads: dict[PullRequestReference, GitHubResponse] = field(default_factory=dict)
    """
    GitHub's answer to every pull request read on its own so far.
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
        reads_check_states: bool = True,
        reads_mergeable_states: bool = False,
        reads_upstream_pull_requests: bool = True,
        lists_pull_requests: bool = True,
        reads_changed_line_counts: bool = False,
        reads_review_threads: bool = False,
    ) -> GitHubPullRequestSource:
        """
        :param reads_check_states: Whether open pull requests' check states are read.
        :param reads_mergeable_states: Whether open pull requests' mergeable states are
            read.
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
            client=GitHubRestClient(),
            reads_check_states=reads_check_states,
            reads_mergeable_states=reads_mergeable_states,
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

    def pull_request(
        self, *, reference: PullRequestReference
    ) -> PullRequestRecord | None:
        record = self.listed_or_read(reference=reference)
        if record is None:
            return None
        if self.reads_check_states and record.has_unread_checks:
            record.check_state = self.client_for(
                repository=reference.repository
            ).check_state(commit=record.head_commit)
        if self.reads_mergeable_states and record.has_unread_mergeable_state:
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
        body = self.body_if_present(answer=self.read_on_its_own(reference=reference))
        if body is None:
            return None
        return PullRequestRecord.from_api(api_record=body).mergeable_state

    def changed_line_count(self, *, reference: PullRequestReference) -> int | None:
        """
        :param reference: An open pull request.
        :return: How many lines it adds and deletes together, or ``None`` when
            :meth:`changed_line_counts` cannot tell.
        """
        changed_lines = self.changed_line_counts(reference=reference)
        return None if changed_lines is None else changed_lines.total

    def changed_line_counts(
        self, *, reference: PullRequestReference
    ) -> ChangedLineCounts | None:
        """
        :meth:`PullRequestSource.changed_line_counts`, from a read of the pull request
        alone, which a listing leaves them out of; an unreadable one is reported.
        """
        answer = self.read_on_its_own(reference=reference)
        changed_lines = ChangedLineCounts.from_json_if_valid(data=answer.body)
        if changed_lines is None:
            logger.warning(
                f"cannot read how many lines {reference} changes, so it stays unknown: "
                f"{self.reason_unread(answer=answer)}"
            )
        return changed_lines

    @staticmethod
    def reason_unread(*, answer: GitHubResponse) -> str:
        """
        :param answer: An answer that did not give what was asked for.
        :return: What GitHub refused it with, or that it has another shape.
        """
        if answer.failure is None:
            return "GitHub's answer does not have the expected shape"
        return answer.failure.error_message()

    def read_on_its_own(self, *, reference: PullRequestReference) -> GitHubResponse:
        """
        :param reference: A pull request.
        :return: GitHub's answer to a read of it alone, asked once.
        """
        if reference not in self.own_reads:
            self.own_reads[reference] = self.client.attempt_get(
                path=f"/{reference.repository.pull_request_path(number=reference.number)}"
            )
        return self.own_reads[reference]

    def read_review_state_into(
        self, *, record: PullRequestRecord, reference: PullRequestReference
    ) -> None:
        """
        Fill in how many reviews an open pull request has and how many of its review
        threads are unresolved; both stay unread when GitHub refused to list them.

        :param record: The pull request's record.
        :param reference: The pull request, of a repository that can be read.
        """
        repository = reference.repository
        if repository not in self.review_states:
            self.review_states[repository] = self.list_review_states_of(
                repository=repository
            )
        review_state = self.review_states[repository].get(reference)
        if review_state is None:
            return
        record.review_count = review_state.review_count
        record.unresolved_review_thread_count = (
            review_state.thread_page.unresolved_count
        )

    def list_review_states_of(
        self, *, repository: Repository
    ) -> dict[PullRequestReference, PullRequestReviewState]:
        """
        :param repository: A repository that can be read.
        :return: The reviews and review threads of each of its open pull requests; a
            page GitHub refuses is left out. That, and each pull request whose count of
            unresolved threads stays unknown, is reported and kept as a listing failure.
        """
        attempt = self.attempt_review_thread_listing(repository=repository)
        review_states = {
            pull_request.reference: pull_request
            for result in attempt.pages
            for pull_request in result.page.pull_requests
        }
        cut_short = tuple(
            state
            for state in review_states.values()
            if state.thread_page.unresolved_count is None
        )
        unread = (
            *attempt.refusals,
            *self.notices_of(cut_short=cut_short, repository=repository),
        )
        if unread:
            self.keep_unread_review_threads(repository=repository, reasons=unread)
        return review_states

    def notices_of(
        self, *, cut_short: tuple[PullRequestReviewState, ...], repository: Repository
    ) -> tuple[str, ...]:
        """
        :param cut_short: The pull requests with more review threads than were read.
        :param repository: The repository they are on.
        :return: What to say of them, without a number or a count unless anybody can
            read the repository.
        """
        if not cut_short:
            return ()
        if self.visibility_of(repository=repository) is RepositoryVisibility.PUBLIC:
            return tuple(state.unread_threads_notice for state in cut_short)
        return ("a pull request has more than were read",)

    def keep_unread_review_threads(
        self, *, repository: Repository, reasons: tuple[str, ...]
    ) -> None:
        """
        Report that a repository's review threads were not read whole, and keep it among
        :attr:`listing_failures`.

        :param repository: The repository.
        :param reasons: Why each part that was not read was not, at least one.
        """
        reason = "; ".join(reasons)
        logger.warning(
            f"cannot list every review thread of {repository}'s open pull requests, so "
            f"those left out stay unknown: {reason}"
        )
        self.listing_failures.setdefault(repository, {})[
            RepositoryListing.REVIEW_THREADS
        ] = reason

    def attempt_review_thread_listing(
        self, *, repository: Repository
    ) -> ListingAttempt[OpenPullRequestThreadsResult]:
        """
        :param repository: A repository that can be read.
        :return: The pages of its open pull requests' review threads, as far as GitHub
            gave them.
        """
        listing = GraphQLListing(
            query=GraphQLDocument.OPEN_PULL_REQUEST_THREADS.read(),
            read_page=lambda result: OpenPullRequestThreadsResult.from_json_if_valid(
                data=result, read=HasRepository(repository=repository)
            ),
            connections={
                QueryVariable.PULL_REQUEST_CURSOR: lambda result: result.page.page_info
            },
            variables={
                QueryVariable.OWNER: repository.owner,
                QueryVariable.NAME: repository.name,
            },
        )
        return listing.attempt_pages(
            attempt=lambda request: AttemptedGraphQLRequest.send(
                github=self.client, request=request
            )
        )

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
        self, *, repository: Repository, base: str, head: GitCommit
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
        See :meth:`PullRequestSource.open_issues`.

        A repository with a page of the listing that cannot be read, as one without
        issues has, gives none, which is reported.
        """
        listing_path = f"/{repository.issue_listing_path(query=IssueListing().query)}"
        listed: list[AuthoredIssue] = []
        for answer in self.client.attempt_pages(path=listing_path):
            page = AuthoredIssuePage.from_json_if_valid(data={"issues": answer.body})
            if page is None:
                reason = self.reason_unread(answer=answer)
                logger.warning(
                    f"cannot list the issues of {repository}, so they are left out: "
                    f"{reason}"
                )
                if not self.has_issues_turned_off(answer=answer):
                    self.listing_failures.setdefault(repository, {})[
                        RepositoryListing.ISSUES
                    ] = reason
                return []
            listed.extend(page.issues)
        return [issue for issue in listed if issue.pull_request_links is None]

    def listing_failures_of(
        self, *, repository: Repository
    ) -> Mapping[RepositoryListing, str]:
        """
        :meth:`PullRequestSource.listing_failures_of`, as the listings met them.
        """
        return self.listing_failures.get(repository, {})

    @staticmethod
    def has_issues_turned_off(*, answer: GitHubResponse) -> bool:
        """
        :param answer: GitHub's answer to a listing of a repository's issues.
        :return: Whether the repository has its issues turned off.
        """
        failure = answer.failure
        return (
            isinstance(failure, GitHubRequestFailed)
            and failure.status == HTTPStatus.GONE
        )

    def visibility_of(self, *, repository: Repository) -> RepositoryVisibility:
        """
        :meth:`PullRequestSource.visibility_of`, which takes a request of its own.
        """
        return RepositoryVisibility.read_from(github=self.client, repository=repository)

    def account(self) -> GitHubAccount | None:
        """
        See :meth:`PullRequestSource.account`.

        A credential GitHub names no account for, as an Actions token is, is reported.
        """
        answer = self.client.attempt_get(path=str(GitHubPath.AUTHENTICATED_USER))
        account = GitHubAccount.from_json_if_valid(data=answer.body)
        if account is None:
            logger.warning(
                "cannot tell which account reads GitHub: "
                f"{self.reason_unread(answer=answer)}"
            )
        return account

    def personal_account(self, *, login: str) -> GitHubAccount | None:
        """
        See :meth:`PullRequestSource.personal_account`; a failed read is reported.
        """
        answer = self.client.attempt_get(path=GitHubAccount(login=login).api_path)
        if answer.failure is not None:
            logger.warning(f"cannot read {login}: {self.reason_unread(answer=answer)}")
        person = PersonalGitHubAccountProfile.from_json_if_valid(data=answer.body)
        if person is None:
            return None
        return GitHubAccount(login=person.login, account_id=person.account_id)

    def merged_since(
        self, *, repository: Repository, moment: datetime
    ) -> dict[PullRequestReference, PullRequestRecord] | None:
        """
        :meth:`PullRequestSource.merged_since`, into any branch, from the listing, which
        is read even when :attr:`lists_pull_requests` is off.

        :raises GitHubRequestFailed: If the listing is refused, at its start or midway.
        """
        if self.read_failure_of(repository=repository) is not None:
            return None
        self.list_pull_requests_of(repository=repository)
        return {
            reference: record
            for reference, record in self.pull_requests.items()
            if reference.repository == repository
            and record.merged_at is not None
            and record.merged_at >= moment
        }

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
        return self.body_if_present(answer=self.client.attempt_get(path=path))

    @staticmethod
    def body_if_present(*, answer: GitHubResponse) -> Mapping[str, Any] | None:
        """
        :param answer: GitHub's answer to the read of an issue or pull request.
        :return: The issue or pull request, or ``None`` if the repository does not have
            it.
        :raises GitHubCallFailed: If the read failed for any other reason.
        """
        if (
            isinstance(answer.failure, GitHubRequestFailed)
            and answer.failure.status in ABSENT_NUMBER_STATUSES
        ):
            return None
        return answer.raise_if_failed()
