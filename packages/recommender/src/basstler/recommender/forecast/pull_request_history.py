"""
When each pull request of a repository was opened, merged and closed.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from functools import cached_property
from typing import Annotated

from pydantic import AliasPath, Field

from basstler.github.client import GitHubClient
from basstler.github.repository import Repository
from basstler.github.rest_models import PullRequestNumber, RestResponse

# %% one pull request


class PullRequestLifetime(RestResponse, PullRequestNumber):
    """
    One pull request with the times its state changed, whether listed or read on its
    own.
    """

    title: str
    """
    Its title.
    """

    head_branch_name: Annotated[
        str, Field(validation_alias=AliasPath("head", "ref"), alias="head_branch_name")
    ]
    """
    The branch it was opened from.
    """

    base_branch_name: Annotated[
        str, Field(validation_alias=AliasPath("base", "ref"), alias="base_branch_name")
    ]
    """
    The branch it merges into, as last read.
    """

    created_at: datetime
    """
    When it was opened.
    """

    merged_at: datetime | None = None
    """
    When it merged, ``None`` while it has not.
    """

    closed_at: datetime | None = None
    """
    When it closed, merged or not, ``None`` while it is open.
    """

    additions: int | None = None
    """
    How many lines it adds, ``None`` when read from a listing, which leaves it out.
    """

    deletions: int | None = None
    """
    How many lines it deletes, ``None`` when read from a listing, which leaves it out.
    """

    @property
    def opened_on(self) -> date:
        """
        The day it was opened, in UTC.
        """
        return self.created_at.astimezone(UTC).date()

    @property
    def merged_on(self) -> date | None:
        """
        The day it merged, in UTC, ``None`` while it has not.
        """
        return None if self.merged_at is None else self.merged_at.astimezone(UTC).date()

    @property
    def closed_on(self) -> date | None:
        """
        The day it closed, in UTC, ``None`` while it is open.
        """
        return None if self.closed_at is None else self.closed_at.astimezone(UTC).date()

    @property
    def is_open(self) -> bool:
        """
        Whether it is neither merged nor closed.
        """
        return self.closed_at is None

    @property
    def changed_line_count(self) -> int | None:
        """
        How many lines it adds and deletes together, ``None`` while they were not read.
        """
        if self.additions is None or self.deletions is None:
            return None
        return self.additions + self.deletions

    def as_known_on(self, *, day: date) -> PullRequestLifetime:
        """
        :param day: The day whose first moment it is looked at from.
        :return: It without what happened from that day on.
        """
        if self.closed_on is None or self.closed_on < day:
            return self
        return replace(self, merged_at=None, closed_at=None)


# %% every pull request


@dataclass(frozen=True, kw_only=True)
class PullRequestHistory:
    """
    Every pull request of one repository.
    """

    pull_requests: tuple[PullRequestLifetime, ...]
    """
    The pull requests, in no particular order.
    """

    @classmethod
    def read(
        cls, *, client: GitHubClient, repository: Repository
    ) -> PullRequestHistory:
        """
        :param client: The GitHub client to list with.
        :param repository: The repository to list.
        :return: Its pull requests, open and closed; no lines are counted.
        """
        return cls(
            pull_requests=tuple(
                PullRequestLifetime.from_json(data=entry)
                for entry in client.get_entries(
                    path=f"/{repository.every_pull_request_path}"
                )
            )
        )

    def with_open_lines_counted(
        self, *, client: GitHubClient, repository: Repository
    ) -> PullRequestHistory:
        """
        :param client: The GitHub client to read with.
        :param repository: The repository the pull requests are opened on.
        :return: The history with every open pull request read on its own.
        """
        return PullRequestHistory(
            pull_requests=tuple(
                PullRequestLifetime.from_json(
                    data=client.get(
                        path=f"/{repository.pull_request_path(number=known.number)}"
                    )
                )
                if known.is_open
                else known
                for known in self.pull_requests
            )
        )

    @cached_property
    def by_number(self) -> dict[int, PullRequestLifetime]:
        """
        Each pull request, by its number.
        """
        return {known.number: known for known in self.pull_requests}

    @cached_property
    def by_head_branch_name(self) -> dict[str, PullRequestLifetime]:
        """
        The pull request opened last from each branch, by the branch's name.
        """
        return {
            known.head_branch_name: known
            for known in sorted(self.pull_requests, key=lambda known: known.number)
        }

    @property
    def open_pull_requests(self) -> Iterable[PullRequestLifetime]:
        """
        The pull requests still open.
        """
        return (known for known in self.pull_requests if known.is_open)

    def as_known_on(self, *, day: date) -> PullRequestHistory:
        """
        :param day: The day whose first moment the history is looked at from.
        :return: The pull requests opened before that day, without what happened to them
            from it on.
        """
        return PullRequestHistory(
            pull_requests=tuple(
                known.as_known_on(day=day)
                for known in self.pull_requests
                if known.opened_on < day
            )
        )
