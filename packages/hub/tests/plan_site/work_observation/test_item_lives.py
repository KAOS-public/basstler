"""
Tests for basstler.plan_site.work_observation.item_lives: when each item of the plans
began and ended, followed through every plan that held it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from basstler.github.repository import Repository
from basstler.plan.model import ItemStatus, ManifestKey
from basstler.plan_site.work_observation.item_lives import ItemLife, ItemLives
from basstler.plan_site.work_observation.plan_past import NotesHistory
from basstler.recommender.work_past import WorkEnd
from basstler.shell_configuration import PersonalNotesSetting
from basstler_testing.manifest_builders import manifest_item, minimal_plan

from .dated_repository import DatedNotes, DatedRepository

BEGUN = date(2030, 1, 7)
"""
The day the notes begin.
"""


@dataclass(frozen=True, kw_only=True)
class FollowedNotes:
    """
    A notes branch whose plans a test saves and then follows.
    """

    notes: DatedNotes
    """
    The branch.
    """

    def save(self, *, day: int, **items_by_plan_id: list[dict[str, Any]]) -> None:
        """
        :param day: How many days after the notes begin.
        :param items_by_plan_id: The items of each plan saved.
        """
        self.notes.save_plans(
            *(
                minimal_plan(id=plan_id, items=items)
                for plan_id, items in items_by_plan_id.items()
            ),
            day=day_after(count=day),
        )

    def lives(self) -> tuple[ItemLife, ...]:
        """
        :return: Every item followed to its end.
        """
        repository = self.notes.dated_repository
        return ItemLives.from_histories(
            histories=[
                NotesHistory(
                    repository=repository.repository,
                    git=repository.git,
                    branch_name=PersonalNotesSetting.BRANCH.default,
                )
            ]
        ).every_life

    def only_life(self) -> ItemLife:
        """
        :return: The one item but the ``filler`` every plan needs.
        """
        (life,) = (life for life in self.lives() if life.identifier != "filler")
        return life


@pytest.fixture
def followed(tmp_path: Path) -> FollowedNotes:
    """
    :return: A notes branch holding one plan with an item that never matters.
    """
    repository = DatedRepository.create_under(
        remote_root=tmp_path, repository=Repository(owner="someone", name="notes")
    )
    repository.commit(subject="Begin the notes", day=BEGUN)
    followed = FollowedNotes(notes=DatedNotes.begin_in(dated_repository=repository))
    followed.save(day=0, first=[filler()])
    return followed


def day_after(*, count: int) -> date:
    """
    :param count: How many days after the notes begin.
    :return: The day.
    """
    return BEGUN + timedelta(days=count)


def filler() -> dict[str, Any]:
    """
    :return: An item nothing happens to.
    """
    return manifest_item("filler", title="Stay as it is", branch=None)


def door(**changes: Any) -> dict[str, Any]:
    """
    :param changes: What the item says besides.
    :return: The item the tests follow.
    """
    return manifest_item(
        "door", **({"title": "Paint the door", "branch": None} | changes)
    )


# %% its start and its end


def test_an_item_is_followed_from_its_writing_to_its_finish(followed: FollowedNotes):
    """
    Each step is dated by the save that told it.
    """
    followed.save(day=1, first=[filler(), door(size="M")])
    followed.save(
        day=3, first=[filler(), door(size="L", status=ItemStatus.IN_PROGRESS.value)]
    )
    followed.save(day=6, first=[filler(), door(size="L", status=ItemStatus.DONE.value)])

    life = followed.only_life()

    assert life.written_at.date() == day_after(count=1)
    assert life.started_at.date() == day_after(count=3)
    assert life.ended_at.date() == day_after(count=6)
    assert life.end is WorkEnd.FINISHED
    assert (life.size_before_start, life.latest_size) == ("M", "L")
    assert life.is_from_before_record is False


def test_an_item_that_leaves_without_a_result_is_left(followed: FollowedNotes):
    """
    No commit and no plan says that it landed.
    """
    followed.save(day=1, first=[filler(), door()])
    followed.save(day=5, first=[filler()])

    life = followed.only_life()

    assert (life.end, life.started_at) == (WorkEnd.LEFT, None)
    assert life.ended_at.date() == day_after(count=5)


def test_a_finished_item_that_is_dropped_keeps_the_day_it_was_finished(
    followed: FollowedNotes,
):
    """
    Taking it out of the plan later is only tidying.
    """
    followed.save(day=1, first=[filler(), door(status=ItemStatus.DONE.value)])
    followed.save(
        day=5, first=[filler(), door(status=ItemStatus.DONE.value, notes="Dry.")]
    )
    followed.save(day=9, first=[filler()])

    life = followed.only_life()

    assert (life.end, life.ended_at.date()) == (WorkEnd.FINISHED, day_after(count=1))


@pytest.mark.parametrize(
    ("status", "finished_after"),
    [(ItemStatus.IN_PROGRESS, 9), (ItemStatus.DONE, 1)],
)
def test_an_item_dropped_as_landed_is_finished(
    followed: FollowedNotes, status: ItemStatus, finished_after: int
):
    """
    On the day it was dropped, unless the plan said so before.
    """
    followed.save(day=1, first=[filler(), door(status=status.value)])
    followed.notes.save_plans(
        minimal_plan(id="first", items=[filler()], landed_item_count=1),
        day=day_after(count=9),
    )

    life = followed.only_life()

    assert life.end is WorkEnd.FINISHED
    assert life.ended_at.date() == day_after(count=finished_after)


def test_an_item_begun_again_is_not_finished(followed: FollowedNotes):
    """
    What the plan says last counts.
    """
    followed.save(day=1, first=[filler(), door(status=ItemStatus.DONE.value)])
    followed.save(day=2, first=[filler(), door(status=ItemStatus.IN_PROGRESS.value)])

    assert followed.only_life().end is None


def test_an_item_of_the_first_save_is_from_before_the_record(followed: FollowedNotes):
    """
    It may have been planned long before.
    """
    (life,) = followed.lives()
    assert life.is_from_before_record is True


# %% moving between plans


@pytest.mark.parametrize(
    "moved",
    [door(title="Paint the green door"), door(id="paint-door")],
    ids=["same-id", "same-title"],
)
def test_an_item_moved_to_another_plan_is_one_life(followed: FollowedNotes, moved):
    """
    It may keep its id or only its title, and it stays as old as it was.
    """
    followed.save(day=1, first=[filler(), door(status=ItemStatus.IN_PROGRESS.value)])
    followed.save(day=4, first=[filler()], second=[moved])

    life = followed.only_life()

    assert life.reference.plan_id == "second"
    assert life.written_at.date() == day_after(count=1)
    assert life.started_at.date() == day_after(count=1)
    assert life.end is None


@pytest.mark.parametrize(("days_between", "expected_life_count"), [(20, 1), (30, 2)])
def test_an_item_that_comes_back_much_later_is_new(
    followed: FollowedNotes, days_between, expected_life_count
):
    """
    Three weeks out of every plan is the longest it stays the same.
    """
    followed.save(day=1, first=[filler(), door()])
    followed.save(day=2, first=[filler()])
    followed.save(day=2 + days_between, second=[door()])

    lives = [life for life in followed.lives() if life.identifier == "door"]

    assert len(lives) == expected_life_count


def test_an_item_copied_before_it_is_removed_is_one_life(followed: FollowedNotes):
    """
    Both plans held it for two days, and it is as old as in the first one.
    """
    followed.save(day=1, first=[filler(), door()])
    followed.save(day=4, second=[door()])
    followed.save(day=6, first=[filler()])

    life = followed.only_life()

    assert (life.reference.plan_id, life.end) == ("second", None)
    assert life.written_at.date() == day_after(count=1)


def test_an_item_goes_on_in_its_namesake_before_one_with_its_title(
    followed: FollowedNotes,
):
    """
    The second plan holds the door too, below another item with the same title.
    """
    followed.save(day=1, first=[filler(), door()])
    followed.save(day=4, second=[door(id="other-door"), door()])
    followed.save(day=6, first=[filler()])

    written_by_identifier = {
        life.identifier: life.written_at.date() for life in followed.lives()
    }

    assert written_by_identifier == {
        "filler": day_after(count=0),
        "door": day_after(count=1),
        "other-door": day_after(count=4),
    }


def test_an_item_that_comes_back_is_its_namesake_before_one_with_its_title(
    followed: FollowedNotes,
):
    """
    An item with the same title, written two days later, left the plan with it.
    """
    followed.save(day=1, first=[filler(), door()])
    followed.save(day=3, first=[filler(), door(), door(id="other-door")])
    followed.save(day=30, first=[filler()])
    followed.save(day=32, second=[door()])

    (life,) = (
        life
        for life in followed.lives()
        if life.end is None and life.identifier != "filler"
    )

    assert life.written_at.date() == day_after(count=1)


def test_items_leave_a_plan_in_the_order_it_held_them(followed: FollowedNotes):
    """
    So that the same notes always tell the same past.
    """
    names = ("roof", "wall", "floor", "window", "stairs", "garden")
    items = [door(id=name, title=f"Paint the {name}") for name in names]
    followed.save(day=1, first=[filler(), *items])
    followed.save(day=2, first=[filler()])

    left = tuple(
        life.identifier for life in followed.lives() if life.end is WorkEnd.LEFT
    )

    assert left == names


def test_new_work_named_like_finished_work_is_its_own(followed: FollowedNotes):
    """
    The first plan had recorded its door done before the second one named a door.
    """
    followed.save(day=1, first=[filler(), door(status=ItemStatus.DONE.value)])
    followed.save(day=4, second=[door()])
    followed.save(day=6, first=[filler()])

    ends = {
        life.reference.plan_id: life.end
        for life in followed.lives()
        if life.identifier == "door"
    }

    assert ends == {"first": WorkEnd.FINISHED, "second": None}


# %% what others need


def test_an_item_is_waited_for_when_another_depended_on_it_before_it_began(
    followed: FollowedNotes,
):
    """
    The filler was only named as needed once it was underway.
    """
    later = door(status=ItemStatus.IN_PROGRESS.value)
    needing = manifest_item("room", title="Furnish", depends_on=["door"])
    late_needing = manifest_item("late", title="Late", depends_on=["filler"])
    followed.save(day=1, first=[filler(), door(), needing])
    started_filler = filler() | {ManifestKey.STATUS.key: ItemStatus.IN_PROGRESS.value}
    followed.save(day=2, first=[started_filler, later, needing])
    followed.save(day=3, first=[started_filler, later, needing, late_needing])

    waited_for = {life.identifier for life in followed.lives() if life.is_waited_for}

    assert waited_for == {"door"}


def test_what_an_item_needs_and_its_pull_request_are_what_its_plan_says_last(
    followed: FollowedNotes,
):
    """
    The door no longer needs the filler, and was given another pull request.
    """
    followed.save(
        day=1, first=[filler(), door(depends_on=["filler"], pull_request_number=3)]
    )
    assert followed.only_life().depends_on_another

    followed.save(day=2, first=[filler(), door(pull_request_number=4)])
    life = followed.only_life()
    assert (life.depends_on_another, life.pull_request_number) == (False, 4)


# %% the days it was worked on


def test_only_a_small_save_is_a_change_by_hand(followed: FollowedNotes):
    """
    A save rewriting many items at once is a bulk edit.
    """
    others = [
        manifest_item(f"other-{number}", title=f"Other {number}") for number in range(6)
    ]
    rewritten = [item | {ManifestKey.NOTES.key: "Rewritten."} for item in others]
    followed.save(day=1, first=[filler(), door(), *others])
    followed.save(day=3, first=[filler(), door(notes="With green paint."), *others])
    followed.save(day=5, first=[filler(), door(notes="With blue."), *rewritten])

    (life,) = (life for life in followed.lives() if life.identifier == "door")

    assert life.change_days == {day_after(count=3)}
