"""
What a ranking says of itself: for whom it was made, by which release of basstler, and
what was read for it and what was not.
"""

from __future__ import annotations

from typing import Annotated

from basstler.github.pull_request_source import RepositoryListing
from basstler.github.repository import Repository
from basstler.github.repository_visibility import RepositoryVisibility
from basstler.github.wire_form import RepositoryFullName
from basstler.json_model import ValidatedJSONModel

# %% what was read


class RankedRepository(ValidatedJSONModel):
    """
    One repository whose plans and open issues were ranked.
    """

    repository: Annotated[Repository, RepositoryFullName()]
    """
    The repository.
    """

    visibility: RepositoryVisibility
    """
    Who can read it, its plans and issues included.
    """

    plan_ids: tuple[str, ...]
    """
    Each plan read from its notes.
    """


# %% what was not


class UnreadWork(ValidatedJSONModel):
    """
    Work the ranking may lack, since reading it failed or the site leaves it out.
    """

    repository: Annotated[Repository, RepositoryFullName()]
    """
    The repository the work is in.
    """

    plan_id: str | None
    """
    The one plan that was not read, ``None`` when it is the whole repository or a
    listing of it.
    """

    reason: str
    """
    Why it was not read.
    """

    listing: RepositoryListing | None = None
    """
    What of the repository was not read whole, ``None`` when it is all of it or one
    plan, or when an older release made the ranking, which does not say.
    """

    @property
    def may_hide_issues(self) -> bool:
        """
        Whether an open issue of the repository may be missing from the ranking.
        """
        return self.plan_id is None and self.listing in (
            None,
            RepositoryListing.ISSUES,
            RepositoryListing.PULL_REQUESTS,
        )

    @property
    def notice(self) -> str:
        """
        What a terminal says of it.
        """
        place = f"{self.repository}/{self.plan_id}" if self.plan_id else self.repository
        return f"Not read, so tasks may be missing: {place}: {self.reason}"


# %% the whole


class RankingOrigin(ValidatedJSONModel):
    """
    For whom a ranking was made, by which release, and from what.
    """

    account_id: int | None
    """
    The number of the GitHub account the work was ranked for, ``None`` when whom it is
    for is unknown.
    """

    basstler_version: str
    """
    The version of the basstler release that ranked the work.
    """

    repositories: tuple[RankedRepository, ...]
    """
    Every repository read.
    """

    unread: tuple[UnreadWork, ...]
    """
    Every repository, plan and listing that could not be read, empty when all were.

    A pull request whose changed lines could not be read is left out: its task is listed
    without a size.
    """

    @property
    def ranked_repositories(self) -> tuple[Repository, ...]:
        """
        The repository of each of :attr:`repositories`.
        """
        return tuple(ranked.repository for ranked in self.repositories)
