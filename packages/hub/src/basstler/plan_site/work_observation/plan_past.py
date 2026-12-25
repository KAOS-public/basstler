"""
What the history of the plans says about each item: when a person last changed what it
is, and whether it was finished before it left its plan.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from itertools import groupby
from pathlib import PurePosixPath
from typing import Any

import yaml

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.github.repository import (
    HasRepository,
    PullRequestReference,
    Repository,
)
from basstler.locations import ProjectLocation
from basstler.plan.dependencies import ItemReference, PlanReference
from basstler.plan.model import ItemStatus, ManifestKey, PlanDocument
from basstler.plan_site.work_observation.commit_history import CommitField
from basstler.plan_site.work_observation.work_sentences import WorkSentence

# %% one version of a plan


@dataclass(frozen=True, kw_only=True)
class PlanVersion:
    """
    One plan as one commit left it.
    """

    manifest: dict[str, Any]
    """
    The parsed ``plan.yaml``, empty where the plan is missing or does not read.
    """

    @property
    def landed_item_count(self) -> int:
        """
        How many items the plan says landed and were dropped.
        """
        return self.manifest.get(ManifestKey.LANDED_ITEM_COUNT.key) or 0

    @property
    def item_by_identifier(self) -> dict[str, dict[str, Any]]:
        """
        Each item as the file holds it, by its id or else its branch.
        """
        return {
            identifier: item
            for item in self.manifest.get(ManifestKey.ITEMS.key) or ()
            if (
                identifier := item.get(ManifestKey.IDENTIFIER.key)
                or item.get(ManifestKey.BRANCH.key)
            )
        }

    @property
    def area_name(self) -> str | None:
        """
        The area its items serve that name none, the first of several.
        """
        return next(iter(self.manifest.get(ManifestKey.FOCUS.key) or ()), None)

    @property
    def default_repository(self) -> Repository | None:
        """
        The repository its items' pull requests are in, ``None`` when it names none.
        """
        text = self.manifest.get(ManifestKey.DEFAULT_REPOSITORY.key)
        return None if text is None else Repository.parse(text=text)

    @staticmethod
    def sentences_of(*, item: dict[str, Any]) -> tuple[str, ...]:
        """
        :param item: An item as the file holds it.
        :return: What a person writes about it, sentence by sentence; what tools keep,
            such as its status and its branch, is left out.
        """
        written = (
            ManifestKey.TITLE,
            ManifestKey.NOTES,
            ManifestKey.EXPERIMENT,
            ManifestKey.SOURCES,
        )
        return tuple(
            sentence
            for key in written
            if (text := item.get(key.key))
            for sentence in WorkSentence.split(
                text=text if isinstance(text, str) else yaml.safe_dump(text)
            )
        )


@dataclass(frozen=True, kw_only=True)
class PlanChange:
    """
    What one commit did to one plan.
    """

    plan: PlanReference
    """
    The plan, named by its directory and the repository whose notes hold it.
    """

    commit: GitCommit
    """
    The commit.
    """

    committed_at: datetime
    """
    When it was saved.
    """

    before: PlanVersion
    """
    The plan before it.
    """

    after: PlanVersion
    """
    The plan after it.
    """

    @property
    def dropped_identifiers(self) -> tuple[str, ...]:
        """
        The items it took out of the plan, in the order the plan held them.
        """
        return tuple(
            identifier
            for identifier in self.before.item_by_identifier
            if identifier not in self.after.item_by_identifier
        )

    @property
    def records_landing(self) -> bool:
        """
        Whether it counts every item it took out as landed.
        """
        newly_landed = self.after.landed_item_count - self.before.landed_item_count
        return 0 < len(self.dropped_identifiers) <= newly_landed

    def reference_of(self, *, identifier: str) -> ItemReference:
        """
        :param identifier: An item of the plan.
        :return: The item by the repository whose notes hold it.
        """
        return ItemReference(
            notes_repository=self.plan.notes_repository,
            plan_id=self.plan.plan_id,
            item_identifier=identifier,
        )


# %% every version of every plan


@dataclass(frozen=True, kw_only=True)
class NotesHistory(HasRepository):
    """
    The history of the plans on one repository's notes branch.
    """

    git: GitCommandRunner
    """
    The repository.
    """

    branch_name: str
    """
    The notes branch.
    """

    def plan_changes(self) -> Iterator[PlanChange]:
        """
        :raises GitCommandFailed: If the branch cannot be read.
        :return: Every change to a plan, the earliest first.
        """
        listing = self.git.run(
            "log",
            GitOption.REVERSE,
            GitOption.FIRST_PARENT,
            GitOption.DIFF_WITH_FIRST_PARENT,
            GitOption.NO_SHOW_SIGNATURE,
            GitOption.RAW_CHANGES,
            GitOption.NO_ABBREVIATION,
            GitOption.NO_RENAMES,
            CommitField.format_option(
                CommitField.OBJECT_HASH, CommitField.COMMITTER_DATE
            ),
            self.branch_name,
            GitOption.END_OF_OPTIONS,
            ProjectLocation.PLANS.as_posix(),
        )
        file_changes = [
            (commit, datetime.fromisoformat(committed_at), plan_id, before, after)
            for commit, committed_at, changes in CommitField.split_listing(
                listing=listing
            )
            for plan_id, before, after in self._manifest_changes_in(listing=changes)
        ]
        versions = self._read_versions(
            object_names={
                name for *_, before, after in file_changes for name in (before, after)
            }
        )
        for commit, committed_at, plan_id, before, after in file_changes:
            yield PlanChange(
                plan=PlanReference(plan_id=plan_id, notes_repository=self.repository),
                commit=GitCommit(object_hash=commit),
                committed_at=committed_at,
                before=versions[before],
                after=versions[after],
            )

    @staticmethod
    def _manifest_changes_in(*, listing: str) -> Iterator[tuple[str, str, str]]:
        """
        :param listing: What git lists of one commit under :attr:`GitOption.RAW_CHANGES`.
        :return: Each plan it changed, with the object of its manifest before and after.
        """
        for line in listing.split("\n"):
            change, _, path_text = line.partition("\t")
            path = PurePosixPath(path_text)
            if path.name == PlanDocument.MANIFEST:
                _, _, before, after, _ = change.split()
                yield path.parent.name, before, after

    def _read_versions(self, *, object_names: set[str]) -> dict[str, PlanVersion]:
        """
        :param object_names: The objects of manifests, all zeros for a missing one.
        :return: The version each holds.
        """
        existing = sorted(name for name in object_names if name.strip("0"))
        # The parser written in C reads years of versions in seconds, not minutes.
        loader = yaml.CSafeLoader if yaml.__with_libyaml__ else yaml.SafeLoader
        texts = self.git.texts_of(object_names=existing)
        versions = dict.fromkeys(object_names, PlanVersion(manifest={}))
        for name, text in texts.items():
            content = yaml.load(text, Loader=loader)
            if isinstance(content, dict):
                versions[name] = PlanVersion(manifest=content)
        return versions


# %% each item


@dataclass(frozen=True, kw_only=True)
class DroppedItem:
    """
    An item its plan no longer holds.
    """

    last_version: PlanVersion
    """
    The last version of the plan holding it.
    """

    identifier: str
    """
    Its id, or else its branch.
    """

    @property
    def _last_text(self) -> dict[str, Any]:
        """
        The item as the plan's file last held it.
        """
        return self.last_version.item_by_identifier[self.identifier]

    @property
    def size(self) -> str | None:
        """
        The size the plan estimated, ``None`` without an estimate.
        """
        return self._last_text.get(ManifestKey.SIZE.key)

    def area_name_in(self, *, plan_today: PlanVersion) -> str | None:
        """
        :param plan_today: The plan as it is now.
        :return: The area it served, the one the plan names today when it was dropped
            before the plan named any.
        """
        return (
            self._last_text.get(ManifestKey.FOCUS.key)
            or self.last_version.area_name
            or plan_today.area_name
        )

    def pull_request_in(
        self, *, plan_today: PlanVersion
    ) -> PullRequestReference | None:
        """
        :param plan_today: The plan as it is now, which knows a repository renamed since
            by its new name.
        :return: Its pull request, ``None`` when it had none or nothing says where.
        """
        number = self._last_text.get(ManifestKey.PULL_REQUEST_NUMBER.key)
        own_repository_text = self._last_text.get(ManifestKey.REPOSITORY.key)
        repository = (
            Repository.parse(text=own_repository_text)
            if own_repository_text
            else plan_today.default_repository or self.last_version.default_repository
        )
        if number is None or repository is None:
            return None
        return PullRequestReference(repository=repository, number=number)


@dataclass(kw_only=True)
class ItemPast:
    """
    What the history says about one item, while it is read.
    """

    first_written: date
    """
    The day it came into its plan.
    """

    last_content_change: date
    """
    The last day a person wrote something new about it, in whichever plan held it then.
    """

    finished_on: date | None = None
    """
    The day its plan recorded it finished, ``None`` while it does not.
    """

    dropped: DroppedItem | None = None
    """
    What it was when its plan dropped it, ``None`` while the plan holds it.
    """


@dataclass(kw_only=True)
class PlansPast:
    """
    What the history of every plan says about each item, collected save by save in the
    order they were made.
    """

    most_items_changed_by_hand: int = 5
    """
    The most items a person rewrites in one save; more is a bulk edit, which is no real
    change of any of them.
    """

    day_by_sentence: dict[str, date] = field(default_factory=dict)
    """
    The day each sentence was first in any plan.
    """

    manifest_by_plan: dict[PlanReference, dict[str, Any]] = field(default_factory=dict)
    """
    Each plan as it is now, empty for one that is gone or does not read.
    """

    past_by_item: dict[ItemReference, ItemPast] = field(default_factory=dict)
    """
    What is known of each item any plan ever held.
    """

    @classmethod
    def from_histories(cls, *, histories: Iterable[NotesHistory]) -> PlansPast:
        """
        :param histories: The notes branches, all of them, since work moves between
            them.
        :raises GitCommandFailed: If one cannot be read.
        :return: What they say together.
        """
        past = cls()
        saves = [
            tuple(changes)
            for history in histories
            for _, changes in groupby(
                history.plan_changes(), key=lambda change: change.commit
            )
        ]
        for changes in sorted(saves, key=lambda changes: changes[0].committed_at):
            past.add_save(changes=changes)
        return past

    def add_save(self, *, changes: tuple[PlanChange, ...]) -> None:
        """
        :param changes: What the next commit did to each plan.
        """
        day = changes[0].committed_at.date()
        rewritten = [
            past for change in changes for past in self._add_change(change=change)
        ]
        if len(rewritten) <= self.most_items_changed_by_hand:
            for past in rewritten:
                past.last_content_change = day

    def _add_change(self, *, change: PlanChange) -> Iterator[ItemPast]:
        """
        :param change: What a commit did to one plan.
        :return: Each item the plan already held that it says something new about.
        """
        self.manifest_by_plan[change.plan] = change.after.manifest
        day = change.committed_at.date()
        items_before = change.before.item_by_identifier
        for identifier, item in change.after.item_by_identifier.items():
            if item == items_before.get(identifier):
                continue
            sentences = PlanVersion.sentences_of(item=item)
            says_something_new = any(
                sentence not in self.day_by_sentence for sentence in sentences
            )
            for sentence in sentences:
                self.day_by_sentence.setdefault(sentence, day)
            reference = change.reference_of(identifier=identifier)
            if identifier not in items_before:
                self.past_by_item[reference] = ItemPast(
                    first_written=day,
                    last_content_change=max(
                        (self.day_by_sentence[sentence] for sentence in sentences),
                        default=day,
                    ),
                )
            past = self.past_by_item[reference]
            is_done = item.get(ManifestKey.STATUS.key) == ItemStatus.DONE
            past.finished_on = (past.finished_on or day) if is_done else None
            if identifier in items_before and says_something_new:
                yield past
        for identifier in change.dropped_identifiers:
            past = self.past_by_item[change.reference_of(identifier=identifier)]
            past.dropped = DroppedItem(
                last_version=change.before, identifier=identifier
            )
            if change.records_landing:
                past.finished_on = day
