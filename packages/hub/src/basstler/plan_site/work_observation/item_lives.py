"""
Each item of the plans followed from the day it was written down to its end, through
every plan that held it.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from itertools import groupby
from typing import Any

from basstler.github.repository import Repository
from basstler.plan.dependencies import ItemReference
from basstler.plan.model import ItemStatus, ManifestKey
from basstler.plan_site.work_observation.plan_past import (
    NotesHistory,
    PlanChange,
    PlanVersion,
)
from basstler.recommender.work_past import WorkEnd

# %% one item


@dataclass(kw_only=True)
class ItemLife:
    """
    What the plans said about one item, while their history is read.
    """

    reference: ItemReference
    """
    The item, by the last plan that held it.
    """

    written_at: datetime
    """
    When it first came into a plan.
    """

    is_from_before_record: bool
    """
    Whether the first save of a notes branch already held it.
    """

    title: str = ""
    """
    Its title.
    """

    repository: Repository | None = None
    """
    Where its work is done, ``None`` when its plan does not say.
    """

    focus: tuple[str, ...] = ()
    """
    The areas its plan serves.
    """

    branch_names: set[str] = field(default_factory=set)
    """
    Every branch it was ever given.
    """

    size_before_start: str | None = None
    """
    The size its plan named before its work began, ``None`` when it named none.
    """

    latest_size: str | None = None
    """
    The size its plan named last, ``None`` when it names none.
    """

    is_waited_for: bool = False
    """
    Whether another item of its plan depended on it before its work began.
    """

    pull_request_number: int | None = None
    """
    The pull request its plan named last, ``None`` when it names none.
    """

    depends_on_another: bool = False
    """
    Whether its plan said last that another item comes before it.
    """

    started_at: datetime | None = None
    """
    When a plan first said that its work had begun, ``None`` while none does.
    """

    finished_at: datetime | None = None
    """
    When a plan recorded it finished, ``None`` while none does.
    """

    dropped_at: datetime | None = None
    """
    When it left its plan, ``None`` while a plan holds it.
    """

    change_days: set[date] = field(default_factory=set)
    """
    The days a person wrote something new about it.
    """

    @property
    def identifier(self) -> str:
        """
        Its id in its plan.
        """
        return self.reference.item_identifier

    @property
    def end(self) -> WorkEnd | None:
        """
        How it ended, ``None`` while it is not over.
        """
        if self.finished_at is not None:
            return WorkEnd.FINISHED
        return None if self.dropped_at is None else WorkEnd.LEFT

    @property
    def ended_at(self) -> datetime | None:
        """
        When it was over, ``None`` while it is not.
        """
        return self.finished_at or self.dropped_at

    def is_same_work_as(self, *, other: ItemLife) -> bool:
        """
        :param other: The item of another plan it may go on in.
        :return: Whether both have the same id or the same title, and the other one is
            not still to be done while this one is finished.
        """
        if self.finished_at is not None and other.finished_at is None:
            return False
        return self.identifier == other.identifier or (
            self.title.casefold() == other.title.casefold()
        )

    def namesake_or_first_of(self, *, lives: Iterable[ItemLife]) -> ItemLife | None:
        """
        :param lives: Items that are the same work as this one.
        :return: The first with the same id, else the first, ``None`` without any.
        """
        return min(
            lives,
            key=lambda other: other.identifier != self.identifier,
            default=None,
        )

    def read_version(self, *, item: dict[str, Any], change: PlanChange) -> None:
        """
        Take in what a plan says about it from now on.

        :param item: The item as the plan holds it.
        :param change: The change to its plan.
        """
        manifest = change.after.manifest
        status = ItemStatus(item.get(ManifestKey.STATUS.key, ItemStatus.NOT_STARTED))
        self.title = item.get(ManifestKey.TITLE.key) or self.title
        repository_name = item.get(ManifestKey.REPOSITORY.key) or manifest.get(
            ManifestKey.DEFAULT_REPOSITORY.key
        )
        if repository_name:
            self.repository = Repository.parse(text=repository_name)
        self.focus = tuple(manifest.get(ManifestKey.FOCUS.key) or ())
        if branch_name := item.get(ManifestKey.BRANCH.key):
            self.branch_names.add(branch_name)
        self.depends_on_another = bool(item.get(ManifestKey.DEPENDS_ON.key))
        self.pull_request_number = item.get(ManifestKey.PULL_REQUEST_NUMBER.key)
        is_underway = status in (ItemStatus.IN_PROGRESS, ItemStatus.DONE)
        if is_underway or self.pull_request_number is not None:
            self.started_at = self.started_at or change.committed_at
        self.latest_size = item.get(ManifestKey.SIZE.key)
        if self.started_at is None:
            self.size_before_start = self.latest_size
        is_done = status is ItemStatus.DONE
        self.finished_at = (
            (self.finished_at or change.committed_at) if is_done else None
        )

    def take_over(self, *, earlier: ItemLife) -> None:
        """
        Add what is known of the same work in the plan it came from.

        :param earlier: The item there.
        """
        self.written_at = min(self.written_at, earlier.written_at)
        self.is_from_before_record |= earlier.is_from_before_record
        self.is_waited_for |= earlier.is_waited_for
        self.branch_names |= earlier.branch_names
        self.change_days |= earlier.change_days
        self.size_before_start = self.size_before_start or earlier.size_before_start
        self.started_at = min(
            filter(None, (self.started_at, earlier.started_at)), default=None
        )
        self.finished_at = min(
            filter(None, (self.finished_at, earlier.finished_at)), default=None
        )


# %% every item


@dataclass(kw_only=True)
class ItemLives:
    """
    Every item of the plans, collected save by save in the order they were made.
    """

    most_items_changed_by_hand: int = 5
    """
    The most items a person rewrites in one save; more is a bulk edit, which is no real
    change of any of them.
    """

    move_window: timedelta = timedelta(days=21)
    """
    How long after or before an item leaves its plan the same item in another one is the
    same work.
    """

    life_by_reference: dict[ItemReference, ItemLife] = field(default_factory=dict)
    """
    The items a plan holds now, by where they are.
    """

    dropped_lives: list[ItemLife] = field(default_factory=list)
    """
    The items no plan holds any more, the first one dropped leading.
    """

    @classmethod
    def from_histories(cls, *, histories: Iterable[NotesHistory]) -> ItemLives:
        """
        :param histories: The notes branches, all of them, since work moves between
            them.
        :raises GitCommandFailed: If one cannot be read.
        :return: The items of all of them.
        """
        saves = [
            (position == 0, tuple(changes))
            for history in histories
            for position, (_, changes) in enumerate(
                groupby(history.plan_changes(), key=lambda change: change.commit)
            )
        ]
        lives = cls()
        for is_first, changes in sorted(
            saves, key=lambda save: save[1][0].committed_at
        ):
            lives.add_save(changes=changes, is_first=is_first)
        return lives

    @property
    def every_life(self) -> tuple[ItemLife, ...]:
        """
        Every item, those still in a plan first.
        """
        return (*self.life_by_reference.values(), *self.dropped_lives)

    def add_save(self, *, changes: tuple[PlanChange, ...], is_first: bool) -> None:
        """
        :param changes: What the next commit did to each plan.
        :param is_first: Whether it is the first commit of its notes branch.
        """
        rewritten: list[ItemLife] = []
        for change in changes:
            rewritten.extend(self._rewritten_by(change=change))
            for identifier, item in change.after.item_by_identifier.items():
                self._read_item(
                    reference=change.reference_of(identifier=identifier),
                    item=item,
                    change=change,
                    is_first=is_first,
                )
            self._mark_waited_for(change=change)
        for change in changes:
            for identifier in change.dropped_identifiers:
                self._drop(
                    reference=change.reference_of(identifier=identifier), change=change
                )
        if len(rewritten) <= self.most_items_changed_by_hand:
            for life in rewritten:
                life.change_days.add(changes[0].committed_at.date())

    def _rewritten_by(self, *, change: PlanChange) -> Iterator[ItemLife]:
        """
        :param change: What a commit did to one plan.
        :return: Each item the plan already held whose text it changed.
        """
        after = change.after.item_by_identifier
        for identifier, before in change.before.item_by_identifier.items():
            if identifier in after and PlanVersion.sentences_of(
                item=before
            ) != PlanVersion.sentences_of(item=after[identifier]):
                yield self.life_by_reference[change.reference_of(identifier=identifier)]

    def _read_item(
        self,
        *,
        reference: ItemReference,
        item: dict[str, Any],
        change: PlanChange,
        is_first: bool,
    ) -> None:
        """
        :param reference: An item a plan holds now.
        :param item: The item as the plan holds it.
        :param change: The change to the plan.
        :param is_first: Whether the change is in the first commit of its branch.
        """
        is_new = reference not in self.life_by_reference
        if is_new:
            self.life_by_reference[reference] = ItemLife(
                reference=reference,
                written_at=change.committed_at,
                is_from_before_record=is_first,
            )
        life = self.life_by_reference[reference]
        life.read_version(item=item, change=change)
        if not is_new:
            return
        earlier = life.namesake_or_first_of(
            lives=(
                dropped
                for dropped in reversed(self.dropped_lives)
                if change.committed_at - dropped.dropped_at <= self.move_window
                and dropped.is_same_work_as(other=life)
            )
        )
        if earlier is not None:
            self.dropped_lives.remove(earlier)
            life.take_over(earlier=earlier)

    def _mark_waited_for(self, *, change: PlanChange) -> None:
        """
        :param change: What a commit did to one plan.
        """
        for item in change.after.item_by_identifier.values():
            for needed in item.get(ManifestKey.DEPENDS_ON.key) or ():
                life = self.life_by_reference.get(
                    change.reference_of(identifier=str(needed))
                )
                if life is not None and life.started_at is None:
                    life.is_waited_for = True

    def _drop(self, *, reference: ItemReference, change: PlanChange) -> None:
        """
        Take an item out of its plan: the same work in another plan goes on, else it is
        over.

        :param reference: The item.
        :param change: The change that took it out.
        """
        life = self.life_by_reference.pop(reference)
        if change.counts_as_landed(item_count=len(change.dropped_identifiers)):
            life.finished_at = life.finished_at or change.committed_at
        copy = life.namesake_or_first_of(
            lives=(
                other
                for other in self.life_by_reference.values()
                if change.committed_at - other.written_at <= self.move_window
                and life.is_same_work_as(other=other)
            )
        )
        if copy is None:
            life.dropped_at = change.committed_at
            self.dropped_lives.append(life)
        else:
            copy.take_over(earlier=life)
