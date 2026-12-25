"""
Tests for basstler.plan_site.work_observation.work_past_reading: what the plans, the
branches and the merges say together of each piece of work.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from basstler.plan.model import ItemStatus
from basstler.plan_site.work_observation.state_gathering import StateGathering
from basstler.plan_site.work_observation.work_past_reading import WorkPastReading
from basstler.recommender.work_past import (
    PlannedPiece,
    WorkEnd,
    WorkGroup,
    WorkGrouping,
    WorkPast,
)
from basstler_testing.manifest_builders import manifest_item, minimal_plan

from .conftest import FIRST_DAY, FORK, LOOK, ObservedWorld

BRANCH = "paint-door"
"""
The branch of the item the tests follow.
"""


def day_after(*, count: int) -> date:
    """
    :param count: How many days after the repositories begin.
    :return: The day.
    """
    return FIRST_DAY + timedelta(days=count)


def save_door(world: ObservedWorld, *, day: int, status: ItemStatus) -> None:
    """
    Save the one plan with its one item.

    :param world: The world.
    :param day: How many days after the first one.
    :param status: What the plan says of the item.
    """
    world.notes.save_plans(
        minimal_plan(
            default_repository=str(FORK),
            focus=["tooling"],
            items=[
                manifest_item("door", title="Paint", branch=BRANCH, status=status.value)
            ],
        ),
        day=day_after(count=day),
    )


def past_of(world: ObservedWorld) -> WorkPast:
    """
    :param world: The world.
    :return: What is known of its past, after a look at its present.
    """
    world.look()
    return WorkPastReading(
        gathering=StateGathering.open_in(
            private_folder=world.private_folder,
            made_at=LOOK,
            remote_root=world.remote_root.as_posix(),
            registry=world.notes.dated_repository.repository,
            landing_repositories=world.landing_repositories,
            pull_requests=world.pull_requests,
        ),
        grouping=WorkGrouping(tools_area_name="tooling", tool_matchers=()),
    ).work_past()


def only_piece(world: ObservedWorld) -> PlannedPiece:
    """
    :param world: The world.
    :return: Its one piece of work.
    """
    (piece,) = past_of(world).pieces
    return piece


def test_the_commits_of_its_branch_say_when_a_piece_was_worked_on(
    observed_world: ObservedWorld,
):
    """
    A commit from before the piece was written down is not its work.
    """
    observed_world.fork.start_branch(branch_name=BRANCH)
    observed_world.fork.commit(subject="Older", day=day_after(count=1))
    save_door(observed_world, day=2, status=ItemStatus.NOT_STARTED)
    for day in (5, 8):
        observed_world.fork.commit(
            subject=f"Coat {day}",
            day=day_after(count=day),
            files={Path("door.txt"): f"{day}"},
        )
    observed_world.fork.return_to_default_branch()

    piece = only_piece(observed_world)

    assert piece.started_at.date() == day_after(count=5)
    assert piece.change_days == (day_after(count=5), day_after(count=8))
    assert (piece.end, piece.is_start_known) == (None, True)
    assert piece.group is WorkGroup.TOOLS


def test_the_merge_of_its_branch_upstream_finishes_a_piece(
    observed_world: ObservedWorld,
):
    """
    The plan took it out without a word, and the upstream merged the branch before.
    """
    upstream = observed_world.upstream
    save_door(observed_world, day=1, status=ItemStatus.IN_PROGRESS)
    upstream.start_branch(branch_name=BRANCH)
    upstream.commit(
        subject="Coat", day=day_after(count=3), files={Path("door.py"): "green\n"}
    )
    upstream.merge_pull_request(
        number=7, branch_name=BRANCH, day=day_after(count=4), merger_name="Reviewer"
    )
    observed_world.notes.save_plans(
        minimal_plan(default_repository=str(FORK), items=[manifest_item("other")]),
        day=day_after(count=9),
    )

    past = past_of(observed_world)

    door = next(
        piece for piece in past.pieces if piece.reference.item_identifier == "door"
    )
    assert (door.end, door.ended_at.date()) == (WorkEnd.FINISHED, day_after(count=4))
    assert door.change in past.changes
    assert door.is_start_known is False


@pytest.mark.parametrize(
    ("status", "expected"), [(ItemStatus.DEFERRED, True), (ItemStatus.BLOCKED, False)]
)
def test_a_deferred_piece_is_set_aside(observed_world: ObservedWorld, status, expected):
    """
    A blocked piece is still expected of the owner.
    """
    save_door(observed_world, day=1, status=status)
    assert only_piece(observed_world).is_set_aside is expected
