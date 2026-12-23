"""
The items of every plan on the personal-notes branch, as the work a forecast is about.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

from basstler.git.commands import GitCommandRunner
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.plan.collision_forecast.change_forecast import WorkDescription
from basstler.plan.collision_forecast.exceptions import UnknownWorkError
from basstler.plan.dependencies import DependencyReference, ItemReference
from basstler.plan.model import (
    ItemStatus,
    ManifestKey,
    PlanDocument,
    PlanItem,
    PlanManifest,
)

# %% one item


@dataclass(frozen=True, kw_only=True)
class PlannedItem:
    """
    An item together with the plan it belongs to.
    """

    manifest: PlanManifest
    """
    The plan.
    """

    item: PlanItem
    """
    The item.
    """

    @property
    def label(self) -> str:
        """
        The item as another plan names it, ``<plan-id>/<item-id>``.
        """
        return ItemReference(
            item_identifier=self.item.identifier, plan_id=self.manifest.identifier
        ).text

    @property
    def description(self) -> WorkDescription:
        """
        What is written about the item.
        """
        title = self.item.content[ManifestKey.TITLE.key]
        return WorkDescription(
            label=self.label,
            plan_identifier=self.manifest.identifier,
            text=f"{title}\n{self.item.notes}",
        )

    @property
    def is_untouched(self) -> bool:
        """
        Whether nobody works on the item yet.
        """
        return (
            self.item.status is ItemStatus.NOT_STARTED
            and self.item.branch is None
            and self.item.pull_request_number is None
        )


# %% every plan


@dataclass(frozen=True, kw_only=True)
class PlannedItems:
    """
    The items one repository's plans hold.
    """

    manifests: tuple[PlanManifest, ...]
    """
    The plans.
    """

    repository: Repository
    """
    The repository whose items are asked for; a plan may hold items of others.
    """

    @classmethod
    def at(
        cls, *, notes_commit: str, repository: Repository, git: GitCommandRunner
    ) -> PlannedItems:
        """
        :param notes_commit: A commit of the personal-notes branch.
        :param repository: The repository whose items are asked for.
        :param git: The clone holding the commit.
        :return: The items as that commit describes them.
        """
        return cls(
            manifests=tuple(
                PlanManifest.from_yaml(
                    text=git.run("show", f"{notes_commit}:{path}"), path=path
                )
                for path in git.paths_at(ProjectLocation.PLANS, commit=notes_commit)
                if path.name == PlanDocument.MANIFEST
            ),
            repository=repository,
        )

    @cached_property
    def items(self) -> tuple[PlannedItem, ...]:
        """
        The repository's items, plan by plan.
        """
        return tuple(
            PlannedItem(manifest=manifest, item=item)
            for manifest in self.manifests
            for item in manifest.items
            if manifest.repository_of(item=item) == self.repository
        )

    @cached_property
    def statuses(self) -> dict[str, ItemStatus]:
        """
        The status of every item of every plan, by its label.
        """
        return {
            PlannedItem(manifest=manifest, item=item).label: item.status
            for manifest in self.manifests
            for item in manifest.items
        }

    def startable(self) -> Iterator[PlannedItem]:
        """
        :return: The items nobody works on whose dependencies are all done.
        """
        return (
            planned
            for planned in self.items
            if planned.is_untouched and self.has_landed_dependencies(planned=planned)
        )

    def has_landed_dependencies(self, *, planned: PlannedItem) -> bool:
        """
        :param planned: An item.
        :return: Whether every item it depends on is done; an entry naming a whole plan
            or another repository counts as not done.
        """
        return all(
            self.statuses.get(
                DependencyReference.from_text(text=entry)
                .qualified_in(plan_id=planned.manifest.identifier)
                .text
            )
            is ItemStatus.DONE
            for entry in planned.item.dependencies
        )

    def named(self, *, text: str) -> PlannedItem:
        """
        :param text: ``<plan-id>/<item-id>``, or a pull request's number.
        :return: The item it names.
        :raises UnknownWorkError: If no plan holds such an item.
        """
        number = text.removeprefix("#")
        for planned in self.items:
            if text == planned.label or number == str(planned.item.pull_request_number):
                return planned
        raise UnknownWorkError(named=text)
