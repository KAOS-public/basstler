"""
Tests for why the day's list is as it is, as the page says it in few words.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from basstler.github.account import GitHubAccount
from basstler.plan_site.private_day.list_reasons import ListReasons, ListReasonsMaker
from basstler.plan_site.private_day.private_task import PrivateTaskMaker
from basstler.plan_site.private_ranking_command import write_daily_list
from basstler.recommender.owner_settings import OwnerSettings
from basstler.recommender.private_inputs import WorkDone, WorkLog

from .private_day_making import MONDAY, PrivateMorning


@pytest.fixture
def morning(tmp_path: Path) -> PrivateMorning:
    """
    The dataset's morning.
    """
    return PrivateMorning.in_folder(folder=tmp_path)


def rewrite_list(*, morning: PrivateMorning) -> None:
    """
    :param morning: A morning whose private files changed, whose list is made again.
    """
    write_daily_list(
        morning.settings,
        recommendations=morning.recommendations,
        output=morning.daily_list,
    )


def lines_of(reasons: ListReasons) -> list[str]:
    """
    :param reasons: Why a list is as it is.
    :return: Its lines as a reader sees them.
    """
    return [
        f"{line.subject} {line.text}"
        for line in (*reasons.areas, *reasons.listed, *reasons.left_out)
    ]


def test_each_line_says_what_the_run_recorded(morning: PrivateMorning):
    """
    The figure script is the next step of the goal named the defence.
    """
    assert lines_of(morning.day_with_answers.list_reasons) == [
        "PhD. At least 18 points, 0 counted. 3 tasks.",
        "Own tools. At most 9 points, 0 counted. Nothing useful is ready.",
        "Startup. 0 counted. Nothing useful is ready.",
        "1. Work with the nearest deadline waits for it.",
        "2. PhD is furthest behind its least share. The defence first.",
        "3. PhD is furthest behind its least share.",
        "4. Nobody knows whom it helps.",
        "Make the build\u2026: Put off by you.",
    ]


def test_the_startup_line_says_how_many_issues_go_first(morning: PrivateMorning):
    """
    Once an account is named whose issues do.
    """
    folder = morning.private_folder
    replace(
        OwnerSettings.read_from(folder=folder),
        priority_issue_authors=(GitHubAccount(login="bakery-client"),),
    ).write_to(folder=folder)
    rewrite_list(morning=morning)

    [startup] = [
        line
        for line in lines_of(morning.day_with_answers.list_reasons)
        if line.startswith("Startup.")
    ]
    assert startup.endswith("Issues waiting for you go first: 0 open.")


def test_what_was_done_on_the_day_is_kept_beside_what_is_listed(
    morning: PrivateMorning,
):
    """
    Both take up room of the day.
    """
    assert morning.day.done_points == 0
    folder = morning.private_folder
    log = WorkLog.read_from(folder=folder)
    replace(
        log,
        work_done=(
            *log.work_done,
            WorkDone(focus_area_name="household", day=MONDAY, points=2),
        ),
    ).write_to(folder=folder)
    rewrite_list(morning=morning)

    assert morning.day.done_points == 2


@pytest.mark.parametrize(
    ("subject", "outcome"),
    [
        ("PhD.", "Each Refresh uses it. Your weekly shares stay."),
        ("Startup.", "It moves no task yet: nothing useful is ready here."),
    ],
)
def test_a_wish_says_whether_it_moves_anything(
    morning: PrivateMorning, subject: str, outcome: str
):
    """
    The PhD has three tasks listed, the startup has nothing to do.
    """
    [area] = [
        area
        for area in morning.day_with_answers.list_reasons.areas
        if area.subject == subject
    ]

    assert [wish.label for wish in area.wishes] == ["More", "Less"]
    assert all(wish.confirmation.endswith(f". {outcome}") for wish in area.wishes)


def test_left_out_work_gives_way_to_the_word_limit(morning: PrivateMorning):
    """
    The last of it first; the other lines stay.
    """
    facts = morning.facts
    maker = ListReasonsMaker(facts=facts, task_maker=PrivateTaskMaker(facts=facts))
    reasons = maker.list_reasons

    shorter = replace(maker, most_words=reasons.word_count - 1).list_reasons

    assert lines_of(shorter) == lines_of(reasons)[:-1]
