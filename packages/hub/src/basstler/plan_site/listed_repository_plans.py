"""
The plans of every repository the hub lists, as the site checked them out.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from basstler.github.repository import Repository
from basstler.plan.dependencies import PlanDirectory, RepositoryPlansReader

# %% the reader


@dataclass(kw_only=True)
class ListedRepositoryPlans(RepositoryPlansReader):
    """
    The plans of each repository the site publishes, so an entry naming one resolves
    against its notes without another fetch; a repository the site does not publish
    cannot be read.
    """

    plans_by_repository: dict[Repository, PlanDirectory] = field(default_factory=dict)
    """
    Each published repository's plans.
    """

    def add(self, *, repository: Repository, plans: PlanDirectory) -> None:
        """
        :param repository: A repository the site publishes.
        :param plans: The plans its notes hold.
        """
        self.plans_by_repository[repository] = plans

    def read(self, *, repository: Repository) -> PlanDirectory | None:
        return self.plans_by_repository.get(repository)
