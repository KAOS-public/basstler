"""
Tests for the words of the owner's page: areas, days, findings and what a list leaves out.
"""

from __future__ import annotations

from datetime import date
from itertools import chain

import pytest

from basstler.recommender.absence import AbsenceReason
from basstler.recommender.day_plan import HiddenReason
from basstler.recommender.exceptions import (
    DeadlinePassed,
    GoalFinding,
    GoalFitsPlannedPaceOnly,
    GoalNoLongerFits,
    GoalPaceNotKnown,
    GoalPiecesNotFound,
    GoalWaitsForOtherWork,
    LeastShareNotServed,
    ProblemsNotDescribed,
    SettingFitsNoTarget,
    WorkWithoutFocusArea,
)
from basstler.recommender.owner_settings import SettingIdentifier, ToolsMostShare
from basstler.recommender.page_words import (
    OWN_TOOLS_WORD,
    PHD_WORD,
    WORDS_BY_LEFT_OUT_REASON,
    AreaWords,
)
from basstler.recommender.plain_findings import FindingWords
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_inputs import SetAsideReason
from basstler.recommender.weekly_pace import WeeklyPace
from basstler.recommender.wording import DueDay, PlainDay
from basstler.recommender.work_task import WaitingReason
from basstler.text_file import TextFile

from basstler_testing.constants.paths import PriorityPolicyFile

MONDAY = date(2030, 1, 21)
"""
The day the page is read.
"""


@pytest.fixture
def words() -> FindingWords:
    """
    The words under the dataset's policy with one least and one most share.
    """
    policy = PriorityPolicy.from_yaml(
        text=TextFile(path=PriorityPolicyFile.MORNING.value).read()
    )
    return FindingWords(areas=AreaWords(policy=policy))


# %% days


@pytest.mark.parametrize(
    ("deadline", "text"),
    [
        (date(2030, 1, 24), "is due on 24 January, in 3 days"),
        (date(2030, 1, 21), "is due today"),
        (date(2030, 1, 20), "was due on 20 January, 1 day ago"),
        (date(2029, 12, 31), "was due on 31 December 2029, 21 days ago"),
    ],
)
def test_a_deadline_is_named_as_a_reader_says_it(deadline: date, text: str):
    """
    With the year only when it is another one.
    """
    assert DueDay(deadline=deadline, day=MONDAY).plain_text == text


def test_a_day_of_another_year_carries_it():
    """
    So that December is not taken for the next one.
    """
    assert PlainDay(named_day=date(2029, 12, 4), day=MONDAY).text == "4 December 2029"


# %% what a list leaves out


def test_every_reason_to_leave_work_out_has_words():
    """
    But the one the page counts itself.
    """
    reasons = set(chain(SetAsideReason, WaitingReason, AbsenceReason, HiddenReason))

    assert set(WORDS_BY_LEFT_OUT_REASON) == reasons - {HiddenReason.RANKED_LOWER}


def test_no_two_reasons_share_their_words():
    """
    They would stand on the page twice.
    """
    words = list(WORDS_BY_LEFT_OUT_REASON.values())

    assert len(set(words)) == len(words)


# %% findings


def test_the_most_urgent_finding_comes_first(words: FindingWords):
    """
    And one about the files a list is made from has no words.
    """
    findings = words.in_order_of_urgency(
        findings=(
            ProblemsNotDescribed(problem_ids=("lost-notes",)),
            WorkWithoutFocusArea(task_count=1),
            DeadlinePassed(
                title="Send the form", deadline=date(2030, 1, 20), day=MONDAY
            ),
        )
    )

    assert [finding.text for finding in findings] == [
        "\u201cSend the form\u201d was due on 20 January, 1 day ago.",
        "1 piece of work has no known area, so no share counts it.",
    ]


def test_one_finding_a_day_is_about_something_aimed_at(words: FindingWords):
    """
    The most urgent of them, so that others have a place too.
    """
    missing = WorkWithoutFocusArea(task_count=1)
    findings = words.in_order_of_urgency(
        findings=(
            GoalPiecesNotFound(title="the talk", piece_count=1),
            GoalWaitsForOtherWork(title="the course"),
            GoalWaitsForOtherWork(title="the defence"),
            missing,
        )
    )

    assert findings == (
        words.words_of(GoalWaitsForOtherWork(title="the course")),
        words.words_of(missing),
    )


def test_an_area_is_named_in_the_pages_words(words: FindingWords):
    """
    The one with a least share is the PhD, whatever the policy calls it.
    """
    policy = words.areas.policy
    phd_name = policy.leading_target.focus_area_name

    finding = words.words_of(
        LeastShareNotServed(
            focus_area_name=phd_name,
            missing_points=6.0,
            listed_points=3,
            ready_points=4,
            reason=HiddenReason.RANKED_LOWER,
        )
    )

    assert finding.text.startswith(f"{PHD_WORD} still needs 6 points this week")
    assert words.areas.word_of(area_name=policy.capped_target.focus_area_name) == (
        OWN_TOOLS_WORD
    )


GOAL_PACE = {
    "title": "the defence",
    "deadline": date(2030, 3, 29),
    "open_points": 40,
    "points_due_earlier": 0,
    "measured_pace": WeeklyPace(middle=6, lowest=0, highest=9, unsized_count=0),
    "points_that_fit": 13,
    "planned_pace": 15,
    "points_that_fit_as_planned": 31,
}
"""
A goal with more open points than its area's pace gets done.
"""


@pytest.mark.parametrize(
    ("finding", "text"),
    [
        (
            GoalNoLongerFits(**GOAL_PACE),
            "\u201cthe defence\u201d no longer fits before 29 March 2030: 40 points are "
            "open; at the pace of your last weeks (6 points a week, between 0 and 9) "
            "about 13 fit; at your planned pace (15 points a week) about 31.",
        ),
        (
            GoalFitsPlannedPaceOnly(**GOAL_PACE),
            "\u201cthe defence\u201d is ready before 29 March 2030 only if you go faster "
            "than lately: 40 points are open; at the pace of your last weeks (6 points a "
            "week, between 0 and 9) about 13 fit; at your planned pace (15 points a "
            "week) about 31.",
        ),
        (
            GoalNoLongerFits(
                **{
                    **GOAL_PACE,
                    "points_due_earlier": 64,
                    "measured_pace": WeeklyPace(
                        middle=6, lowest=0, highest=9, unsized_count=14
                    ),
                }
            ),
            "\u201cthe defence\u201d no longer fits before 29 March 2030: 40 points are "
            "open, after 64 due earlier; at the pace of your last weeks (6 points a "
            "week, between 0 and 9, the size of 14 finished pieces guessed) about 13 "
            "fit; at your planned pace (15 points a week) about 31.",
        ),
        (
            GoalPaceNotKnown(
                **{**GOAL_PACE, "measured_pace": None, "points_that_fit": None}
            ),
            "Nobody knows whether \u201cthe defence\u201d is ready before 29 March 2030: "
            "40 points are open; the pace of your last weeks is not known; at your "
            "planned pace (15 points a week) about 31 fit.",
        ),
        (
            GoalWaitsForOtherWork(title="the defence"),
            "No step of \u201cthe defence\u201d can be done today.",
        ),
        (
            GoalPiecesNotFound(title="the defence", piece_count=2),
            "2 pieces of \u201cthe defence\u201d could not be found.",
        ),
    ],
)
def test_what_a_goal_needs_is_said_without_file_names(
    finding: GoalFinding, text: str, words: FindingWords
):
    """
    Whatever keeps it from being ready in time.
    """
    assert words.words_of(finding).text == text


def test_a_setting_without_effect_is_named_by_its_question(words: FindingWords):
    """
    Its identifier stands nowhere on the page.
    """
    finding = words.words_of(
        SettingFitsNoTarget(setting_name=SettingIdentifier.TOOLS_MOST_SHARE)
    )

    assert ToolsMostShare.title in finding.text
    assert SettingIdentifier.TOOLS_MOST_SHARE not in finding.text
