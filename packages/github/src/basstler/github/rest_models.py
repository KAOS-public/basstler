"""
Models of a pull request's REST responses, each parsed into the same models a GraphQL
read builds.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Annotated, Any
from urllib.parse import urlsplit

from pydantic import ConfigDict, Field

from basstler.github.pull_request_models import (
    CheckResult,
)
from basstler.github.account import GitHubAccount
from basstler.github.review_models import (
    Author,
    BranchPullRequest,
    Review,
    ReviewComment,
    ReviewThread,
    ThreadComment,
)
from basstler.github.states import (
    ConclusionOutcome,
    PullRequestState,
    RestPullRequestState,
    ReviewState,
)
from basstler.git.branch import Branch
from basstler.git.commit import GitCommit
from basstler.github.wire_form import CommitObjectHash, WireForm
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


class CommitAuthor(ValidatedJSONModel):
    """
    Whom git names as the author of a commit.
    """

    name: str
    """
    The name git was set up with, which need be no account's.
    """

    email: str
    """
    Their address, whatever account it belongs to.
    """


class CommitContent(ValidatedJSONModel):
    """
    What git holds of a commit REST lists.
    """

    author: CommitAuthor
    """
    Who wrote it.
    """


class RestPullRequestCommit(RestResponse, ValidatedJSONModel):
    """
    One commit of a pull request, as REST lists it.
    """

    commit: CommitContent
    """
    What git holds of it.
    """


class RestPullRequestFile(RestResponse, ValidatedJSONModel):
    """
    One file a pull request changes, as REST lists it.
    """

    path: Annotated[PurePosixPath, Field(alias="filename")]
    """
    The file, from the repository's root.
    """

    changes: int
    """
    How many of its lines were added and deleted.
    """

    patch: str | None = None
    """
    The changed lines, ``None`` for a file of no text or of too much.
    """


class WrittenReviewComment(RestResponse, ValidatedJSONModel):
    """
    One comment on the lines of any pull request of a repository.
    """

    author: Annotated[GitHubAccount | None, Field(alias="user")]
    """
    Whose account posted it, ``None`` once the account is gone.
    """

    body: str
    """
    What it says.
    """

    created_at: datetime
    """
    When it was posted.
    """

    pull_request_url: str
    """
    The REST address of its pull request.
    """

    identifier: Annotated[int | None, Field(alias="id")] = None
    """
    What other comments name it by, ``None`` when nothing says.
    """

    answered_comment: Annotated[int | None, Field(alias="in_reply_to_id")] = None
    """
    The comment it answers, ``None`` when it begins a thread.
    """

    review_identifier: Annotated[int | None, Field(alias="pull_request_review_id")] = (
        None
    )
    """
    The review it is part of, ``None`` when it names none.
    """

    submitted_at: datetime | None = None
    """
    When its review was sent, ``None`` while no review of it was read.
    """

    @property
    def sent_at(self) -> datetime:
        """
        When others could first read it, which for one written into a review is the
        moment that was sent.
        """
        return self.submitted_at or self.created_at

    @property
    def pull_request_number(self) -> int:
        """
        The number its pull request's address ends with.
        """
        return int(PurePosixPath(urlsplit(self.pull_request_url).path).name)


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

    commit: Annotated[GitCommit | None, Field(alias="commit_id"), CommitObjectHash()]
    """
    The head commit the review was submitted against, ``None`` where GitHub no longer
    knows it.
    """

    submitted_at: str | None = None
    """
    When the review was submitted, as an ISO 8601 timestamp, left out while it is not.
    """

    identifier: Annotated[int | None, Field(alias="id")] = None
    """
    GitHub's numeric identifier, which the review's comments name.
    """

    @property
    def sent_at(self) -> datetime | None:
        """
        :attr:`submitted_at` as a moment.
        """
        if self.submitted_at is None:
            return None
        return datetime.fromisoformat(self.submitted_at)

    @property
    def review(self) -> Review:
        """:return: The review, as the report reads it."""
        return Review(
            author=self.author,
            state=self.state,
            body=self.body or "",
            submitted_at=self.submitted_at,
        )


class RestReviewComment(
    RestResponse,
    ReviewComment,
    config=ConfigDict(
        alias_generator=RenamedKeys(
            keys={
                "database_identifier": "id",
                "review_identifier": "pull_request_review_id",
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

    review_identifier: int | None = None
    """
    The review the comment is part of, ``None`` when it names none.
    """

    @property
    def comment(self) -> ThreadComment:
        """:return: The comment, as its thread holds it."""
        return ThreadComment(
            database_identifier=self.database_identifier,
            author=self.author,
            body=self.body,
            quoted_code=self.quoted_code,
            created_at=self.created_at,
            page_url=self.page_url,
        )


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

    @property
    def opening(self) -> int | None:
        """
        The comment that began the thread, ``None`` once all of it was deleted.
        """
        return next(iter(self.comment_identifiers), None)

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
