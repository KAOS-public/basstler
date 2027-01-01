"""
Models of a pull request and the checks reported against its head commit, as GitHub's
GraphQL API returns them, and the snapshot a report is rendered from.
"""

from __future__ import annotations

from krrood.patterns.called_positionally import called_positionally

from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import AliasPath, Field, model_validator

from basstler.github.repository import PullRequestReference
from basstler.github.wire_form import PullRequestNumber
from basstler.github.graphql import GraphQLConnection
from basstler.github.review_models import (
    BranchPullRequest,
    PageInfo,
    Review,
    ReviewPage,
    ReviewThread,
    ReviewThreadPage,
    ReviewThreadState,
)
from basstler.github.states import (
    CheckOutcome,
    CombinedCheckState,
    ConclusionOutcome,
    ReviewCommentState,
)
from basstler.github.web_url import AbsentAsEmpty
from basstler.json_model import ValidatedJSONModel

# %% models mirroring the pull request


class CheckResult(ValidatedJSONModel):
    """
    One check reported against the pull request's head commit: a check run, such as a
    GitHub Actions job, or a status posted through the commit-status API.

    Each shape GitHub reports a check in is a subclass naming its own keys.
    """

    name: str
    """
    What the check calls itself.
    """

    outcome: ConclusionOutcome
    """
    Where the check stands.
    """

    target_url: Annotated[str, AbsentAsEmpty()]
    """
    Where the check's own output is, empty when it reported none.
    """

    @property
    def succeeded(self) -> bool:
        """:return: Whether this check reported success."""
        return self.outcome is CheckOutcome.SUCCESS


class GraphQLCheckRun(CheckResult):
    """
    A check run, as GraphQL lists it among a commit's checks.
    """

    kind: Annotated[Literal["CheckRun"], Field(alias="__typename")]
    """
    The GraphQL type a check of this shape carries.
    """

    outcome: Annotated[ConclusionOutcome, Field(alias="conclusion")]
    """
    Where the run stands, pending while it has no conclusion.
    """

    target_url: Annotated[str, AbsentAsEmpty(), Field(alias="detailsUrl")]
    """
    The run's page, empty when it has none.
    """


class GraphQLStatusContext(CheckResult):
    """
    A commit status, as GraphQL lists it among a commit's checks.
    """

    kind: Annotated[Literal["StatusContext"], Field(alias="__typename")]
    """
    The GraphQL type a check of this shape carries.
    """

    name: Annotated[str, Field(alias="context")]
    """
    The context the status was posted under, which names it.
    """

    outcome: Annotated[ConclusionOutcome, Field(alias="state")]
    """
    The state the status was posted with.
    """

    target_url: Annotated[str, AbsentAsEmpty(), Field(alias="targetUrl")]
    """
    The link the status was posted with, empty when it has none.
    """


GraphQLCheck = Annotated[
    GraphQLCheckRun | GraphQLStatusContext, Field(discriminator="kind")
]
"""
One of a commit's checks in GraphQL, read as the shape its GraphQL type names.
"""


class CheckStatus(ValidatedJSONModel):
    """
    Every check reported against the pull request, with GitHub's verdict over them.
    """

    state: CombinedCheckState
    """
    The verdict GitHub computed over all of them.
    """

    results: list[CheckResult]
    """
    Every check, in the order GitHub returned them.
    """

    @classmethod
    def over(cls, *, results: list[CheckResult]) -> CheckStatus | None:
        """
        Gather checks read one by one, computing the verdict GitHub would give them.

        :param results: Every check, in the order to report them.
        :return: The status, or ``None`` when nothing has reported.
        """
        if not results:
            return None
        return cls(
            state=CombinedCheckState.over(
                outcomes=[result.outcome for result in results]
            ),
            results=results,
        )

    @property
    def unsuccessful(self) -> list[CheckResult]:
        """:return: The checks that did not report success."""
        return [result for result in self.results if not result.succeeded]

    @property
    def holding_back(self) -> list[CheckResult]:
        """
        :return: The checks that keep the pull request from passing, as GitHub counts
            them: neither a neutral nor a skipped one does.
        """
        return [
            result
            for result in self.results
            if result.outcome.combined_state is not CombinedCheckState.SUCCESS
        ]

    @property
    def tested_nothing(self) -> bool:
        """
        :return: Whether every check was skipped or neutral, which GitHub counts as
            success although none passed.
        """
        return all(
            result.outcome in {CheckOutcome.NEUTRAL, CheckOutcome.SKIPPED}
            for result in self.results
        )

    @property
    def tested_state(self) -> CombinedCheckState:
        """
        :return: :attr:`state`, or that the commit is untested where
            :attr:`tested_nothing`.
        """
        return CombinedCheckState.NOT_REPORTED if self.tested_nothing else self.state


class GraphQLCheckStatus(CheckStatus):
    """
    One page of a commit's checks, as GitHub's GraphQL API rolls them up.
    """

    results: Annotated[GraphQLConnection[GraphQLCheck], Field(alias="contexts")]
    """
    The checks on this page, in the order GitHub returned them.
    """

    page_info: Annotated[PageInfo, Field(alias="pageInfo")]
    """
    Whether another page of checks follows, and the cursor to request it with.
    """

    @called_positionally
    @model_validator(mode="before")
    @classmethod
    def read_page_info(cls, data: Any) -> Any:
        """
        :param data: The rolled-up checks, whose page info GitHub nests in the list.
        :return: The checks, with the page info beside the list.
        """
        return {**data, "pageInfo": data["contexts"].get("pageInfo")}

    @classmethod
    def over_pages(cls, *, pages: list[GraphQLCheckStatus]) -> CheckStatus | None:
        """
        :param pages: Every page of the checks, first page first.
        :return: All their checks under the verdict read last, or ``None`` when nothing
            has reported.
        """
        if not pages:
            return None
        return CheckStatus(
            state=pages[-1].state,
            results=[result for page in pages for result in page.results],
        )


class Commit(ValidatedJSONModel):
    """
    A commit, carrying the checks reported against it.
    """

    checks: Annotated[GraphQLCheckStatus | None, Field(alias="statusCheckRollup")]
    """
    The checks reported against this commit, absent when none have reported.
    """


class PullRequestCommit(ValidatedJSONModel):
    """
    One entry of a pull request's commit list, which wraps the commit itself.
    """

    commit: Commit
    """
    The commit this entry stands for.
    """


class PullRequest(ValidatedJSONModel):
    """
    One upstream pull request, as a single page of the review-threads query reads it.
    """

    reference: Annotated[
        PullRequestReference, Field(alias="number"), PullRequestNumber()
    ]
    """
    The pull request, on the repository it was read from.
    """

    title: str
    """
    Its title.
    """

    commits: GraphQLConnection[PullRequestCommit]
    """
    The commits the query selected, which is the head commit alone.
    """

    reviews: ReviewPage
    """
    The page of reviews this response carried.
    """

    review_threads: Annotated[ReviewThreadPage, Field(alias="reviewThreads")]
    """
    The page of review threads this response carried.
    """

    @property
    def checks(self) -> GraphQLCheckStatus | None:
        """
        The page of checks reported against the head commit.

        GitHub hangs the combined checks off the commit rather than the pull request.

        :return: The checks, or ``None`` when nothing has reported.
        """
        if not self.commits:
            return None
        return self.commits[-1].commit.checks

    @property
    def check_page_info(self) -> PageInfo:
        """
        Where the page of checks stands, which is the end when nothing has reported.
        """
        if self.checks is None:
            return PageInfo(has_next_page=False, end_cursor=None)
        return self.checks.page_info


@dataclass(frozen=True, kw_only=True)
class ReviewDiscussion:
    """
    What the reviewers of one pull request said that everyone can read.
    """

    reviews: list[Review]
    """
    Every submitted review, oldest first.
    """

    threads: list[ReviewThread]
    """
    Every review thread, in the order GitHub returned them.
    """


@dataclass(frozen=True, kw_only=True)
class UpstreamPullRequestSnapshot(ReviewDiscussion):
    """
    Everything read from one upstream pull request in a single run.
    """

    reference: PullRequestReference
    """
    The pull request, on the upstream repository.
    """

    title: str
    """
    The pull request's title.
    """

    checks: CheckStatus | None
    """
    The checks reported against the head commit, absent when none have reported.
    """

    @classmethod
    def assemble(
        cls,
        *,
        pull_request: PullRequest,
        threads: list[ReviewThread],
        reviews: list[Review],
    ) -> UpstreamPullRequestSnapshot:
        """
        Combine a parsed pull request with every thread and review its pages carried.

        :param pull_request: The pull request, as the last page read it.
        :param threads: Every thread gathered across the paged reads.
        :param reviews: Every review gathered across the paged reads.
        :return: The assembled snapshot.
        """
        return cls(
            reference=pull_request.reference,
            title=pull_request.title,
            reviews=reviews,
            threads=threads,
            checks=pull_request.checks,
        )

    @property
    def unresolved_threads(self) -> list[ReviewThread]:
        """:return: The threads still awaiting action."""
        return [thread for thread in self.threads if not thread.is_resolved]

    def thread(self, *, identifier: str) -> ReviewThread:
        """
        Look one thread up by its node identifier.

        :param identifier: The thread's node identifier.
        :return: The matching thread.
        :raises KeyError: If no thread carries that identifier.
        """
        for thread in self.threads:
            if thread.identifier == identifier:
                return thread
        raise KeyError(identifier)


class PullRequestForBranchResult(ValidatedJSONModel):
    """
    What :attr:`GraphQLDocument.PULL_REQUEST_FOR_BRANCH` returns.
    """

    pull_requests: Annotated[
        GraphQLConnection[BranchPullRequest],
        Field(validation_alias=AliasPath("repository", "pullRequests")),
    ]
    """
    Every pull request the head-branch search matched, newest first.
    """


class ReviewThreadsPageResult(ValidatedJSONModel):
    """
    What :attr:`GraphQLDocument.REVIEW_THREADS_PAGE` returns.
    """

    pull_request: Annotated[
        PullRequest, Field(validation_alias=AliasPath("repository", "pullRequest"))
    ]
    """
    The pull request, carrying one page of its review threads.
    """


# %% the review threads of every open pull request


class ListedThreadComment(ValidatedJSONModel):
    """
    A comment of a review thread, read only for its name and state.
    """

    identifier: Annotated[int | None, Field(alias="databaseId")] = None
    """
    What other comments name it by, ``None`` when it was not read.
    """

    state: ReviewCommentState = ReviewCommentState.SUBMITTED
    """
    Whether it is submitted, which one read without a state is.
    """


class ListedReviewThread(ReviewThreadState):
    """
    A review thread, with its first comment as the only one that is read.
    """

    first_comment: Annotated[
        ListedThreadComment, Field(validation_alias=AliasPath("comments", "nodes", 0))
    ] = ListedThreadComment()
    """
    The comment that opened the thread, submitted when the thread itself is.
    """

    @property
    def is_unresolved(self) -> bool:
        """:return: Whether everyone can read the thread and it is not resolved."""
        return (
            self.first_comment.state is ReviewCommentState.SUBMITTED
            and not self.is_resolved
        )


class ReviewThreadStatePage(ValidatedJSONModel):
    """
    The first page of a pull request's review threads, each read only for whether it is
    submitted and resolved.
    """

    threads: Annotated[list[ListedReviewThread], Field(alias="nodes")]
    """
    The threads on the page.
    """

    has_next_page: Annotated[
        bool, Field(validation_alias=AliasPath("pageInfo", "hasNextPage"))
    ] = False
    """
    Whether the pull request has more threads than these.
    """

    @property
    def unresolved_count(self) -> int | None:
        """
        How many of :attr:`threads` are not resolved, ``None`` when none is but more
        threads follow, any of which may be unresolved.
        """
        count = sum(thread.is_unresolved for thread in self.threads)
        return None if count == 0 and self.has_next_page else count

    @property
    def unresolved_openings(self) -> tuple[int | None, ...] | None:
        """
        The comment that began each thread not resolved, ``None`` when more threads
        follow.
        """
        if self.has_next_page:
            return None
        return tuple(
            thread.first_comment.identifier
            for thread in self.threads
            if thread.is_unresolved
        )


class PullRequestReviewState(ValidatedJSONModel):
    """
    How far one open pull request's review is: how many reviews it has, and its review
    threads, each read only for whether it is resolved.
    """

    reference: Annotated[
        PullRequestReference, Field(alias="number"), PullRequestNumber()
    ]
    """
    The pull request, on the repository it was read from.
    """

    thread_page: Annotated[ReviewThreadStatePage, Field(alias="reviewThreads")]
    """
    The first page of its review threads.
    """

    review_count: Annotated[
        int, Field(validation_alias=AliasPath("reviews", "totalCount"))
    ]
    """
    How many reviews were submitted on it.
    """


class OpenPullRequestThreadsPage(ValidatedJSONModel):
    """
    One page of a repository's open pull requests, with where it stands in the list.
    """

    pull_requests: Annotated[list[PullRequestReviewState], Field(alias="nodes")]
    """
    The pull requests on this page.
    """

    page_info: Annotated[PageInfo, Field(alias="pageInfo")]
    """
    Whether another page follows, and the cursor to request it with.
    """


class OpenPullRequestThreadsResult(ValidatedJSONModel):
    """
    What :attr:`GraphQLDocument.OPEN_PULL_REQUEST_THREADS` returns.
    """

    page: Annotated[
        OpenPullRequestThreadsPage,
        Field(validation_alias=AliasPath("repository", "pullRequests")),
    ]
    """
    One page of the repository's open pull requests.
    """
