"""
Finds what a site build read for its ranking, and what it could not read.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.github.pull_request_source import PullRequestSource, RepositoryListing
from basstler.github.release_version import InstalledBuild
from basstler.github.repository import Repository
from basstler.package_map import Distribution
from basstler.plan_site.hub_page import SkippedPage
from basstler.recommender.ranking_origin import (
    RankedRepository,
    RankingOrigin,
    UnreadWork,
)
from basstler.recommender.task_source import RepositoryWork
from basstler.recommender.work_task import WaitingReason, WaitingWork


# %% the reader


@dataclass(frozen=True, kw_only=True)
class RankingOriginReader:
    """
    Says of one build's ranking whom it is for and what it was made from.
    """

    pull_request_source: PullRequestSource
    """
    Where the build read pull requests and issues from.
    """

    repositories: tuple[RepositoryWork, ...]
    """
    The work that was ranked.
    """

    left_out: tuple[SkippedPage, ...]
    """
    The repositories and plans the site does not publish, which are not ranked.
    """

    waiting: tuple[WaitingWork, ...]
    """
    The work the ranking found waiting.
    """

    def read(self) -> RankingOrigin:
        """
        :return: The ranking's origin, whose account is unknown when nothing was ranked.
        """
        return RankingOrigin(
            account_id=next(
                (
                    work.owner.account_id
                    for work in self.repositories
                    if work.owner is not None
                ),
                None,
            ),
            basstler_version=InstalledBuild.read(
                distribution=Distribution.RECOMMENDER
            ).version,
            repositories=self.ranked_repositories,
            unread=(
                *self.unpublished,
                *self.unread_pull_requests,
                *self.unread_listings,
                *self.unread_upstreams,
            ),
        )

    @property
    def ranked_repositories(self) -> tuple[RankedRepository, ...]:
        """
        Each of :attr:`repositories` with who can read it and its plans.
        """
        return tuple(
            RankedRepository(
                repository=work.repository,
                visibility=self.pull_request_source.visibility_of(
                    repository=work.repository
                ),
                plan_ids=tuple(resolver.plan.id for resolver in work.plans),
            )
            for work in self.repositories
        )

    @property
    def unpublished(self) -> tuple[UnreadWork, ...]:
        """
        Each repository and plan of :attr:`left_out`.
        """
        return tuple(
            UnreadWork(
                repository=page.repository, plan_id=page.plan_id, reason=page.reason
            )
            for page in self.left_out
        )

    @property
    def unread_pull_requests(self) -> tuple[UnreadWork, ...]:
        """
        Each repository whose pull requests a plan names and the build could not read.
        """
        return tuple(
            UnreadWork(
                repository=repository,
                plan_id=None,
                reason=(
                    f"its {RepositoryListing.PULL_REQUESTS}: {failure.error_message()}"
                ),
                listing=RepositoryListing.PULL_REQUESTS,
            )
            for repository in self.named_repositories
            if (
                failure := self.pull_request_source.read_failure_of(
                    repository=repository
                )
            )
            is not None
        )

    @property
    def unread_listings(self) -> tuple[UnreadWork, ...]:
        """
        Each listing that could not be read whole, of a ranked repository or of one
        whose pull requests a plan names.
        """
        ranked = (work.repository for work in self.repositories)
        return tuple(
            UnreadWork(
                repository=repository,
                plan_id=None,
                reason=f"its {listing}: {failure}",
                listing=listing,
            )
            for repository in dict.fromkeys((*ranked, *self.named_repositories))
            for listing, failure in self.pull_request_source.listing_failures_of(
                repository=repository
            ).items()
        )

    @property
    def named_repositories(self) -> tuple[Repository, ...]:
        """
        Each repository a pull request a plan names is on, once.
        """
        return tuple(
            dict.fromkeys(
                reference.repository
                for work in self.repositories
                for resolver in work.plans
                for reference in resolver.pull_request_references
            )
        )

    @property
    def unread_upstreams(self) -> tuple[UnreadWork, ...]:
        """
        Each pull request that waits only since its upstream could not be read.
        """
        return tuple(
            UnreadWork(
                repository=work.repository,
                plan_id=None,
                reason=f"{work.title}: {work.reason}",
                listing=RepositoryListing.UPSTREAM_PULL_REQUESTS,
            )
            for work in self.waiting
            if work.reason is WaitingReason.UPSTREAM_UNREAD
        )
