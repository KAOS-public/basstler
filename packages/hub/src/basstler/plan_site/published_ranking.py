"""
The ranking of what to work on next, read from the plan site that publishes it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from basstler.github.client import GitHubResponse, RetryPolicy
from basstler.github.repository import GitHubAddress, Repository
from basstler.plan_site.__main__ import SiteFile
from basstler.plan_site.exceptions import (
    RankingOutdated,
    RankingUnreadable,
    RegistryFileMissing,
)
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan_site.published_site import SiteFileClient
from basstler.plan_site.recommendations import OutdatedRanking, Recommendations
from basstler.plan_site.site_repository import PlanSiteCommand

# %% the published ranking


@dataclass(frozen=True, kw_only=True)
class PublishedRanking:
    """
    The ranking of what to work on next, as a registry's plan site publishes it.
    """

    registry: Repository
    """
    The repository whose hub file names the site.
    """

    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)
    """
    When a read is asked again: the site answered with a server error or did not answer,
    a refused connection and a redirect loop among these.
    """

    def read(self, *, remote_root: str = GitHubAddress.WEB) -> Recommendations:
        """
        :param remote_root: Where the registry's notes are fetched from.
        :return: The ranking of the site's latest build, which holds the diverse day.
        :raises RegistryFileMissing: If the registry's notes hold no hub file.
        :raises RankingOutdated: If an older release made the site's ranking.
        :raises RankingUnreadable: If the hub file names no site, or the site gives no
            ranking.
        """
        hub = self.readable_hub(remote_root=remote_root)
        answer = SiteFileClient(
            api_root=SiteFileClient.requested_address(
                address=hub.site_address.hub_url
            ).rstrip("/"),
            retry_policy=self.retry_policy,
        ).attempt_get(path=SiteFile.RECOMMENDATIONS.as_posix())
        ranking = Recommendations.from_published_file(content=answer.body)
        if ranking is None:
            raise self.refusal_of(answer=answer, site_url=hub.site_url)
        return ranking

    def refusal_of(
        self, *, answer: GitHubResponse, site_url: str | None
    ) -> RankingOutdated | RankingUnreadable:
        """
        :param answer: What the site answered, which is no ranking this release reads.
        :param site_url: The site's address.
        :return: What to raise for it.
        """
        dated = OutdatedRanking.from_published_file(content=answer.body)
        if dated is None:
            return RankingUnreadable(
                registry=self.registry, site_url=site_url, failure=answer.failure
            )
        return RankingOutdated(
            registry=self.registry,
            site_url=site_url,
            built_at=dated.built_at,
            build_command=PlanSiteCommand.BUILD_START,
        )

    def readable_hub(self, *, remote_root: str) -> PlanHub:
        """
        :param remote_root: Where the registry's notes are fetched from.
        :return: The registry's hub file, naming a site that can be read.
        :raises RegistryFileMissing: If the registry's notes hold no hub file.
        :raises RankingUnreadable: If the hub file names no such site.
        """
        hub = PlanHub.from_registry(registry=self.registry, remote_root=remote_root)
        if hub is None:
            raise RegistryFileMissing(
                registry=self.registry, path=SiteProjectLocation.PLAN_HUB
            )
        if hub.site_address is None:
            raise RankingUnreadable(registry=self.registry, site_url=None)
        if not SiteFileClient.can_read(address=hub.site_url):
            raise RankingUnreadable(registry=self.registry, site_url=hub.site_url)
        return hub
