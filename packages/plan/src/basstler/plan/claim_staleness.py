"""
Whether a claim's holder still shows signs of life: a renewal, a commit on the item's
branch or a comment on its pull request within the time the plan sets.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from http import HTTPStatus
from typing import Annotated

import pydantic

from basstler.git.branch import Branch
from basstler.github.client import GitHubAttemptReader, GitHubResponse
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.repository import Repository
from basstler.json_model import ValidatedJSONModel
from basstler.plan.model import PlanItem, PlanManifest

# %% what a check finds


class ClaimLife(StrEnum):
    """
    Whether a claim is still held, as a check finds it.
    """

    LIVE = "live"
    """
    Its holder showed a sign of life within the time; no one else may take the item.
    """

    STALE = "stale"
    """
    Its holder showed no sign of life within the time; someone else may take the item.
    """

    NOT_CHECKED = "not checked"
    """
    A read the check needed failed, so the claim is neither live nor stale.
    """


@dataclass(frozen=True)
class ClaimState:
    """
    What a check found of one claim.
    """

    life: ClaimLife
    """
    Whether the claim is still held.
    """

    unread: str | None = None
    """
    The read that failed, for a claim left :attr:`ClaimLife.NOT_CHECKED`.
    """


class BranchHead(ValidatedJSONModel):
    """
    The latest commit of a branch, as GitHub describes the branch.
    """

    committed_at: Annotated[
        pydantic.AwareDatetime,
        pydantic.Field(
            validation_alias=pydantic.AliasPath("commit", "commit", "committer", "date")
        ),
    ]
    """
    When the latest commit was committed.
    """


# %% the check


@dataclass(frozen=True, kw_only=True)
class ClaimStaleness:
    """
    Checks a claim for its holder's signs of life at one time.
    """

    client: GitHubAttemptReader
    """
    Reads the item's branch and pull request.
    """

    checked_at: datetime
    """
    When the claim is checked.
    """

    def state_of(self, plan: PlanManifest, item: PlanItem) -> ClaimState:
        """
        :param plan: The plan holding the item, which sets how long a claim lives.
        :param item: A claimed item of the plan.
        :return: Whether the claim is live, stale or not checked; GitHub is read only
            for a claim not renewed within the time.
        """
        since = self.checked_at - plan.claim_stale_after()
        if item.claim.renewed_at >= since:
            return ClaimState(ClaimLife.LIVE)
        repository = plan.repository_of(item)
        branch_state = self.branch_state(repository, item, since)
        if branch_state.life is not ClaimLife.STALE:
            return branch_state
        return self.pull_request_state(repository, item, since)

    def branch_state(
        self, repository: Repository, item: PlanItem, since: datetime
    ) -> ClaimState:
        """
        :return: Live if the item's branch was committed to since *since*, stale if it
            was not or is not pushed, and not checked if GitHub does not say which.
        """
        if item.branch is None:
            return ClaimState(ClaimLife.STALE)
        path = repository.branch_path(Branch(repository, item.branch))
        branch = self.client.attempt_get(path)
        if branch.failure is None:
            committed_at = BranchHead.from_json(branch.body).committed_at
            return ClaimState(
                ClaimLife.LIVE if committed_at >= since else ClaimLife.STALE
            )
        if not self.is_not_found(branch):
            return ClaimState(ClaimLife.NOT_CHECKED, f"{branch.failure}")
        readable = self.client.attempt_get(repository.api_path)
        if readable.failure is not None:
            return ClaimState(ClaimLife.NOT_CHECKED, f"{readable.failure}")
        return ClaimState(ClaimLife.STALE)

    def pull_request_state(
        self, repository: Repository, item: PlanItem, since: datetime
    ) -> ClaimState:
        """
        :return: Live if the item's pull request was commented on since *since*, stale
            if it was not or there is none, and not checked if GitHub does not say.
        """
        number = item.pull_request_number
        if number is None:
            return ClaimState(ClaimLife.STALE)
        for path in (
            repository.issue_comments_since_path(number, since),
            repository.review_comments_since_path(number, since),
        ):
            comments = self.client.attempt_get(path)
            if comments.failure is not None:
                return ClaimState(ClaimLife.NOT_CHECKED, f"{comments.failure}")
            if comments.body:
                return ClaimState(ClaimLife.LIVE)
        return ClaimState(ClaimLife.STALE)

    @staticmethod
    def is_not_found(response: GitHubResponse) -> bool:
        """
        :param response: A failed read.
        :return: Whether GitHub answered that the resource does not exist.
        """
        return (
            isinstance(response.failure, GitHubRequestFailed)
            and response.failure.status == HTTPStatus.NOT_FOUND
        )
