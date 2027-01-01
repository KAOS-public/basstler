"""
Reading one upstream pull request's checks and review state, through GraphQL or REST.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any
from urllib.parse import urlencode

from krrood.patterns.interface import Interface

from basstler.class_property import classproperty
from basstler.git.commit import GitCommit
from basstler.github.account import GitHubAccount
from basstler.github.client import GitHubReader, GitHubRestClient
from basstler.github.graphql_listing import GraphQLListing
from basstler.github.pull_request_models import (
    CheckStatus,
    GraphQLCheckStatus,
    PullRequestForBranchResult,
    ReviewDiscussion,
    ReviewThreadsPageResult,
    UpstreamPullRequestSnapshot,
)
from basstler.github.query_documents import GraphQLDocument, QueryVariable
from basstler.github.repository import HasRepository, PullRequestReference, Repository
from basstler.github.rest_models import (
    RestCheckRunPage,
    RestCombinedStatusPage,
    RestPullRequestSummary,
    RestReview,
    RestReviewComment,
    RestReviewThread,
)
from basstler.github.review_models import (
    BranchPullRequest,
    ReviewThread,
)
from basstler.github.states import PullRequestState
from basstler.locations import ClaudeCodeVariable
from basstler.upstream_reviews.clients import (
    GitHubCommandLineClient,
    GraphQLClient,
)
from basstler.upstream_reviews.exceptions import (
    UpstreamPullRequestNotFound,
)

# %% reading


class PullRequestSource(Interface):
    """
    Reads one upstream pull request's checks and review state, by whichever API the
    place it runs in can reach.
    """

    upstream_repository: Repository
    """
    The repository the fork's pull requests are opened against.
    """

    fork_owner: str
    """
    The owner whose branches this reader will claim as its own.
    """

    @abstractmethod
    def pull_requests_from_branch(self, *, branch: str) -> list[BranchPullRequest]:
        """
        :param branch: The fork branch name.
        :return: Every upstream pull request whose head branch has that name, whoever
            owns it, newest first.
        """

    @abstractmethod
    def read_current_state(
        self, *, pull_request_number: int
    ) -> UpstreamPullRequestSnapshot:
        """
        Read the checks, reviews and review threads on one upstream pull request.

        :param pull_request_number: The upstream pull request's number.
        :return: The assembled snapshot.
        """

    @abstractmethod
    def read_review_threads(self, *, pull_request_number: int) -> list[ReviewThread]:
        """
        Read the review threads on one upstream pull request, and nothing else of it.

        :param pull_request_number: The upstream pull request's number.
        :return: Every review thread, in the order GitHub lists them.
        """

    @abstractmethod
    def read_review_discussion(self, *, pull_request_number: int) -> ReviewDiscussion:
        """
        Read the submitted reviews on one upstream pull request and its review threads,
        without the comments of a review that is not submitted.

        :param pull_request_number: The upstream pull request's number.
        :return: What its reviewers said.
        """

    @staticmethod
    def submitted_threads(*, threads: list[ReviewThread]) -> list[ReviewThread]:
        """
        :param threads: The threads GitHub lists to the reader, drafts of its own among
            them.
        :return: What everyone can read of them, without the threads that leaves empty.
        """
        return [
            replace(thread, comments=thread.submitted_comments)
            for thread in threads
            if thread.submitted_comments
        ]

    def find_pull_request_number(self, *, branch: str) -> int | None:
        """
        Find the fork's own upstream pull request opened from *branch*, preferring an
        open one and falling back to the most recent closed one, so a branch under post-
        merge discussion still resolves.

        :param branch: The fork branch name.
        :return: The upstream pull request's number, ``None`` when the fork has none.
        """
        fork_owner = GitHubAccount(login=self.fork_owner)
        candidates = [
            pull_request
            for pull_request in self.pull_requests_from_branch(branch=branch)
            if fork_owner.is_same_account(
                other=GitHubAccount(login=pull_request.head_owner.login)
            )
        ]
        open_candidates = [
            pull_request
            for pull_request in candidates
            if pull_request.state is PullRequestState.OPEN
        ]
        chosen = open_candidates or candidates
        return chosen[0].number if chosen else None

    def resolve_pull_request_number(self, *, branch: str) -> int:
        """
        Like :meth:`find_pull_request_number`, but a branch with no upstream pull
        request is an error.

        :raises UpstreamPullRequestNotFound: If the fork has no such pull request.
        """
        number = self.find_pull_request_number(branch=branch)
        if number is None:
            raise UpstreamPullRequestNotFound(
                branch=branch,
                upstream=self.upstream_repository,
                fork_owner=self.fork_owner,
            )
        return number


@dataclass(kw_only=True)
class UpstreamPullRequestReader(PullRequestSource):
    """
    Reads one upstream pull request's checks and review state through GraphQL, which a
    runner reaches and a Claude Code session does not.
    """

    client: GraphQLClient
    """
    How GraphQL queries reach GitHub.
    """

    upstream_repository: Repository
    """
    The repository the fork's pull requests are opened against.
    """

    fork_owner: str
    """
    The owner whose branches this reader will claim as its own.
    """

    @property
    def _repository_variables(self) -> dict[str, Any]:
        """:return: The owner and name every query in this script takes."""
        return {
            QueryVariable.OWNER: self.upstream_repository.owner,
            QueryVariable.NAME: self.upstream_repository.name,
        }

    def pull_requests_from_branch(self, *, branch: str) -> list[BranchPullRequest]:
        data = self.client.execute(
            query=GraphQLDocument.PULL_REQUEST_FOR_BRANCH.read(),
            variables={
                **self._repository_variables,
                QueryVariable.HEAD_REF_NAME: branch,
            },
        )
        return PullRequestForBranchResult.from_json(data=data).pull_requests

    def read_current_state(
        self, *, pull_request_number: int
    ) -> UpstreamPullRequestSnapshot:
        """
        See :meth:`PullRequestSource.read_current_state`.
        """
        listing = GraphQLListing(
            query=GraphQLDocument.REVIEW_THREADS_PAGE.read(),
            read_page=lambda result: (
                ReviewThreadsPageResult.from_json(
                    data=result, read=HasRepository(repository=self.upstream_repository)
                ).pull_request
            ),
            connections={
                QueryVariable.THREAD_CURSOR: lambda page: page.review_threads.page_info,
                QueryVariable.REVIEW_CURSOR: lambda page: page.reviews.page_info,
                QueryVariable.CHECK_CURSOR: lambda page: page.check_page_info,
            },
            variables={
                **self._repository_variables,
                QueryVariable.NUMBER: pull_request_number,
            },
        )
        pages = listing.pages(
            execute=lambda request: self.client.execute(
                query=request.query, variables=request.variables
            )
        )
        threads = self.submitted_threads(
            threads=[thread for page in pages for thread in page.review_threads.threads]
        )
        reviews = [
            review
            for page in pages
            for review in page.reviews.reviews
            if review.is_submitted
        ]
        checks = [page.checks for page in pages if page.checks is not None]
        return replace(
            UpstreamPullRequestSnapshot.assemble(
                pull_request=pages[-1], threads=threads, reviews=reviews
            ),
            checks=GraphQLCheckStatus.over_pages(pages=checks),
        )

    def read_review_threads(self, *, pull_request_number: int) -> list[ReviewThread]:
        return self.read_current_state(pull_request_number=pull_request_number).threads

    def read_review_discussion(self, *, pull_request_number: int) -> ReviewDiscussion:
        return self.read_current_state(pull_request_number=pull_request_number)


@dataclass(frozen=True, kw_only=True)
class UpstreamRestRoute(HasRepository):
    """
    The REST paths reading one upstream repository's pull requests takes.
    """

    @classproperty
    def page_size(cls) -> int:
        """
        The most entries GitHub hands back per page, asked for so a long list takes as
        few requests as it can.
        """
        return 100

    def pull_requests_for_head(self, *, owner: str, branch: str) -> str:
        """
        :param owner: Whose branch to search for.
        :param branch: The branch's name.
        :return: The search for pull requests opened from it, in any state.
        """
        query = urlencode(
            {"head": f"{owner}:{branch}", "state": "all", "per_page": self.page_size},
            safe=":",
        )
        return f"{self.repository.pull_requests_path}?{query}"

    def pull_request(self, *, number: int) -> str:
        """
        :param number: The pull request's number.
        :return: The pull request itself.
        """
        return self.repository.pull_request_path(number=number)

    def reviews(self, *, number: int) -> str:
        """
        :param number: The pull request's number.
        :return: Its reviews, one the reader has not submitted yet included.
        """
        return (
            f"{self.repository.pull_request_reviews_path(number=number)}"
            f"?per_page={self.page_size}"
        )

    def review_comments(self, *, number: int) -> str:
        """
        :param number: The pull request's number.
        :return: Every review comment on it, across all its threads.
        """
        return f"{self.pull_request(number=number)}/comments?per_page={self.page_size}"

    def review_threads(self, *, number: int) -> str:
        """
        The threads with their resolved state - a route of the Claude Code session
        proxy's own, standing in for the GraphQL GitHub keeps that state behind, which
        answers with every thread at once.

        :param number: The pull request's number.
        :return: Its review threads.
        """
        return f"{self.pull_request(number=number)}/ccr/review_threads"

    def check_runs(self, *, commit: GitCommit) -> str:
        """
        :param commit: The commit.
        :return: The check runs reported against it.
        """
        return (
            f"{self.repository.api_path}/commits/{commit}/check-runs"
            f"?per_page={self.page_size}"
        )

    def commit_status(self, *, commit: GitCommit) -> str:
        """
        :param commit: The commit.
        :return: The statuses posted against it.
        """
        return f"{self.repository.api_path}/commits/{commit}/status?per_page={self.page_size}"


@dataclass(kw_only=True)
class RestPullRequestReader(PullRequestSource):
    """
    Reads one upstream pull request's checks and review state over REST, which is what a
    Claude Code session's proxy answers once the upstream is attached to it.
    """

    client: GitHubReader
    """
    How REST requests reach GitHub.
    """

    upstream_repository: Repository
    """
    The repository the fork's pull requests are opened against.
    """

    fork_owner: str
    """
    The owner whose branches this reader will claim as its own.
    """

    @property
    def route(self) -> UpstreamRestRoute:
        """:return: The paths under the upstream."""
        return UpstreamRestRoute(repository=self.upstream_repository)

    def pull_requests_from_branch(self, *, branch: str) -> list[BranchPullRequest]:
        return [
            RestPullRequestSummary.from_json(data=entry).branch_pull_request
            for entry in self.client.get_entries(
                path=self.route.pull_requests_for_head(
                    owner=self.fork_owner, branch=branch
                )
            )
        ]

    def read_current_state(
        self, *, pull_request_number: int
    ) -> UpstreamPullRequestSnapshot:
        """
        See :meth:`PullRequestSource.read_current_state`.
        """
        pull_request = RestPullRequestSummary.from_json(
            data=self.client.get(
                path=self.route.pull_request(number=pull_request_number)
            )
        )
        discussion = self.read_review_discussion(
            pull_request_number=pull_request_number
        )
        return UpstreamPullRequestSnapshot(
            reference=PullRequestReference(
                repository=self.route.repository, number=pull_request.number
            ),
            title=pull_request.title,
            reviews=discussion.reviews,
            threads=discussion.threads,
            checks=self._checks(commit=pull_request.head.commit),
        )

    def read_review_discussion(self, *, pull_request_number: int) -> ReviewDiscussion:
        # Comments first: every review sent by then is in the reviews listed after them.
        comments = self._review_comments(pull_request_number=pull_request_number)
        reviews = [
            review
            for review in self._reviews(pull_request_number=pull_request_number)
            if review.review.is_submitted
        ]
        readable_identifiers = {None, *(review.identifier for review in reviews)}
        return ReviewDiscussion(
            reviews=[review.review for review in reviews],
            threads=self._threads(
                pull_request_number=pull_request_number,
                comments=[
                    comment
                    for comment in comments
                    if comment.review_identifier in readable_identifiers
                ],
            ),
        )

    def _reviews(self, *, pull_request_number: int) -> list[RestReview]:
        """
        :param pull_request_number: The pull request's number.
        :return: Every review GitHub lists to the reader, oldest first.
        """
        return [
            RestReview.from_json(data=entry)
            for page in self.client.get_pages(
                path=self.route.reviews(number=pull_request_number)
            )
            for entry in page
        ]

    def read_review_threads(self, *, pull_request_number: int) -> list[ReviewThread]:
        return self._threads(
            pull_request_number=pull_request_number,
            comments=self._review_comments(pull_request_number=pull_request_number),
        )

    def _review_comments(self, *, pull_request_number: int) -> list[RestReviewComment]:
        """
        :param pull_request_number: The pull request's number.
        :return: Every review comment GitHub lists to the reader.
        """
        return [
            RestReviewComment.from_json(data=entry)
            for page in self.client.get_pages(
                path=self.route.review_comments(number=pull_request_number)
            )
            for entry in page
        ]

    def _threads(
        self, *, pull_request_number: int, comments: list[RestReviewComment]
    ) -> list[ReviewThread]:
        """
        :param pull_request_number: The pull request's number.
        :param comments: The review comments its threads may hold.
        :return: Every review thread with a comment left, in the order GitHub lists
            them.
        """
        comment_by_identifier = {
            comment.database_identifier: comment.comment for comment in comments
        }
        return self.submitted_threads(
            threads=[
                RestReviewThread.from_json(data=entry).thread(
                    comments=comment_by_identifier
                )
                for entry in self.client.get(
                    path=self.route.review_threads(number=pull_request_number)
                )
            ]
        )

    def _checks(self, *, commit: GitCommit) -> CheckStatus | None:
        """
        Read the check runs and the commit statuses, which REST reports apart.

        :param commit: The head commit.
        :return: The checks, or ``None`` when nothing has reported.
        """
        runs = [
            run
            for page in self.client.get_pages(path=self.route.check_runs(commit=commit))
            for run in RestCheckRunPage.from_json(data=page).check_runs
        ]
        statuses = [
            status
            for page in self.client.get_pages(
                path=self.route.commit_status(commit=commit)
            )
            for status in RestCombinedStatusPage.from_json(data=page).statuses
        ]
        return CheckStatus.over(results=runs + statuses)


class ReadSource(StrEnum):
    """
    The two APIs a pull request can be read through.
    """

    REST = "rest"
    """
    REST, the only one a Claude Code cloud session's proxy answers.
    """

    GRAPHQL = "graphql"
    """
    GraphQL, which a runner or a developer's own machine reaches.
    """

    @classmethod
    def detect(cls) -> ReadSource:
        """
        :return: The API the place this runs in can reach.
        """
        if ClaudeCodeVariable.REMOTE.is_true():
            return cls.REST
        return cls.GRAPHQL

    def reader(
        self, *, upstream_repository: Repository, fork_owner: str
    ) -> PullRequestSource:
        """
        :param upstream_repository: The repository to read.
        :param fork_owner: Whose branches to claim.
        :return: The reader for this API, with its own client.
        """
        if self is ReadSource.REST:
            return RestPullRequestReader(
                client=GitHubRestClient(),
                upstream_repository=upstream_repository,
                fork_owner=fork_owner,
            )
        return UpstreamPullRequestReader(
            client=GitHubCommandLineClient(),
            upstream_repository=upstream_repository,
            fork_owner=fork_owner,
        )
