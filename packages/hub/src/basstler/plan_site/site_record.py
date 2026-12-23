"""
What the notes a clone fetched say of the plan site.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.personal_notes.fetched_notes import FetchedNotes
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.locations import SiteProjectLocation, SiteWorkflowLocation
from basstler.plan_site.site_repository import SiteRepository


@dataclass(frozen=True, kw_only=True)
class FetchedSiteRecord:
    """
    The files about the plan site on a clone's fetched notes branch.
    """

    notes: FetchedNotes
    """
    The fetched notes.
    """

    @property
    def is_from_configured_remote(self) -> bool:
        """
        Whether the notes came from the remote a plan save looks for the site on, not
        from the one the checked out branch follows.
        """
        return self.notes.serving_remote == self.notes.branch.location.remote

    @property
    def lists_a_site(self) -> bool:
        """
        Whether the notes hold a hub file.
        """
        return self.notes.text_of(path=SiteProjectLocation.PLAN_HUB) is not None

    @property
    def has_dispatch_workflow(self) -> bool:
        """
        Whether the notes hold the workflow starting the site's build on a push.
        """
        return (
            self.notes.text_of(path=SiteWorkflowLocation.PLAN_SITE_DISPATCH) is not None
        )

    def hub(self) -> PlanHub | None:
        """
        :return: The hub file, ``None`` where the notes hold none or an empty one.
        :raises MissingHubFileKeyError: If it names no hub registry.
        """
        return PlanHub.from_yaml(
            text=self.notes.text_of(path=SiteProjectLocation.PLAN_HUB)
        )

    def site_repository(self) -> SiteRepository | None:
        """
        :return: The repository the site is built in, ``None`` where the configured
            remote's notes record none.
        """
        if not self.is_from_configured_remote:
            return None
        return SiteRepository.recorded_in(
            read_file=lambda path: self.notes.text_of(path=path)
        )
