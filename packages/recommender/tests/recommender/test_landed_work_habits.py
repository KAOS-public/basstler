"""
Tests for basstler.recommender.landed_work_habits: where the merged effort goes and how
long others take to merge.
"""

from __future__ import annotations

import pytest

from basstler.recommender.landed_work_habits import (
    PlannedPiecesPerDay,
    ShareOfOwnTools,
    WaitForOthers,
    WeekOfPoints,
)
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.work_findings import FindingBasis
from basstler.recommender.work_past import WorkGroup
from basstler.text_file import TextFile
from basstler_testing.constants.paths import PriorityPolicyFile

from .work_past_builders import ROBOT, landed_change, past, piece


@pytest.fixture
def policy() -> PriorityPolicy:
    """
    :return: The policy with a most share for the own tools.
    """
    return PriorityPolicy.from_yaml(
        text=TextFile(path=PriorityPolicyFile.DAILY_LIST).read()
    )


# %% where the effort goes


def test_a_week_with_little_merged_says_nothing_of_the_share(policy: PriorityPolicy):
    """
    The second week holds two large tool changes and a large research one, the third
    only one small change.
    """
    large = policy.size_buckets[-1]
    changes = (
        landed_change(landed=8, lines=5000, number=1),
        landed_change(landed=9, lines=5000, number=2),
        landed_change(landed=9, lines=5000, number=3, group=WorkGroup.RESEARCH),
        landed_change(landed=15, lines=1, number=4),
    )
    habit = ShareOfOwnTools(
        past=past(piece(written=0), changes=changes, looked=22),
        policy=policy,
        least_points=3 * large.points,
    )
    assert habit.weeks == (
        WeekOfPoints(points=3 * large.points, tool_points=2 * large.points),
    )
    assert habit.finding().basis is FindingBasis.OBSERVED


def test_a_share_under_the_planned_most_is_no_finding(policy: PriorityPolicy):
    """
    Everything merged was research.
    """
    changes = tuple(
        landed_change(landed=8, lines=5000, number=number, group=WorkGroup.RESEARCH)
        for number in range(20)
    )
    work = past(piece(written=0), changes=changes, looked=22)
    assert ShareOfOwnTools(past=work, policy=policy).finding() is None


# %% waiting for a reviewer


def test_only_what_somebody_else_merged_lately_tells_how_long_others_take():
    """
    The others were merged by the author, were tools, or landed long ago.
    """
    changes = (
        landed_change(
            landed=95, began=93, group=WorkGroup.RESEARCH, is_merged_by_author=False
        ),
        landed_change(landed=96, began=90, number=2, group=WorkGroup.RESEARCH),
        landed_change(landed=97, began=90, number=3, is_merged_by_author=False),
        landed_change(
            landed=1, number=4, group=WorkGroup.RESEARCH, is_merged_by_author=False
        ),
    )
    habit = WaitForOthers(past=past(piece(written=0), changes=changes, looked=160))
    (repository,) = habit.waits_by_repository
    assert repository == ROBOT
    assert habit.waits_by_repository[ROBOT].values == (2,)
    assert habit.finding() is None


def test_enough_merges_say_when_a_wait_is_long():
    """
    The waits rise by half a day up to ten days.
    """
    changes = tuple(
        landed_change(
            landed=20,
            began=20 - number / 2,
            number=number,
            group=WorkGroup.RESEARCH,
            is_merged_by_author=False,
        )
        for number in range(1, 21)
    )
    habit = WaitForOthers(past=past(piece(written=0), changes=changes))
    assert habit.finding().basis is FindingBasis.MEASURED
    assert "9 days" in habit.finding().title


# %% how big a planned piece is


def test_open_pieces_smaller_than_finished_ones_are_told(policy: PriorityPolicy):
    """
    The finished piece took the largest size.
    """
    smallest, largest = policy.size_buckets[0], policy.size_buckets[-1]
    finished = piece(
        name="done", started=1, ended=2, change=landed_change(landed=2, lines=5000)
    )
    small = piece(name="small", planned_size=smallest.name)
    large = piece(name="large", planned_size=largest.name)

    habit = PlannedPiecesPerDay(past=past(finished, small), policy=policy)

    assert habit.finished_points == (largest.points,)
    assert habit.named_points == (smallest.points,)
    assert habit.finding().basis is FindingBasis.OBSERVED
    assert (
        PlannedPiecesPerDay(past=past(finished, large), policy=policy).finding() is None
    )
