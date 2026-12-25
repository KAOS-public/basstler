"""
Tests for basstler.recommender.landed_work_habits: where the merged effort goes and how
long others take to merge.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from basstler.recommender.landed_work_habits import (
    ShareOfOwnTools,
    WaitForOthers,
)
from basstler.recommender.owner_identity import MergeCredit
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.work_findings import FindingBasis
from basstler.recommender.work_past import MergedPullRequest, WorkGroup
from basstler.text_file import TextFile
from basstler_testing.constants.paths import PriorityPolicyFile

from .work_past_builders import ROBOT, TOOLBOX, landed_change, moment, past, piece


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

    assert len(habit.all_work.merges) == 3
    assert habit.all_work.tool_share == pytest.approx(2 / 3)
    assert habit.finding().text == (
        "In the last 8 full weeks your own tools were about 67% of the merged code, by "
        f"points. You have now chosen {most_share:.0%} as the limit."
    )
    assert "By points: own tools 67%, research code 33%." in habit.finding().evidence


def test_work_merged_elsewhere_counts_in_the_same_points(policy: PriorityPolicy):
    """
    Two changes of tools and one of research can be read, and as many of other work are
    elsewhere, besides one of the running week.
    """
    changes = tuple(
        landed_change(landed=8, number=number, group=group)
        for number, group in enumerate(
            (WorkGroup.TOOLS, WorkGroup.TOOLS, WorkGroup.RESEARCH)
        )
    )
    readable = past(piece(written=0), changes=changes, looked=22)
    elsewhere = tuple(
        MergedPullRequest(
            repository=TOOLBOX,
            pull_request_number=number,
            landed_at=moment(day),
            hand_written_line_count=change.hand_written_line_count,
            merge_credit=MergeCredit.SESSION_COMMITS,
            group=WorkGroup.OTHER,
        )
        for number, (change, day) in enumerate(
            zip((*changes, changes[0]), (9, 10, 11, 21), strict=True)
        )
    )
    habit = ShareOfOwnTools(
        past=replace(readable, merged_elsewhere=elsewhere), policy=policy
    )

    assert habit.all_work.tool_share == pytest.approx(1 / 3)
    evidence = habit.finding().evidence
    assert "6 merged pull requests, 3 of them in private repositories" in evidence
    assert "in 3 of them only an assistant did" in evidence
    assert "own tools 33%, research code 17%, other work 50%" in evidence
    assert "Without the private ones your own tools would be 67%" in evidence


def test_without_work_merged_elsewhere_none_is_mentioned(policy: PriorityPolicy):
    """
    And what private repositories hold is said to be missing.
    """
    work = past(piece(written=0), changes=(landed_change(landed=8),), looked=22)
    evidence = ShareOfOwnTools(past=work, policy=policy).finding().evidence
    assert "Without the private" not in evidence
    assert "Private repositories are not seen" in evidence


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


@pytest.mark.parametrize(("landed", "is_counted"), [(10, True), (9, False)])
def test_merges_of_the_last_five_months_tell_the_wait(landed: float, is_counted: bool):
    """
    The look is on day 160, which is 150 days after day 10.
    """
    change = landed_change(
        landed=landed, group=WorkGroup.RESEARCH, is_merged_by_author=False
    )
    habit = WaitForOthers(past=past(piece(written=0), changes=(change,), looked=160))
    assert (ROBOT in habit.waits_by_repository) is is_counted


def test_a_part_of_a_day_is_a_day_begun():
    """
    All twenty waited two days and a half.
    """
    changes = tuple(
        landed_change(
            landed=20,
            began=17.5,
            number=number,
            group=WorkGroup.RESEARCH,
            is_merged_by_author=False,
        )
        for number in range(20)
    )
    finding = WaitForOthers(past=past(piece(written=0), changes=changes)).finding()
    assert finding.title == "After 3 days without a merge, ask"
    assert finding.try_this == "Write one friendly line to the reviewer after 3 days."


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
