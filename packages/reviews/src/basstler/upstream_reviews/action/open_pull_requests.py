"""
Reading the upstream's open pull requests through the fork's own Action, for a session
whose credential cannot reach the upstream's API.

The session pushes an :class:`OpenPullRequestsRequest` on a branch of its own; the run
reads the upstream with the runner's own token and commits an
:class:`OpenPullRequestsAnswer` onto that branch; the session fetches it. Nothing is
ever written to the upstream.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterable, Mapping
from typing import Annotated, Literal

from pydantic import Field

from basstler.github.pull_request_record import (
    PullRequestHead,
    PullRequestRecord,
)
from basstler.github.repository import Repository
from basstler.github.repository_access import PullRequestReader
from basstler.github.wire_form import RepositoryFullName
from basstler.json_model import ValidatedJSONModel
from basstler.upstream_reviews.action.exchange import (
    ActionAnswer,
    ActionRequest,
    ActionRequestKind,
)

# %% what the run finds


class UpstreamPullRequests(ValidatedJSONModel):
    """
    The open upstream pull requests opened from the fork's branches.
    """

    fork: Annotated[Repository, RepositoryFullName()]
    """
    The fork whose branches are reviewed.
    """

    pull_request_by_branch: Mapping[str, int]
    """
    Each fork branch under review, and the upstream pull request reviewing it.
    """

    def pull_request_for(self, *, head: PullRequestHead) -> int | None:
        """:param head: A fork pull request's head.
        :return: The open upstream pull request opened from it, ``None`` when there is
            none or the head lives outside the fork."""
        if head.repository != self.fork.full_name:
            return None
        return self.pull_request_by_branch.get(head.branch)

    @classmethod
    def from_api_records(
        cls, *, records: Iterable[PullRequestRecord], fork: Repository
    ) -> UpstreamPullRequests:
        """
        :param records: The upstream's open pull requests.
        :param fork: The fork whose branches to look for.
        :return: The ones whose head is a branch of *fork*.
        :raises MissingPullRequestFieldError: If a record omits its number or its head.
        """
        return cls(
            fork=fork,
            pull_request_by_branch=PullRequestHead.numbers_by_branch(
                records=records, repository=fork.full_name
            ),
        )


# %% the exchange


class OpenPullRequestsRequest(ActionRequest):
    """
    A request for the upstream's open pull requests opened from the fork's branches.
    """

    upstream: Annotated[Repository, RepositoryFullName()]
    """
    The repository to read.
    """

    fork: Annotated[Repository, RepositoryFullName()]
    """
    The fork whose branches to look for.
    """

    kind: Literal[ActionRequestKind.OPEN_PULL_REQUESTS] = Field(
        default=ActionRequestKind.OPEN_PULL_REQUESTS, kw_only=True
    )
    """
    Always the read of the upstream's open pull requests.
    """

    @classmethod
    def fresh(
        cls, *, upstream: Repository, fork: Repository
    ) -> OpenPullRequestsRequest:
        """
        :param upstream: The repository to read.
        :param fork: The fork whose branches to look for.
        :return: A request with an identifier of its own.
        """
        return cls(
            request_identifier=secrets.token_hex(8), upstream=upstream, fork=fork
        )


class OpenPullRequestsAnswer(ActionAnswer):
    """
    The upstream pull requests the run found opened from the fork's branches.
    """

    upstream_pull_requests: UpstreamPullRequests
    """
    Each fork branch under upstream review, and the pull request reviewing it.
    """

    @classmethod
    def answering(
        cls, *, request: OpenPullRequestsRequest, upstream: PullRequestReader
    ) -> OpenPullRequestsAnswer:
        """
        :param request: The branch's request.
        :param upstream: What reads the upstream, with the runner's credential.
        :return: What the run commits.
        """
        return cls(
            request_identifier=request.request_identifier,
            upstream_pull_requests=UpstreamPullRequests.from_api_records(
                records=upstream.open_pull_requests(), fork=request.fork
            ),
        )
