"""
What a notes branch's plans held on past days.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from functools import cached_property
from pathlib import Path

import yaml

from basstler.git.command_options import GitOption
from basstler.git.commands import HasGitCommandRunner
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.plan.dependencies import (
    DependencyResolver,
    ItemReference,
    PlanDirectory,
)
from basstler.plan.model import PlanDocument
from basstler.plan.structure import Plan

# %% the plans of one day


@dataclass(frozen=True, kw_only=True)
class PlansOfTheDay:
    """
    Every plan as it stood at the first moment of a day, in UTC.
    """

    day: date
    """
    The day.
    """

    plans: tuple[Plan, ...]
    """
    The plans the notes branch held.
    """

    @cached_property
    def resolvers(self) -> tuple[DependencyResolver, ...]:
        """
        Each plan with its dependencies resolved among the day's plans.
        """
        directory = PlanDirectory(
            directory=Path(ProjectLocation.PLANS),
            plans_by_id={plan.id: plan for plan in self.plans},
        )
        return tuple(
            DependencyResolver(plan=plan, plan_directory=directory)
            for plan in self.plans
        )


# %% every version


@dataclass(frozen=True, kw_only=True)
class ItemPullRequestLink:
    """
    A plan item naming its pull request.
    """

    item: ItemReference
    """
    The item.
    """

    pull_request_number: int
    """
    The number of the pull request it names.
    """

    saved_on: date
    """
    The day a plan with the link was saved, in UTC.
    """


@dataclass(frozen=True, kw_only=True)
class SavedManifest:
    """
    One version of a plan's manifest on the notes branch.
    """

    saved_at: datetime
    """
    When it was committed.
    """

    path: str
    """
    Its path on the branch.
    """

    plan: Plan | None
    """
    The plan it holds, ``None`` when the commit deleted it.
    """

    @property
    def items(self) -> tuple[ItemReference, ...]:
        """
        The items the plan holds.
        """
        if self.plan is None:
            return ()
        return tuple(
            ItemReference(item_identifier=item.identifier, plan_id=self.plan.id)
            for item in self.plan.items
        )

    @property
    def links(self) -> tuple[ItemPullRequestLink, ...]:
        """
        The pull request of each item that names one.
        """
        if self.plan is None:
            return ()
        return tuple(
            ItemPullRequestLink(
                item=ItemReference(
                    item_identifier=item.identifier, plan_id=self.plan.id
                ),
                pull_request_number=item.pull_request_number,
                saved_on=self.saved_at.astimezone(UTC).date(),
            )
            for item in self.plan.items
            if item.pull_request_number is not None
        )


@dataclass(frozen=True, kw_only=True)
class SavedManifestReader(HasGitCommandRunner):
    """
    Reads every version of every plan's manifest a notes branch ever held.
    """

    notes_reference: str
    """
    The fetched notes branch, or a commit of it.
    """

    def read(self) -> tuple[SavedManifest, ...]:
        """
        :return: The versions, oldest first.
        """
        log = self.git.run(
            "log",
            GitOption.REVERSE,
            GitOption.FIRST_PARENT,
            GitOption.NO_RENAMES,
            GitOption.RAW_CHANGES,
            GitOption.FULL_OBJECT_NAMES,
            GitOption.COMMITTER_DATE_FORMAT,
            self.notes_reference,
            GitOption.END_OF_OPTIONS,
            f":(glob){ProjectLocation.PLANS.as_posix()}/*/{PlanDocument.MANIFEST}",
        )
        versions = []
        plans_by_blob: dict[str, Plan] = {}
        for line in filter(None, log.splitlines()):
            if not line.startswith(":"):
                saved_at = datetime.fromisoformat(line)
                continue
            change, path = line.split("\t")
            blob = change.split()[3]
            is_deleted = not blob.strip("0")
            if not is_deleted and blob not in plans_by_blob:
                plans_by_blob[blob] = self._plan_in(blob=blob)
            versions.append(
                SavedManifest(
                    saved_at=saved_at,
                    path=path,
                    plan=None if is_deleted else plans_by_blob[blob],
                )
            )
        return tuple(versions)

    def _plan_in(self, *, blob: str) -> Plan:
        """
        :param blob: The git object holding a manifest.
        :return: The plan it holds.
        """
        return Plan.from_mapping(
            data=yaml.load(
                self.git.run("cat-file", "blob", blob), Loader=yaml.CSafeLoader
            )
        )


# %% every past day


@dataclass(frozen=True, kw_only=True)
class PlanHistory:
    """
    The plans of one repository on each past day.
    """

    repository: Repository
    """
    The repository whose work is forecast; an item of another one is left out.
    """

    manifests: tuple[SavedManifest, ...]
    """
    Every version of every manifest, oldest first.
    """

    last_day: date
    """
    The latest day whose first moment is known.
    """

    @cached_property
    def days(self) -> dict[date, PlansOfTheDay]:
        """
        The plans at the first moment of each day since the first one was saved.
        """
        days: dict[date, PlansOfTheDay] = {}
        plans_by_path: dict[str, Plan] = {}
        day = self.manifests[0].saved_at.astimezone(UTC).date() + timedelta(days=1)
        saved = iter([*self.manifests, None])
        manifest = next(saved)
        while day <= self.last_day:
            midnight = datetime.combine(day, time(), tzinfo=UTC)
            while manifest is not None and manifest.saved_at < midnight:
                plans_by_path.pop(manifest.path, None)
                if manifest.plan is not None:
                    plans_by_path[manifest.path] = manifest.plan
                manifest = next(saved)
            days[day] = PlansOfTheDay(day=day, plans=tuple(plans_by_path.values()))
            day += timedelta(days=1)
        return days

    @cached_property
    def repository_names(self) -> frozenset[str]:
        """
        Every name :attr:`repository` had: each default repository a plan of its had on
        an earlier day.
        """
        plans = [
            manifest.plan for manifest in self.manifests if manifest.plan is not None
        ]
        plan_ids = {
            plan.id
            for plan in plans
            if plan.default_repository == self.repository.full_name
        }
        return frozenset(
            plan.default_repository for plan in plans if plan.id in plan_ids
        )

    @cached_property
    def links(self) -> tuple[ItemPullRequestLink, ...]:
        """
        Every link ever saved, oldest first.
        """
        return tuple(link for manifest in self.manifests for link in manifest.links)

    @cached_property
    def first_saved_on(self) -> dict[ItemReference, date]:
        """
        The day each item was first saved in its plan, in UTC.
        """
        first: dict[ItemReference, date] = {}
        for manifest in self.manifests:
            for item in manifest.items:
                first.setdefault(item, manifest.saved_at.astimezone(UTC).date())
        return first

    def pull_request_numbers_by_item(self, *, before: date) -> dict[ItemReference, int]:
        """
        :param before: The day before which a link was saved.
        :return: The pull request each item named last, items since dropped from their
            plan included.
        """
        return {
            link.item: link.pull_request_number
            for link in self.links
            if link.saved_on < before
        }
