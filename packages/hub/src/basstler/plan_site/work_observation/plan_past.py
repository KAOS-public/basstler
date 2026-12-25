"""
What the history of the plans says about each item: when it was written, begun and last
changed, whether it was finished, and which names it had before.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import cached_property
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
from basstler.text_file import NamedTextStream

# %% one version of a plan


@dataclass(frozen=True, kw_only=True)
class PlanVersion:
    """
    One plan as one commit left it.
    """

    manifest: dict[str, Any]
    """
    The parsed ``plan.yaml``, empty where there is no plan.
    """

    @property
    def landed_item_count(self) -> int:
        """
        How many items the plan says landed and were dropped.
        """
        count = self.manifest.get(ManifestKey.LANDED_ITEM_COUNT.key)
        return count if isinstance(count, int) else 0

    @cached_property
    def item_by_identifier(self) -> dict[str, dict[str, Any]]:
        """
        Each item as the file holds it, by its id or else its branch.
        """
        return {
            identifier: item
            for item in self.manifest.get(ManifestKey.ITEMS.key) or ()
            if isinstance(item, dict)
            and (
                identifier := self.text_of(entry=item, key=ManifestKey.IDENTIFIER)
                or self.text_of(entry=item, key=ManifestKey.BRANCH)
            )
        }

    @property
    def is_plan(self) -> bool:
        """
        Whether it holds a list of items, as every plan does.
        """
        return isinstance(self.manifest.get(ManifestKey.ITEMS.key), list)

    @staticmethod
    def text_of(*, entry: dict[str, Any], key: ManifestKey) -> str | None:
        """
        :param entry: A plan or an item as the file holds it.
        :param key: One of its keys.
        :return: The text under the key, the first of several, ``None`` for anything else.
        """
        value = entry.get(key.key)
        if isinstance(value, list) and value:
            value = value[0]
        return value if isinstance(value, str) else None

    @property
    def area_name(self) -> str | None:
        """
        The area its items serve that name none, the first of several.
        """
        return self.text_of(entry=self.manifest, key=ManifestKey.FOCUS)

    @property
    def default_repository(self) -> Repository | None:
        """
        The repository its items' pull requests are in, ``None`` when it names none.
        """
        return self.repository_under(
            entry=self.manifest, key=ManifestKey.DEFAULT_REPOSITORY
        )

    @classmethod
    def repository_under(
        cls, *, entry: dict[str, Any], key: ManifestKey
    ) -> Repository | None:
        """
        :param entry: A plan or an item as the file holds it.
        :param key: The key naming a repository.
        :return: The repository, ``None`` when nothing or no repository is named.
        """
        text = cls.text_of(entry=entry, key=key)
        if text is None or not Repository.is_full_name(text=text):
            return None
        return Repository.parse(text=text)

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
    def added_identifiers(self) -> frozenset[str]:
        """
        The items it brought into the plan.
        """
        return frozenset(self.after.item_by_identifier) - frozenset(
            self.before.item_by_identifier
        )

    def counts_as_landed(self, *, item_count: int) -> bool:
        """
        :param item_count: How many items it took out for good.
        :return: Whether it counts every one of them as landed.
        """
        newly_landed = self.after.landed_item_count - self.before.landed_item_count
        return 0 < item_count <= newly_landed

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
class SkippedVersion:
    """
    A version of a plan that is not read.
    """

    plan: PlanReference
    """
    The plan.
    """

    commit: GitCommit
    """
    The commit that saved it.
    """

    reason: str
    """
    Why it is not read.
    """

    @property
    def name(self) -> str:
        """
        The version as the sources name it.
        """
        return f"{self.plan.text} at {self.commit.object_hash}"


@dataclass(frozen=True, kw_only=True)
class SavedManifest:
    """
    One plan's file as one commit saved it, not read yet.
    """

    plan: PlanReference
    """
    The plan.
    """

    commit: GitCommit
    """
    The commit.
    """

    committed_at: datetime
    """
    When it was saved.
    """

    object_name: str
    """
    The git object holding the file, all zeros when the commit removed it.
    """

    @property
    def is_removed(self) -> bool:
        """
        Whether the commit removed the plan.
        """
        return not self.object_name.strip("0")

    @property
    def path_in_error(self) -> PurePosixPath:
        """
        The file as an error about it names it, with the way out.
        """
        path = ProjectLocation.PLANS / self.plan.plan_id / PlanDocument.MANIFEST
        commit = self.commit.object_hash
        return PurePosixPath(
            f"{commit}:{path.as_posix()} (to leave this version out: "
            f"--skipped-plan-version {commit})"
        )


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

    skipped_commits: frozenset[GitCommit] = frozenset()
    """
    The commits whose plans are not read, such as one that saved a broken file.
    """

    @cached_property
    def saved_manifests(self) -> tuple[SavedManifest, ...]:
        """
        Every plan file any commit saved or removed, the earliest first.

        :raises GitCommandFailed: If the branch cannot be read.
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
        return tuple(
            SavedManifest(
                plan=PlanReference(plan_id=plan_id, notes_repository=self.repository),
                commit=GitCommit(object_hash=commit),
                committed_at=datetime.fromisoformat(committed_at),
                object_name=object_name,
            )
            for commit, committed_at, changes in CommitField.split_listing(
                listing=listing
            )
            for plan_id, object_name in self._manifests_saved_in(listing=changes)
        )

    @cached_property
    def skipped_versions(self) -> tuple[SkippedVersion, ...]:
        """
        The versions that are not read: those of :attr:`skipped_commits`, and those that
        hold no plan.
        """
        return tuple(
            SkippedVersion(
                plan=saved.plan,
                commit=saved.commit,
                reason=(
                    "it was asked to be left out"
                    if saved.commit in self.skipped_commits
                    else "it holds no list of items"
                ),
            )
            for saved in self.saved_manifests
            if not self._is_readable(saved=saved)
        )

    def plan_changes(self) -> Iterator[PlanChange]:
        """
        :raises GitCommandFailed: If the branch cannot be read.
        :raises yaml.YAMLError: If a version that is not skipped is no YAML.
        :return: Every change to a plan, the earliest first, each from the last version
            that was read.
        """
        nothing = PlanVersion(manifest={})
        latest: dict[PlanReference, PlanVersion] = {}
        for saved in self.saved_manifests:
            if not self._is_readable(saved=saved):
                continue
            before = latest.get(saved.plan, nothing)
            latest[saved.plan] = self._version_by_object_name.get(
                saved.object_name, nothing
            )
            yield PlanChange(
                plan=saved.plan,
                commit=saved.commit,
                committed_at=saved.committed_at,
                before=before,
                after=latest[saved.plan],
            )

    def _is_readable(self, *, saved: SavedManifest) -> bool:
        """
        :param saved: A saved plan file.
        :return: Whether its commit is read and it holds a plan or was removed.
        """
        if saved.commit in self.skipped_commits:
            return False
        return (
            saved.is_removed or self._version_by_object_name[saved.object_name].is_plan
        )

    @staticmethod
    def _manifests_saved_in(*, listing: str) -> Iterator[tuple[str, str]]:
        """
        :param listing: What git lists of one commit under :attr:`GitOption.RAW_CHANGES`.
        :return: Each plan it changed, with the object of its manifest since.
        """
        for line in listing.split("\n"):
            change, _, path_text = line.partition("\t")
            path = PurePosixPath(path_text)
            if path.name == PlanDocument.MANIFEST:
                _, _, _, object_name, _ = change.split()
                yield path.parent.name, object_name

    @cached_property
    def _version_by_object_name(self) -> dict[str, PlanVersion]:
        """
        The version each saved object holds, but for those only skipped commits saved.
        """
        saved_by_object_name = {
            saved.object_name: saved
            for saved in self.saved_manifests
            if not saved.is_removed and saved.commit not in self.skipped_commits
        }
        # The parser written in C reads years of versions in seconds, not minutes.
        loader = yaml.CSafeLoader if yaml.__with_libyaml__ else yaml.SafeLoader
        texts = self.git.texts_of(object_names=sorted(saved_by_object_name))
        versions = {}
        for name, text in texts.items():
            path = saved_by_object_name[name].path_in_error
            content = yaml.load(NamedTextStream(text=text, path=path), Loader=loader)
            versions[name] = PlanVersion(
                manifest=content if isinstance(content, dict) else {}
            )
        return versions


# %% each item

BEGUN_STATUSES = (ItemStatus.IN_PROGRESS, ItemStatus.DONE)
"""
The statuses that say work on an item began; a blocked one may never have.
"""


@dataclass(frozen=True, kw_only=True)
class RecordedItem:
    """
    An item as a version of its plan holds it.
    """

    reference: ItemReference
    """
    The item, by its id or else its branch.
    """

    version: PlanVersion
    """
    The version.
    """

    @property
    def plan(self) -> PlanReference:
        """
        Its plan, by the repository whose notes hold it.
        """
        return PlanReference(
            plan_id=self.reference.plan_id,
            notes_repository=self.reference.notes_repository,
        )

    @property
    def _text(self) -> dict[str, Any]:
        """
        The item as the plan's file holds it.
        """
        return self.version.item_by_identifier[self.reference.item_identifier]

    @property
    def sentences(self) -> tuple[str, ...]:
        """
        What a person writes about it, sentence by sentence.
        """
        return PlanVersion.sentences_of(item=self._text)

    @property
    def size(self) -> str | None:
        """
        The size the plan estimated, ``None`` without an estimate.
        """
        return PlanVersion.text_of(entry=self._text, key=ManifestKey.SIZE)

    @property
    def pull_request_number(self) -> int | None:
        """
        The number of its pull request, ``None`` before it has one.
        """
        number = self._text.get(ManifestKey.PULL_REQUEST_NUMBER.key)
        return number if isinstance(number, int) else None

    @property
    def is_done(self) -> bool:
        """
        Whether the plan records it done.
        """
        return self._text.get(ManifestKey.STATUS.key) == ItemStatus.DONE

    @property
    def is_recorded_begun(self) -> bool:
        """
        Whether the plan records that work on it began.
        """
        return (
            self.pull_request_number is not None
            or self._text.get(ManifestKey.STATUS.key) in BEGUN_STATUSES
        )

    @cached_property
    def _title(self) -> str | None:
        """
        Its title in lower case, ``None`` without one.
        """
        title = PlanVersion.text_of(entry=self._text, key=ManifestKey.TITLE)
        return None if title is None else title.casefold()

    @cached_property
    def _branch(self) -> tuple[Repository | None, str] | None:
        """
        Its branch with the repository that has it, ``None`` without one.
        """
        name = PlanVersion.text_of(entry=self._text, key=ManifestKey.BRANCH)
        return None if name is None else (self._repository, name)

    @cached_property
    def _repository(self) -> Repository | None:
        """
        The repository its work is in, ``None`` when nothing says.
        """
        own = PlanVersion.repository_under(entry=self._text, key=ManifestKey.REPOSITORY)
        return own or self.version.default_repository

    def is_recognisably(self, *, other: RecordedItem) -> bool:
        """
        :param other: An item under another name.
        :return: Whether both are one piece of work: they share the pull request, or
            without two different ones the branch, or the title and either the plan or
            the id.
        """
        numbers = {self.pull_request_number, other.pull_request_number}
        if None not in numbers:
            return len(numbers) == 1 and self._repository == other._repository
        if self._branch is not None and self._branch == other._branch:
            return True
        return (
            self._title is not None
            and self._title == other._title
            and (
                self.plan == other.plan
                or self.reference.item_identifier == other.reference.item_identifier
            )
        )

    def area_name_in(self, *, plan_today: PlanVersion) -> str | None:
        """
        :param plan_today: The plan as it is now.
        :return: The area it served, the one the plan names today when it was dropped
            before the plan named any.
        """
        return (
            PlanVersion.text_of(entry=self._text, key=ManifestKey.FOCUS)
            or self.version.area_name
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
        own = PlanVersion.repository_under(entry=self._text, key=ManifestKey.REPOSITORY)
        repository = own or plan_today.default_repository or self._repository
        number = self.pull_request_number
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

    last_record: RecordedItem
    """
    The item as its plan last held it.
    """

    is_in_plan: bool = True
    """
    Whether its plan still holds it.
    """

    started_on: date | None = None
    """
    The first day its plan recorded it begun, ``None`` while it never did.
    """

    finished_on: date | None = None
    """
    The day its plan recorded it finished, ``None`` while it does not.
    """

    earlier_names: tuple[ItemReference, ...] = ()
    """
    What it was called before, the latest last.
    """

    def take_over(self, *, earlier: ItemPast) -> None:
        """
        :param earlier: The past of the same work under another name.
        """
        self.first_written = min(self.first_written, earlier.first_written)
        self.last_content_change = max(
            self.last_content_change, earlier.last_content_change
        )
        self.started_on = min(
            filter(None, (self.started_on, earlier.started_on)), default=None
        )
        if self.finished_on is not None and earlier.finished_on is not None:
            self.finished_on = min(self.finished_on, earlier.finished_on)
        if earlier.last_record.reference != self.last_record.reference:
            self.earlier_names = (
                *earlier.earlier_names,
                earlier.last_record.reference,
                *self.earlier_names,
            )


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
    Each plan as it is now, empty for one that is gone.
    """

    past_by_item: dict[ItemReference, ItemPast] = field(default_factory=dict)
    """
    What is known of each item any plan ever held, by its last name.
    """

    @classmethod
    def from_histories(cls, *, histories: Iterable[NotesHistory]) -> PlansPast:
        """
        :param histories: The notes branches, all of them, since work moves between
            them.
        :raises GitCommandFailed: If one cannot be read.
        :raises yaml.YAMLError: If a version of a plan is no YAML.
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
        for change in changes:
            self.manifest_by_plan[change.plan] = change.after.manifest
            for identifier in change.dropped_identifiers:
                reference = change.reference_of(identifier=identifier)
                self.past_by_item[reference].is_in_plan = False
        for change in changes:
            for identifier in sorted(change.added_identifiers):
                self._add_item(
                    reference=change.reference_of(identifier=identifier),
                    change=change,
                )
        rewritten = [
            past for change in changes for past in self._update_items(change=change)
        ]
        if len(rewritten) <= self.most_items_changed_by_hand:
            for past in rewritten:
                past.last_content_change = day
        for change in changes:
            self._drop_items(change=change)

    def _add_item(self, *, reference: ItemReference, change: PlanChange) -> None:
        """
        :param reference: An item a commit brought into its plan.
        :param change: What the commit did to the plan.
        """
        day = change.committed_at.date()
        record = RecordedItem(reference=reference, version=change.after)
        sentences = self._date_sentences(record=record, day=day)
        past = ItemPast(
            first_written=day,
            last_content_change=max(
                (self.day_by_sentence[sentence] for sentence in sentences), default=day
            ),
            last_record=record,
            finished_on=day if record.is_done else None,
        )
        earlier = self.past_by_item.get(reference) or next(
            (
                other
                for other in self.past_by_item.values()
                if not other.is_in_plan
                and (other.finished_on is None or record.is_done)
                and other.last_record.is_recognisably(other=record)
            ),
            None,
        )
        if earlier is not None:
            del self.past_by_item[earlier.last_record.reference]
            past.take_over(earlier=earlier)
        self.past_by_item[reference] = past

    def _update_items(self, *, change: PlanChange) -> Iterator[ItemPast]:
        """
        :param change: What a commit did to one plan.
        :return: Each item the plan already held that it says something new about.
        """
        day = change.committed_at.date()
        items_before = change.before.item_by_identifier
        for identifier, item in change.after.item_by_identifier.items():
            reference = change.reference_of(identifier=identifier)
            past = self.past_by_item[reference]
            past.last_record = RecordedItem(reference=reference, version=change.after)
            past.finished_on = (
                (past.finished_on or day) if past.last_record.is_done else None
            )
            if past.started_on is None and past.last_record.is_recorded_begun:
                past.started_on = day
            if item == items_before.get(identifier):
                continue
            says_something_new = any(
                sentence not in self.day_by_sentence
                for sentence in past.last_record.sentences
            )
            self._date_sentences(record=past.last_record, day=day)
            if identifier in items_before and says_something_new:
                yield past

    def _date_sentences(self, *, record: RecordedItem, day: date) -> tuple[str, ...]:
        """
        Note the day of each sentence about an item that was in no plan before.

        :param record: The item.
        :param day: The day it was saved.
        :return: The sentences.
        """
        sentences = record.sentences
        for sentence in sentences:
            self.day_by_sentence.setdefault(sentence, day)
        return sentences

    def _drop_items(self, *, change: PlanChange) -> None:
        """
        :param change: What a commit did to one plan, every item it brought anywhere
            known already.
        """
        left = [
            past
            for identifier in sorted(change.dropped_identifiers)
            if (
                past := self.past_by_item.get(
                    change.reference_of(identifier=identifier)
                )
            )
            is not None
            and not self._continues_in_another_plan(past=past)
        ]
        if change.counts_as_landed(item_count=len(left)):
            for past in left:
                past.finished_on = change.committed_at.date()

    def _continues_in_another_plan(self, *, past: ItemPast) -> bool:
        """
        Give the past of an item to the same work in another plan.

        :param past: The past of an item its plan dropped.
        :return: Whether another plan holds the work.
        """
        reference = past.last_record.reference
        other = next(
            (
                other
                for other in self.past_by_item.values()
                if other.is_in_plan
                and other.last_record.plan != past.last_record.plan
                and (past.finished_on is None or other.finished_on is not None)
                and other.last_record.is_recognisably(other=past.last_record)
            ),
            None,
        )
        if other is None:
            return False
        del self.past_by_item[reference]
        other.take_over(earlier=past)
        return True
