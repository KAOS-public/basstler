"""
A GitHub issue and its comments, and the requests that open, comment on, close and
list issues.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal
from urllib.parse import urlencode

from pydantic import Field

from basstler.class_property import classproperty
from basstler.github.account import GitHubAccount
from basstler.github.client import GitHubReader, HttpMethod, RepositoryWrite
from basstler.github.post import GitHubPost, PostMarkdown
from basstler.github.repository import PullRequestReference
from basstler.github.review_models import Author
from basstler.github.web_url import HasWebUrl
from basstler.json_model import JSONModel, ValidatedJSONModel

MAXIMUM_ISSUES_PER_PAGE = 100
"""
The most issues GitHub lists on one page.
"""

# %% the values an issue's state is written in


class IssueState(StrEnum):
    """
    The states an issue is listed or set in.
    """

    OPEN = "open"
    CLOSED = "closed"

    ALL = "all"
    """
    Every issue, open or closed: a listing's filter, never a state to set.
    """


class ClosingReason(StrEnum):
    """
    Why an issue is closed, or was opened again.
    """

    COMPLETED = "completed"
    """
    What the issue asked for is done.
    """

    NOT_PLANNED = "not_planned"
    """
    Nobody is going to do it.
    """

    DUPLICATE = "duplicate"
    """
    Another issue asks for the same.
    """

    REOPENED = "reopened"
    """
    It is open again.
    """


# %% an issue as GitHub returns it


class Issue(ValidatedJSONModel):
    """
    One issue of a repository.
    """

    number: int
    """
    Its number in the repository.
    """

    url: Annotated[str, Field(alias="html_url")]
    """
    Its page on GitHub.
    """

    title: str
    """
    Its title.
    """


class ListedPullRequest(ValidatedJSONModel):
    """
    What the issues API says of an issue that is a pull request.
    """

    merged_at: datetime | None = None
    """
    When it was merged, ``None`` when it was not.
    """


class AuthoredIssue(Issue):
    """
    One issue of a repository, with who opened it and who it is assigned to.
    """

    author: Annotated[GitHubAccount, Field(alias="user")]
    """
    The account that opened it.
    """

    assignees: tuple[GitHubAccount, ...]
    """
    The accounts it is assigned to.
    """

    listed_pull_request: Annotated[
        ListedPullRequest | None, Field(alias="pull_request")
    ] = None
    """
    The pull request it is, ``None`` for an issue that is none: the issues API lists
    pull requests among the issues.
    """

    def is_assigned_only_to_others(self, *, account: GitHubAccount | None) -> bool:
        """
        :param account: The account the ranking is for, ``None`` when it is unknown.
        :return: Whether the issue has assignees and that account is none of them.
        """
        return bool(self.assignees) and account not in self.assignees


class DatedIssue(AuthoredIssue):
    """
    One issue of a repository, with when it was opened, last updated and closed.
    """

    opened_at: datetime = Field(alias="created_at", kw_only=True)
    """
    When it was opened.
    """

    updated_at: datetime = field(kw_only=True)
    """
    When anything happened on it last, whoever did it.
    """

    closed_at: datetime | None = None
    """
    When it was closed, ``None`` while it is open.
    """

    closing_reason: Annotated[ClosingReason | None, Field(alias="state_reason")] = None
    """
    Why it was closed, ``None`` when nothing says, as for every pull request.
    """

    is_draft: Annotated[bool, Field(alias="draft")] = False
    """
    Whether it is a draft pull request, which an issue never is.
    """

    @property
    def is_open_pull_request(self) -> bool:
        """
        Whether it is a pull request that is neither merged nor closed.
        """
        return self.listed_pull_request is not None and self.closed_at is None

    @property
    def is_pull_request_closed_unmerged(self) -> bool:
        """
        Whether it is a pull request that was closed without merging.
        """
        return (
            self.listed_pull_request is not None
            and self.closed_at is not None
            and self.listed_pull_request.merged_at is None
        )

    @property
    def was_dropped(self) -> bool:
        """
        Whether it was closed without what it was for being done.
        """
        return self.is_pull_request_closed_unmerged or self.closing_reason in (
            ClosingReason.NOT_PLANNED,
            ClosingReason.DUPLICATE,
        )


# %% what is sent to GitHub


class NewIssue(RepositoryWrite):
    """
    An issue to open.
    """

    title: str
    """
    The issue's title.
    """

    body: Annotated[GitHubPost, PostMarkdown()]
    """
    The issue's description.
    """

    labels: list[str]
    """
    The names of the labels it is opened with.
    """

    @classproperty
    def method(cls) -> HttpMethod:
        return HttpMethod.POST

    @property
    def path(self) -> str:
        return self.repository.issues_path


class IssueWrite(RepositoryWrite, ABC):
    """
    A change to one issue or pull request, which GitHub numbers alike.
    """

    number: Annotated[int, Field(exclude=True)]
    """
    The issue's or pull request's number in the repository.
    """


class IssueComment(IssueWrite):
    """
    A comment on an issue or pull request, as it is posted.
    """

    body: Annotated[GitHubPost, PostMarkdown()]
    """
    The comment.
    """

    @classproperty
    def method(cls) -> HttpMethod:
        return HttpMethod.POST

    @property
    def path(self) -> str:
        return self.repository.issue_comments_path(number=self.number)


class IssueCommentEdit(RepositoryWrite):
    """
    A new body for a comment already posted on an issue or pull request.
    """

    comment: Annotated[int, Field(exclude=True)]
    """
    The comment's own number, unique across the repository.
    """

    body: Annotated[GitHubPost, PostMarkdown()]
    """
    The comment's new body.
    """

    @classproperty
    def method(cls) -> HttpMethod:
        return HttpMethod.PATCH

    @property
    def path(self) -> str:
        return self.repository.issue_comment_path(comment=self.comment)


class ListedIssueComment(HasWebUrl):
    """
    One comment of an issue or pull request, as its comment listing describes it.
    """

    identifier: Annotated[int, Field(alias="id")]
    """
    The comment's own number, unique across the repository.
    """

    body: str
    """
    The comment's Markdown.
    """

    updated_at: datetime
    """
    When the comment was posted or last edited.
    """


@dataclass(frozen=True, kw_only=True)
class PostedIssueComment(JSONModel):
    """
    A comment GitHub has recorded, with who posted it and when.
    """

    body: str
    """
    The comment's Markdown.
    """

    author_login: str
    """
    The GitHub login of whoever posted the comment, :attr:`Author.unknown_login` when
    the account is gone.
    """

    created_at: str
    """
    When the comment was posted, as GitHub's ISO 8601 timestamp.
    """

    @classmethod
    def from_json(cls, *, data: dict[str, Any]) -> PostedIssueComment:
        return cls(
            body=data["body"],
            author_login=Author.from_json(data=data["user"]).login,
            created_at=data["created_at"],
        )

    @classmethod
    def read_all_on(
        cls, *, pull_request: PullRequestReference, github: GitHubReader
    ) -> list[PostedIssueComment]:
        """
        :param pull_request: The pull request to read.
        :param github: Lists its comments.
        :return: Every comment on the pull request itself, oldest first.
        """
        return [
            cls.from_json(data=entry)
            for entry in github.get_entries(
                path=pull_request.repository.issue_comments_path(
                    number=pull_request.number
                )
            )
        ]

    def to_json(self) -> dict[str, Any]:
        """
        :return: The comment in the shape GitHub's issue-comments API returns it.
        """
        return {
            "body": self.body,
            "user": {"login": self.author_login},
            "created_at": self.created_at,
        }

    def formatted(self) -> str:
        """
        :return: The comment as a ``[<login> @ <created_at>]`` line, then its body.
        """
        return f"[{self.author_login} @ {self.created_at}]\n{self.body}"


class IssueClosing(IssueWrite):
    """
    The closing of an issue.
    """

    closing_reason: Annotated[ClosingReason | None, Field(alias="state_reason")] = None
    """
    Why it is closed, or ``None`` to leave the reason unset.
    """

    state: Literal[IssueState.CLOSED] = IssueState.CLOSED
    """
    The state the issue is set to.
    """

    @classproperty
    def method(cls) -> HttpMethod:
        return HttpMethod.PATCH

    @property
    def path(self) -> str:
        return self.repository.issue_path(number=self.number)


@dataclass(frozen=True, kw_only=True)
class IssueListing:
    """
    The query narrowing a listing of a repository's issues.
    """

    creator: str | None = None
    """
    The login of who opened every listed issue, ``None`` for anybody.
    """

    labels: str | None = None
    """
    The label every listed issue carries, ``None`` for issues with any labels.
    """

    state: IssueState = IssueState.OPEN
    """
    The state every listed issue is in.
    """

    per_page: int = MAXIMUM_ISSUES_PER_PAGE
    """
    How many issues the listing holds.
    """

    since: datetime | None = None
    """
    The earliest last update a listed issue has, ``None`` for any.
    """

    @property
    def query(self) -> str:
        """
        The listing's query string, leaving out every filter not set.
        """
        parameters = {
            **asdict(self),
            "since": None if self.since is None else self.since.isoformat(),
        }
        return urlencode(
            {key: value for key, value in parameters.items() if value is not None}
        )
