"""
Models of a pull request's REST responses, each parsed into the same models a GraphQL
read builds.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any

from pydantic import AliasPath, ConfigDict, Field

from basstler.github.pull_request_models import (
    CheckResult,
)
from basstler.github.review_models import (
    Author,
    BranchPullRequest,
    Review,
    ReviewComment,
    ReviewThread,
    ThreadComment,
)
from basstler.github.states import (
    CheckOutcome,
    CombinedCheckState,
    ConclusionOutcome,
    PullRequestState,
    RestPullRequestState,
    ReviewState,
)
from basstler.git.branch import Branch
from basstler.github.wire_form import WireForm
from basstler.github.exceptions import RepositoryUnknown
from basstler.github.repository import HasRepository, Repository
from basstler.github.web_url import AbsentAsEmpty, HasWebUrl
from basstler.json_model import ObjectReader, RenamedKeys, ValidatedJSONModel

# %% models mirroring the REST data


class RestResponse:
    """
    A model of one whole response a REST read parses, not of an object nested in one.
    """


@dataclass(frozen=True, kw_only=True)
class PullRequestEnd(Branch[Repository]):
    """
    One end of a pull request - the branch it is opened from or merges into - at the
    commit the branch pointed at when it was read.
    """

    commit: str
    """
    The hash of the commit the branch pointed at.
    """

    @property
    def branch(self) -> Branch[Repository]:
        """
        :return: The branch itself, apart from the commit it was read at.
        """
        return Branch(repository=self.repository, name=self.name)


class PullRequestEndForm(WireForm[PullRequestEnd], ObjectReader):
    """
    A pull request's end, written as the object REST names it with: the branch, its
    commit and the repository it is of, ``null`` once that repository is deleted.
    """

    @property
    def read_keys(self) -> frozenset[str]:
        return frozenset({"ref", "sha", "repo", "full_name"})

    @staticmethod
    def names_repository(*, value: dict[str, Any]) -> bool:
        """
        :param value: A pull request's end, as REST names it.
        :return: Whether its repository still exists.
        """
        return value["repo"] is not None

    def read(self, *, value: Any, read: HasRepository | None) -> PullRequestEnd:
        if not self.names_repository(value=value):
            raise RepositoryUnknown(owned_text=value["ref"])
        return PullRequestEnd(
            repository=Repository.parse(text=value["repo"]["full_name"]),
            name=value["ref"],
            commit=value["sha"],
        )

    def write(self, *, owned: PullRequestEnd) -> dict[str, Any]:
        return {
            "ref": owned.name,
            "sha": owned.commit,
            "repo": {"full_name": owned.repository.full_name},
        }


class PullRequestNumber(ValidatedJSONModel):
    """
    A pull request as every REST resource of one names it: by its number.
    """

    number: int
    """
    Its number on the repository it is opened on.
    """


class PullRequestPage(PullRequestNumber, HasWebUrl):
    """
    A pull request named by its number and its page.
    """


class PullRequestAtHead(PullRequestNumber):
    """
    A pull request and the commit its branch points at.
    """

    head: Annotated[PullRequestEnd, PullRequestEndForm()]
    """
    The branch it was opened from.
    """

    def is_at(self, *, other: PullRequestAtHead) -> bool:
        """
        :param other: A pull request.
        :return: Whether it is the same pull request at the same head commit.
        """
        return self.number == other.number and self.head.commit == other.head.commit


class RestPullRequestSummary(RestResponse, PullRequestAtHead, PullRequestPage):
    """
    One pull request as REST describes it, whether listed or read on its own.
    """

    title: str
    """
    Its title.
    """

    state: RestPullRequestState
    """
    Whether it is open or closed.
    """

    merged_at: str | None
    """
    When it merged, as an ISO 8601 timestamp, absent unless it closed by merging.
    """

    base: Annotated[PullRequestEnd, PullRequestEndForm()]
    """
    The branch it merges into.
    """

    @classmethod
    def from_listing(
        cls, *, entries: Iterable[dict[str, Any]]
    ) -> list[RestPullRequestSummary]:
        """
        :param entries: The entries of a listing of pull requests.
        :return: The pull requests listed, leaving out each whose head's repository was
            deleted.
        """
        return [
            cls.from_json(data=entry)
            for entry in entries
            if PullRequestEndForm.names_repository(value=entry["head"])
        ]

    @property
    def merged(self) -> bool:
        """:return: Whether it closed by merging."""
        return self.merged_at is not None

    @property
    def branch_pull_request(self) -> BranchPullRequest:
        """
        :return: The summary a branch search compares, in the lifecycle GraphQL names.
        """
        if self.merged:
            state = PullRequestState.MERGED
        else:
            state = PullRequestState[self.state.name]
        return BranchPullRequest(
            number=self.number,
            state=state,
            head_owner=Author(login=self.head.repository.owner),
        )


class IssueUpdate(RestResponse, ValidatedJSONModel):
    """
    One issue or pull request as the issue listing names it, with its last update.
    """

    number: int
    """
    Its number on the repository.
    """

    updated_at: datetime
    """
    When anything about it last changed.
    """

    pull_request_web_url: Annotated[HasWebUrl | None, Field(alias="pull_request")] = (
        None
    )
    """
    The web address of the pull request it is, ``None`` for a plain issue.
    """


class RestReview(RestResponse, ValidatedJSONModel):
    """
    One review, as REST lists it, whose body and submission time are null until it is
    submitted.
    """

    author: Annotated[Author, Field(alias="user")]
    """
    Whoever submitted the review.
    """

    state: ReviewState
    """
    The verdict the reviewer submitted.
    """

    body: str | None
    """
    The review's summary text.
    """

    submitted_at: str | None
    """
    When the review was submitted, as an ISO 8601 timestamp.
    """

    @property
    def review(self) -> Review:
        """:return: The review, as the report reads it."""
        return Review(
            author=self.author,
            state=self.state,
            body=self.body or "",
            submitted_at=self.submitted_at or "",
        )


class RestReviewComment(
    RestResponse,
    ReviewComment,
    config=ConfigDict(
        alias_generator=RenamedKeys(
            keys={
                "database_identifier": "id",
                "author": "user",
                "quoted_code": "diff_hunk",
                "page_url": "html_url",
            }
        )
    ),
):
    """
    One review comment, as REST lists every comment on a pull request.
    """

    @property
    def comment(self) -> ThreadComment:
        """:return: The comment, as its thread holds it."""
        return ThreadComment(**asdict(self))


class RestReviewThread(RestResponse, ValidatedJSONModel):
    """
    One review thread, as a Claude Code session's proxy reports it: its state and
    location, and the comments in it named by identifier only.
    """

    is_resolved: Annotated[bool, Field(alias="resolved")]
    """
    Whether a reviewer has marked the thread resolved.
    """

    is_outdated: Annotated[bool, Field(alias="outdated")]
    """
    Whether the diff hunk the thread was anchored to has since changed.
    """

    path: str
    """
    The file the thread is attached to.
    """

    line: int | None
    """
    The line the thread is attached to, absent once the hunk is outdated.
    """

    comment_identifiers: Annotated[list[int], Field(alias="comment_ids")]
    """
    The comments in the thread, oldest first.
    """

    def thread(self, *, comments: dict[int, ThreadComment]) -> ReviewThread:
        """
        Fill the thread in with its comments.

        The route carries no identifier of the thread's own, so its first comment's
        stands in for one. A comment deleted since the comments were listed is left out
        rather than failing the whole read.

        :param comments: Every comment on the pull request, by identifier.
        :return: The thread, as the report reads it.
        """
        return ReviewThread(
            identifier=str(self.comment_identifiers[0]),
            is_resolved=self.is_resolved,
            is_outdated=self.is_outdated,
            path=self.path,
            line=self.line,
            comments=[
                comments[identifier]
                for identifier in self.comment_identifiers
                if identifier in comments
            ],
        )


ACTIONS_EXPRESSION_OPENING = "${{"
"""
What opens an expression in a GitHub Actions workflow.
"""


class RestCheckRun(CheckResult):
    """
    A check run, as the REST check-runs listing returns it.
    """

    outcome: Annotated[ConclusionOutcome, Field(alias="conclusion")]
    """
    Where the run stands, pending while it has no conclusion.
    """

    target_url: Annotated[str, AbsentAsEmpty(), Field(alias="details_url")]
    """
    The run's page, empty when it has none.
    """

    check_suite_identifier: Annotated[
        int | None, Field(validation_alias=AliasPath("check_suite", "id"))
    ] = None
    """
    The number of the check suite holding the run, which holds the checks of one
    workflow run; a later suite has a higher one. ``None`` when GitHub names none.
    """

    @property
    def names_unexpanded_matrix(self) -> bool:
        """
        Whether its name still holds the expression of a matrix that was cancelled or
        skipped before GitHub expanded it.
        """
        return ACTIONS_EXPRESSION_OPENING in self.name


class AnnotationLevel(StrEnum):
    """
    How severe a check run's annotation is.
    """

    NOTICE = "notice"
    WARNING = "warning"
    FAILURE = "failure"


class CheckRunAnnotation(ValidatedJSONModel):
    """
    One line a check run flagged, as the REST annotations listing returns it.
    """

    path: Path
    """
    The file it flags, relative to the repository's root.
    """

    start_line: int
    """
    The first line of the file it flags.
    """

    annotation_level: AnnotationLevel
    """
    How severe it is.
    """

    message: str
    """
    What it says.
    """

    title: str | None = None
    """
    What it is about, when the check run gave it a title.
    """

    @property
    def quoted_line(self) -> str:
        """:return: The annotation as one line of a quoted excerpt."""
        return (
            f"{self.annotation_level}: {self.path.as_posix()}:{self.start_line}: "
            f"{self.message}"
        )


class RestCommitStatus(CheckResult):
    """
    A commit status, as the REST combined-status response lists it.
    """

    name: Annotated[str, Field(alias="context")]
    """
    The context the status was posted under, which names it.
    """

    outcome: Annotated[ConclusionOutcome, Field(alias="state")]
    """
    The state the status was posted with.
    """


class RestCheckRunPage(RestResponse, ValidatedJSONModel):
    """
    One page of the check runs reported against a commit.
    """

    check_runs: list[RestCheckRun]
    """
    The check runs on this page.
    """


@dataclass(frozen=True, kw_only=True)
class CommitCheckRuns:
    """
    Every check run reported against one commit.
    """

    runs: tuple[RestCheckRun, ...]
    """
    The check runs, in the order GitHub lists them.
    """

    @classmethod
    def from_pages(cls, *, pages: list[Any]) -> CommitCheckRuns:
        """
        :param pages: Every page of the commit's check-runs listing.
        :return: The check runs on them.
        """
        return cls(
            runs=tuple(
                run
                for page in pages
                for run in RestCheckRunPage.from_json(data=page).check_runs
            )
        )

    @property
    def current(self) -> list[RestCheckRun]:
        """
        The check runs without those of a check suite cancelled for a later one.
        """
        suites = {run.check_suite_identifier for run in self.runs} - {None}
        replaced = {
            suite for suite in suites if self._is_replaced(check_suite_identifier=suite)
        }
        return [run for run in self.runs if run.check_suite_identifier not in replaced]

    def _is_replaced(self, *, check_suite_identifier: int) -> bool:
        """
        :param check_suite_identifier: One of the commit's check suites.
        :return: Whether checks of it were cancelled and one later suite runs again
            every check of it that did not pass.
        """
        failed = [
            run
            for run in self.runs
            if run.check_suite_identifier == check_suite_identifier
            and run.outcome.combined_state is CombinedCheckState.FAILURE
            and not run.names_unexpanded_matrix
        ]
        if all(run.outcome is not CheckOutcome.CANCELLED for run in failed):
            return False
        failed_names = {run.name for run in failed}
        later_names: dict[int, set[str]] = {}
        for run in self.runs:
            if (
                run.check_suite_identifier is not None
                and run.check_suite_identifier > check_suite_identifier
            ):
                later_names.setdefault(run.check_suite_identifier, set()).add(run.name)
        return any(failed_names <= names for names in later_names.values())


class RestCombinedStatusPage(RestResponse, ValidatedJSONModel):
    """
    One page of the statuses posted against a commit.

    Its own combined state is left unread: GitHub reports it pending when nothing has
    posted at all, which would misreport a commit no status applies to.
    """

    statuses: list[RestCommitStatus]
    """
    The statuses on this page.
    """
