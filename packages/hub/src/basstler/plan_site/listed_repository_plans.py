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

    plans_by_repository_name: dict[str, PlanDirectory] = field(default_factory=dict)
    """
    Each published repository's plans, by its ``owner/name`` folded to one case, as
    GitHub names a repository regardless of case.
    """

    def add(self, *, repository: Repository, plans: PlanDirectory) -> None:
        """
        :param repository: A repository the site publishes.
        :param plans: The plans its notes hold.
        """
        self.plans_by_repository_name[repository.full_name.casefold()] = plans

    def read(self, *, repository: Repository) -> PlanDirectory | None:
        return self.plans_by_repository_name.get(repository.full_name.casefold())
