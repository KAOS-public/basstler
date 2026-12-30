"""
Where the site publishes the plan pages a page links to.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from basstler.github.repository import Repository
from basstler.plan_site.hub import SiteAddress

# %% the addresses


@dataclass(frozen=True, kw_only=True)
class PublishedPlanPages:
    """
    The plan pages of one repository's notes, and of every other repository the site
    publishes, as the site serves them.
    """

    site_address: SiteAddress
    """
    The address the site is served from.
    """

    notes_repository: Repository
    """
    The repository whose notes hold the linking page's plan.
    """

    def plan_page_url(
        self, *, plan_id: str, notes_repository: Repository | None = None
    ) -> str:
        """
        :param plan_id: The plan's id.
        :param notes_repository: The repository whose notes hold the plan, ``None`` for
            :attr:`notes_repository`.
        :return: The address the plan's page is served from.
        """
        return self.site_address.plan_url(
            repository=notes_repository or self.notes_repository,
            plan_identifier=plan_id,
        )


# %% the mixin


@dataclass(kw_only=True)
class HasPublishedPlanPages:
    """
    Links other plans' pages.
    """

    published_plan_pages: PublishedPlanPages | None = field(default=None, kw_only=True)
    """
    Where the plan pages linked to are published, or ``None`` when they have no known
    address.
    """
