"""
What one build of the site publishes, and which repositories it names.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field, replace

from basstler.github.pull_request_source import PullRequestSource
from basstler.github.repository import PullRequestReference, Repository
from basstler.plan.dependencies import PlanDirectory
from basstler.plan.model import PlanDocument
from basstler.plan_site.publication_scope import (
    PublicationScope,
    PublicationSelection,
)
from basstler.plan_site.unnamed_repositories import HasUnnamedRepositories
from basstler.recommender.ranking_origin import RankingOrigin


@dataclass(kw_only=True)
class SitePublication(HasUnnamedRepositories):
    """
    Learns which repositories a build may publish as it comes upon them, and leaves the
    others unnamed.
    """

    scope: PublicationScope
    """
    Which repositories the build may publish.
    """

    named_repositories: set[Repository] = field(default_factory=set)
    """
    The repositories found so far that the build may publish, and so may name.
    """

    def select(self, *, repositories: Iterable[Repository]) -> PublicationSelection:
        """
        Note which of the repositories may be named and which may not.

        :param repositories: Repositories the build came upon.
        :return: What the build may publish of those it did not come upon before.
        """
        known = self.named_repositories | self.unnamed_repositories.repositories
        selection = self.scope.select(
            repositories=tuple(
                repository
                for repository in dict.fromkeys(repositories)
                if repository not in known
            )
        )
        self.named_repositories.update(selection.published_repositories)
        self.unnamed_repositories.repositories.update(selection.left_out_repositories)
        return selection

    def select_listed(
        self, *, repositories: tuple[Repository, ...]
    ) -> tuple[Repository, ...]:
        """
        :meth:`select` from the hub file's list, counting those whose visibility was not
        read.

        :param repositories: The repositories the hub file lists.
        :return: Those of them the site publishes.
        """
        selection = self.select(repositories=repositories)
        self.unnamed_repositories.withhold(named=selection.unreadable_repositories)
        return selection.published_repositories

    def leave_unnamed_what_plans_name(
        self, *, plan_directories: Iterable[PlanDirectory]
    ) -> None:
        """
        :meth:`select` from the repositories that readable plans, or items of them, are
        on.

        :param plan_directories: The plans the site publishes.
        """
        plans = [
            plan
            for directory in plan_directories
            for manifest in directory.directory.glob(f"*/{PlanDocument.MANIFEST}")
            if (plan := directory.plan(plan_id=manifest.parent.name)) is not None
        ]
        self.select(
            repositories=(
                repository
                for plan in plans
                for repository in (
                    Repository.parse(text=plan.default_repository),
                    *(plan.repository_of(item=item) for item in plan.items),
                )
            )
        )

    def leave_unnamed_upstreams_of(
        self,
        *,
        references: Iterable[PullRequestReference],
        pull_request_source: PullRequestSource,
    ) -> None:
        """
        :meth:`select` from the upstreams of the forks the pull requests are in.

        :param references: The pull requests about to be read.
        :param pull_request_source: What tells what a repository was forked from.
        """
        lineages = (
            pull_request_source.fork_lineage_of(repository=reference.repository)
            for reference in references
        )
        self.select(
            repositories=(
                lineage.upstream_repository
                for lineage in lineages
                if lineage is not None
            )
        )

    def without_unnamed_repositories(self, *, origin: RankingOrigin) -> RankingOrigin:
        """
        :param origin: A ranking's origin.
        :return: The same without what it says was not read of a repository that may not
            be named, which is counted instead.
        """
        return replace(
            origin,
            unread=tuple(
                work
                for work in origin.unread
                if not self.unnamed_repositories.withhold(named=(work.repository,))
            ),
        )
