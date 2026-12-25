"""
Tests for basstler.recommender.landed_work_habits: where the merged effort goes and how
long others take to merge.
"""

from __future__ import annotations

import pytest

from basstler.recommender.landed_work_habits import (
    ShareOfOwnTools,
    WaitForOthers,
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


def test_only_the_last_eight_full_weeks_say_the_share(policy: PriorityPolicy):
    """
    Two of the three equal changes in them are tools; the research one from before them
    and the tool one of the running week do not count.
    """
    changes = (
        landed_change(landed=8, number=1, group=WorkGroup.RESEARCH),
        landed_change(landed=16, number=2),
        landed_change(landed=30, number=3),
        landed_change(landed=69, number=4, group=WorkGroup.RESEARCH),
        landed_change(landed=70, number=5),
    )
    habit = ShareOfOwnTools(
        past=past(piece(written=0), changes=changes, looked=72), policy=policy
    )
    most_share = policy.capped_target.most_point_share_of_the_week

    assert habit.change_count == 3
    assert habit.tool_share == pytest.approx(2 / 3)
    assert habit.finding().text == (
        "In the last 8 full weeks your own tools were about 67% of the merged code, by "
        f"size. You have now chosen {most_share:.0%} as the limit."
    )


@pytest.mark.parametrize(("tool_count", "is_told"), [(3, False), (4, True)])
def test_a_share_is_told_from_the_limit_on(
    policy: PriorityPolicy, tool_count: int, is_told: bool
):
    """
    Of ten equal changes, three tools are just the limit of thirty percent.
    """
    changes = tuple(
        landed_change(
            landed=8,
            number=number,
            group=WorkGroup.TOOLS if number < tool_count else WorkGroup.RESEARCH,
        )
        for number in range(10)
    )
    work = past(piece(written=0), changes=changes, looked=22)
    assert (ShareOfOwnTools(past=work, policy=policy).finding() is not None) is is_told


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
    assert habit.finding().title == "After 9 days without a merge, ask"


@pytest.mark.parametrize(
    ("longest_wait", "duration"),
    [(5, "5 days"), (7, "about a week"), (8, "about a week"), (9, "9 days")],
)
def test_a_wait_near_a_week_is_called_a_week(longest_wait: int, duration: str):
    """
    All twenty pull requests waited as long.
    """
    changes = tuple(
        landed_change(
            landed=20,
            began=20 - longest_wait,
            number=number,
            group=WorkGroup.RESEARCH,
            is_merged_by_author=False,
        )
        for number in range(20)
    )
    habit = WaitForOthers(past=past(piece(written=0), changes=changes))
    assert habit.finding().title == f"After {duration} without a merge, ask"
