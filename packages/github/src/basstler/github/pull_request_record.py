"""
A pull request as GitHub's REST API answers it, listed or read on its own.

A fetch that drops a field is not partially correct, so an answer omitting a required
one is rejected rather than defaulted.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Self

from pydantic import Field

from basstler.class_property import classproperty
from basstler.exit_codes import CommandFailure, StackExitCode
from basstler.github.account import GitHubAccount
from basstler.github.constants import MergeableState
from basstler.github.label import RepositoryLabel
from basstler.github.pull_request_changes import BranchTip
from basstler.github.repository import Repository
from basstler.github.rest_models import PullRequestNumber
from basstler.github.states import CombinedCheckState, RestPullRequestState
from basstler.github.web_url import AbsentAsEmpty
from basstler.github.wire_form import RepositoryResource
from basstler.json_model import ValidatedJSONModel


@dataclass(kw_only=True)
class MissingPullRequestFieldError(CommandFailure, ValueError):
    """
    Raised when a fetched pull request omits a field the board is derived from.

    A fetch that drops a field is not partially correct: absent and legitimately empty
    are different facts, and defaulting one to the other is what makes bad board data
    indistinguishable from good.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.USAGE

    field_name: str
    """
    The field of :class:`RestPullRequestDetails` that was absent.
    """
    pull_request_number: int | None
    """
    The pull request it was absent from, or ``None`` when the number itself is.
    """

    def __str__(self) -> str:
        """:return: Which field is missing, and from where."""
        subject = (
            f"pull request {self.pull_request_number}"
            if self.pull_request_number is not None
            else "a fetched pull request"
        )
        return (
            f"{subject} has no '{self.field_name}'; the board cannot be derived from a "
            f"fetch that omits it"
        )


# %% the two ends of a pull request


class PullRequestHead(BranchTip):
    """
    The branch a pull request would merge, where it lives, and the commit it is at.
    """

    repository: Annotated[Repository | None, RepositoryResource(), Field(alias="repo")]
    """
    The repository the head branch lives in, ``None`` once that repository is deleted.
    """


class BaseRepository(ValidatedJSONModel):
    """
    The repository a pull request is opened on, as its base names it.
    """

    default_branch: str
    """
    The name of its default branch.
    """


class PullRequestBaseBranch(ValidatedJSONModel):
    """
    The branch a pull request would merge into.
    """

    branch: Annotated[str, Field(alias="ref")]
    """
    The branch's name.
    """

    repository: Annotated[BaseRepository | None, Field(alias="repo")] = None
    """
    The repository the branch is in, ``None`` when the answer does not describe it.
    """

    @property
    def is_default_branch(self) -> bool | None:
        """
        Whether it is its repository's default branch, ``None`` when the answer does not
        say.
        """
        if self.repository is None:
            return None
        return self.branch == self.repository.default_branch


# %% the pull request


class RestPullRequestDetails(PullRequestNumber):
    """
    One pull request with everything the board and the plan site read of it.
    """

    state: RestPullRequestState
    """
    Whether it is open or closed, a merged one included among the closed.
    """

    draft: bool
    """
    Whether its author has yet reviewed it themselves.
    """

    head: PullRequestHead
    """
    The branch it would merge: the stack node it names.
    """

    base: PullRequestBaseBranch
    """
    The branch it would merge into: its parent in the stack.
    """

    labels: list[RepositoryLabel]
    """
    The labels it carries, which the workflow reads as state.
    """

    title: str | None = None
    """
    Its title, which prefills the upstream pull request.
    """

    body: Annotated[str, AbsentAsEmpty()] = ""
    """
    Its description, read for the session link and the promotion prefill.
    """

    merged_at: datetime | None = None
    """
    When GitHub merged it, ``None`` for one never merged through GitHub.
    """

    assignees: list[GitHubAccount] = Field(default_factory=list)
    """
    The accounts it is assigned to.
    """

    requested_reviewers: list[GitHubAccount] | None = None
    """
    The accounts asked to review it, ``None`` when the answer leaves them out.
    """

    mergeable_state: MergeableState | None = None
    """
    GitHub's own verdict on whether it currently conflicts with its base, which a
    listing leaves out.
    """

    additions: int | None = None
    """
    How many lines it adds, which a listing leaves out.
    """

    deletions: int | None = None
    """
    How many lines it deletes, which a listing leaves out.
    """

    @classmethod
    def from_json(cls, *, data: dict[str, Any], read: object = None) -> Self:
        """
        :meth:`.ValidatedJSONModel.from_json`, naming the pull request and the field an
        answer omits.

        :raises MissingPullRequestFieldError: If the answer omits a required field, or
            one of its ends omits a part of itself.
        """
        omitted = cls.omitted_fields(data=data) or [
            name
            for name, end in (
                ("head", PullRequestHead),
                ("base", PullRequestBaseBranch),
            )
            if data[name] is None or end.omitted_fields(data=data[name])
        ]
        if omitted:
            raise MissingPullRequestFieldError(
                field_name=omitted[0], pull_request_number=data.get("number")
            )
        return super().from_json(data=data, read=read)

    @property
    def label_names(self) -> list[str]:
        """
        The names of :attr:`labels`.
        """
        return [label.name for label in self.labels]

    @property
    def changed_line_count(self) -> int | None:
        """
        How many lines it adds and deletes together, ``None`` when the answer leaves
        them out.
        """
        if self.additions is None or self.deletions is None:
            return None
        return self.additions + self.deletions

    @classmethod
    def numbers_by_branch(
        cls, *, pull_requests: Iterable[RestPullRequestDetails], repository: Repository
    ) -> dict[str, int]:
        """
        :param pull_requests: Fetched pull requests.
        :param repository: A repository their heads may live in.
        :return: The number of the pull request opened from each branch of *repository*.
        """
        return {
            pull_request.head.branch: pull_request.number
            for pull_request in pull_requests
            if pull_request.head.repository == repository
        }


# %% the checks on a pull request's head


class CommitChecks(ABC):
    """
    Reading the verdict over the checks reported on one commit.
    """

    @abstractmethod
    def check_state(self, *, commit: str) -> CombinedCheckState:
        """:param commit: The commit the checks ran on.
        :return: The verdict over every check run and commit status reported on it."""
