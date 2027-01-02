"""
Tests for basstler.recommender.day_refill: what a ranking publishes for its reader to
fill the day again.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from basstler.github.pull_request_state import LiveState
from basstler.github.states import CombinedCheckState
from basstler.plan.model import ItemStatus
from basstler.recommender.day_refill import DayFillingRules, DayRefill, StackedWork
from basstler.recommender.priority_policy import WeeklyTarget
from basstler.recommender.work_ranker import WorkRanker
from basstler_testing.manifest_builders import manifest_item

from .ranked_work_builders import (
    PULL_REQUEST_NUMBER,
    RecordedIssues,
    open_pull_request_on,
    ranking_policy,
    repository_work,
    resolved_plan,
)
from .test_work_ranker import plan_with_a_stacked_bug


def weekly_targets() -> tuple[WeeklyTarget, ...]:
    """
    :return: The weekly targets of a policy that has some.
    """
    return (
        WeeklyTarget(focus_area_name="declared", least_point_share_of_the_week=0.5),
    )


# %% the rules


@pytest.mark.parametrize(
    ("targets", "publishes_shares", "published"),
    [
        (weekly_targets(), True, weekly_targets()),
        (weekly_targets(), False, None),
        ((), True, ()),
        ((), False, ()),
    ],
    ids=["shown", "kept back", "none to show", "none to keep back"],
)
def test_shares_kept_back_are_told_apart_from_a_policy_without_shares(
    targets: tuple[WeeklyTarget, ...],
    publishes_shares: bool,
    published: tuple[WeeklyTarget, ...] | None,
):
    """
    A day can be filled again without shares only when the policy has none.
    """
    policy = replace(ranking_policy(), weekly_targets=targets)

    rules = DayFillingRules.from_policy(
        policy=policy, publishes_shares=publishes_shares
    )

    assert rules == DayFillingRules(
        slots=policy.daily_queue.slots, weekly_targets=published
    )


# %% the work


def test_only_a_ranked_task_on_another_ranked_one_is_stacked_work():
    """
    The bug's pull request is stacked on the feature's, which has a failed check to fix.
    """
    plan = plan_with_a_stacked_bug(check_state=CombinedCheckState.FAILURE)
    tasks = (
        WorkRanker(policy=ranking_policy())
        .rank(repositories=[repository_work(plan)])
        .tasks
    )
    base, stacked = tasks

    assert [task.item.identifier for task in tasks] == ["base", "stacked-bug"]
    assert StackedWork.every_one_among(tasks=tasks) == (
        StackedWork(work=stacked.work_name, stacked_on=(base.work_name,)),
    )
    assert StackedWork.every_one_among(tasks=(stacked,)) == ()


def test_unfinished_work_names_every_open_item_and_issue_but_a_tracking_one():
    """
    Each item beside whether its name is listed.
    """
    issues = RecordedIssues.read()
    plan = resolved_plan(
        manifest_item("done", status=ItemStatus.DONE.value),
        manifest_item(
            "merged",
            status=ItemStatus.IN_PROGRESS.value,
            pull_request_number=PULL_REQUEST_NUMBER,
        ),
        manifest_item("new"),
        manifest_item("deferred", status=ItemStatus.DEFERRED.value),
        tracking_issue=issues.assigned_to_owner.number,
    )
    merged = plan.plan.items_by_identifier["merged"]
    open_pull_request_on(merged)
    merged.live_state = LiveState.MERGED
    work = repository_work(plan, issues=(issues.unassigned, issues.assigned_to_owner))

    assert DayRefill.unfinished_work_in(repository_work=work) == (
        f"owner/repo:{plan.plan.id}/new",
        f"owner/repo:{plan.plan.id}/deferred",
        f"owner/repo#{issues.unassigned.number}",
    )
