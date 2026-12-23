"""
The plans of the notes branch as they stood over time, and what they said of each item.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.commands import GitCommandRunner
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.plan.dependencies import DependencyReference, ItemReference
from basstler.plan.model import PlanDocument, PlanItem, PlanManifest

# %% one version


@dataclass(frozen=True, kw_only=True)
class ItemVersion:
    """
    What a plan said of one item for a while.
    """

    item: PlanItem
    """
    The item as the manifest held it.
    """

    repository: Repository
    """
    The repository its pull request is on.
    """

    plan_id: str
    """
    The plan holding it.
    """

    written_at: datetime
    """
    When this version was saved.
    """

    replaced_at: datetime | None
    """
    When the next version of the plan was saved, ``None`` for the current one.
    """

    @property
    def key(self) -> str:
        """
        The item as ``<plan-id>/<item-id>``.
        """
        return ItemReference(
            plan_id=self.plan_id, item_identifier=self.item.identifier
        ).text

    @property
    def dependency_keys(self) -> list[str]:
        """
        Its dependencies, each as ``<plan-id>/<item-id>``.
        """
        return [
            DependencyReference.from_text(text=entry)
            .qualified_in(plan_id=self.plan_id)
            .text
            for entry in self.item.dependencies
        ]

    def was_in_force_after(self, *, moment: datetime) -> bool:
        """
        :param moment: A point in time.
        :return: Whether the version still stood at some time after it.
        """
        return self.replaced_at is None or self.replaced_at > moment


@dataclass(kw_only=True)
class ItemHistory:
    """
    Every version of one item, oldest first.
    """

    key: str
    """
    The item as ``<plan-id>/<item-id>``.
    """

    versions: list[ItemVersion] = field(default_factory=list)
    """
    What the plan said of it, a version for each save of the plan.
    """

    @property
    def latest(self) -> ItemVersion:
        """
        The last version.
        """
        return self.versions[-1]

    @cached_property
    def pull_request_number(self) -> int | None:
        """
        The last pull request the plan named for it.
        """
        numbers = [
            version.item.pull_request_number
            for version in self.versions
            if version.item.pull_request_number is not None
        ]
        return numbers[-1] if numbers else None

    @cached_property
    def pull_request_named_at(self) -> datetime | None:
        """
        When the plan first named a pull request for it.
        """
        return next(
            (
                version.written_at
                for version in self.versions
                if version.item.pull_request_number is not None
            ),
            None,
        )

    def versions_naming(self, *, dependency_key: str) -> list[ItemVersion]:
        """
        :param dependency_key: Something depended on, as ``<plan-id>/<item-id>``.
        :return: The versions that declare it.
        """
        return [
            version
            for version in self.versions
            if dependency_key in version.dependency_keys
        ]

    def before_pull_request(self, *, dependency_key: str) -> ItemVersion:
        """
        :param dependency_key: Something the item declared at some time.
        :return: The last version declaring it before the plan named a pull request, or
            the first declaring it when there was none.
        """
        declaring = self.versions_naming(dependency_key=dependency_key)
        early = [
            version for version in declaring if version.item.pull_request_number is None
        ]
        return early[-1] if early else declaring[0]


# %% the branch


@dataclass(frozen=True, kw_only=True)
class NotesHistory:
    """
    Every save of every plan on a notes branch.
    """

    git: GitCommandRunner
    """
    A clone holding the branch with its history.
    """

    reference: str
    """
    The branch's tip.
    """

    def manifest_paths(self) -> list[PurePosixPath]:
        """
        :return: Every plan manifest the branch ever held.
        """
        listed = self.git.run(
            "log",
            "--format=",
            "--name-only",
            self.reference,
            "--",
            f"{ProjectLocation.PLANS.as_posix()}/*/{PlanDocument.MANIFEST}",
        )
        return sorted({PurePosixPath(path) for path in listed.splitlines() if path})

    def item_versions(self, *, path: PurePosixPath) -> Iterator[ItemVersion]:
        """
        :param path: A plan's manifest.
        :return: What each save of it said of each item, oldest first.
        """
        saves = [
            line.split()
            for line in self.git.run(
                "log",
                "--reverse",
                "--format=%H %cI",
                self.reference,
                "--",
                path.as_posix(),
            ).splitlines()
        ]
        moments = [datetime.fromisoformat(moment) for _, moment in saves]
        for position, (commit, _) in enumerate(saves):
            text = self.git.file_at(commit=commit, path=path)
            if text is None:
                continue
            manifest = PlanManifest.from_yaml(text=text)
            for item in manifest.items:
                yield ItemVersion(
                    item=item,
                    repository=manifest.repository_of(item=item),
                    plan_id=path.parent.name,
                    written_at=moments[position],
                    replaced_at=(
                        moments[position + 1] if position + 1 < len(saves) else None
                    ),
                )

    @cached_property
    def items(self) -> dict[str, ItemHistory]:
        """
        The history of every item the branch ever held, by its key.
        """
        histories: dict[str, ItemHistory] = {}
        for path in self.manifest_paths():
            for version in self.item_versions(path=path):
                histories.setdefault(
                    version.key, ItemHistory(key=version.key)
                ).versions.append(version)
        return histories
