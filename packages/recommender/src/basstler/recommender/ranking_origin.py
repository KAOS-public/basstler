"""
What a ranking says of itself: for whom it was made, by which release of basstler, and
what was read for it and what was not.
"""

from __future__ import annotations

from typing import Annotated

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

    place: str
    """
    Where the work is: ``owner/repo``, or ``owner/repo/plan-id`` for one plan.
    """

    reason: str
    """
    Why it was not read.
    """

    @property
    def notice(self) -> str:
        """
        What a terminal says of it.
        """
        return f"Not read, so tasks may be missing: {self.place}: {self.reason}"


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
    Everything that could not be read, empty when the ranking is whole.
    """

    @property
    def ranked_repositories(self) -> tuple[Repository, ...]:
        """
        The repository of each of :attr:`repositories`.
        """
        return tuple(ranked.repository for ranked in self.repositories)
