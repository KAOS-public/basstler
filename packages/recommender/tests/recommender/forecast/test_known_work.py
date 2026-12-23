"""
Tests for the work known on one day, and what each step of it waits on.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from basstler.plan.model import ItemStatus
from basstler_testing.manifest_builders import manifest_item

from .history_builders import (
    FIRST_DAY,
    FORECAST_DAY,
    pull_request,
    saved_plan,
    work_history,
)


def step_named(work, identifier):
    """
    :return: The step carrying the item with that id.
    """
    return next(
        step
        for step in work.steps
        if identifier in [item.item_identifier for item in step.items]
    )


def names_waited_on(work, position):
    """
    :return: The names of the steps the one at *position* waits on.
    """
    return [work.steps[needed].name for needed in work.waits_on[position]]


def test_a_landed_item_is_no_step():
    """
    Its pull request merged, whatever status the plan still says.
    """
    manifest = saved_plan(manifest_item("a", pull_request_number=1), manifest_item("b"))
    history = work_history(
        manifest,
        pull_requests=[pull_request(1, opened_on=FIRST_DAY, merged_on=FIRST_DAY)],
    )
    work = history.work_on(day=FORECAST_DAY)
    assert [step.items[0].item_identifier for step in work.steps] == ["b"]


def test_items_of_one_pull_request_are_one_step():
    """
    They land together, so neither waits on the other.
    """
    manifest = saved_plan(
        manifest_item("a", pull_request_number=1),
        manifest_item("b", pull_request_number=1, depends_on=["a"]),
    )
    opened = pull_request(1, opened_on=FIRST_DAY)
    work = work_history(manifest, pull_requests=[opened]).work_on(day=FORECAST_DAY)
    assert [item.item_identifier for item in work.steps[0].items] == ["a", "b"]
    assert work.steps[0].pull_request == opened
    assert work.waits_on == ((),)


def test_a_step_stands_after_what_it_waits_on():
    """
    The plan lists the waiting item first.
    """
    manifest = saved_plan(
        manifest_item("late", depends_on=["early"]), manifest_item("early")
    )
    work = work_history(manifest, pull_requests=[]).work_on(day=FORECAST_DAY)
    assert [step.items[0].item_identifier for step in work.steps] == [
        "early",
        "late",
    ]
    assert work.waits_on == ((), (0,))
    assert work.waited_on_by == ((1,), ())


def test_a_stacked_pull_request_waits_on_the_one_below_it():
    """
    No plan names either.
    """
    history = work_history(
        saved_plan(),
        pull_requests=[
            pull_request(2, opened_on=FIRST_DAY, base_branch_name="branch-1"),
            pull_request(1, opened_on=FIRST_DAY),
        ],
    )
    work = history.work_on(day=FORECAST_DAY)
    position = work.positions_by_pull_request[2]
    assert names_waited_on(work, position) == ["#1"]


def test_work_behind_a_deferred_item_is_held():
    """
    So is the work behind that work.
    """
    manifest = saved_plan(
        manifest_item("deferred", status=ItemStatus.DEFERRED.value),
        manifest_item("behind", depends_on=["deferred"]),
        manifest_item("further", depends_on=["behind"]),
        manifest_item("free"),
    )
    work = work_history(manifest, pull_requests=[]).work_on(day=FORECAST_DAY)
    held = {
        name: step_named(work, name).is_held for name in ("behind", "further", "free")
    }
    assert held == {"behind": True, "further": True, "free": False}


@pytest.mark.parametrize(
    ("later_items", "is_settled"),
    [
        pytest.param([], True, id="taken out of the plan"),
        pytest.param([manifest_item("a")], False, id="still planned"),
        pytest.param(
            [manifest_item("a", status=ItemStatus.DEFERRED.value)],
            False,
            id="set aside",
        ),
        pytest.param([manifest_item("a", pull_request_number=1)], True, id="landed"),
    ],
)
def test_an_item_settles_when_it_lands_or_leaves_the_plans(later_items, is_settled):
    """
    Setting it aside settles nothing.
    """
    changed_on = FIRST_DAY + timedelta(days=3)
    history = work_history(
        saved_plan(manifest_item("a"), manifest_item("other")),
        saved_plan(*later_items, manifest_item("other"), saved_on=changed_on),
        pull_requests=[pull_request(1, opened_on=changed_on, merged_on=changed_on)],
    )
    step = step_named(history.work_on(day=changed_on), "a")
    assert history.work_on(day=FORECAST_DAY).has_settled(step=step) is is_settled
