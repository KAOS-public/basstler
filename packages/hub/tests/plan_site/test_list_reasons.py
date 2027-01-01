"""
Tests for why the day's list is as it is, as the page says it in few words.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from basstler.github.account import GitHubAccount
from basstler.plan_site.private_day.list_reasons import ListReasons
from basstler.plan_site.private_ranking_command import write_daily_list
from basstler.github.repository import Repository
from basstler.recommender.goals import Goals
from basstler.recommender.observations import (
    Observations,
    ObservedSource,
    RepositoryListing,
)
from basstler.recommender.owner_settings import OwnerSettings
from basstler.recommender.private_inputs import BenefitJudgements, WorkDone, WorkLog
from basstler.recommender.work_reference import PlanReferenceText, WorkReferenceText

from .private_day_making import MONDAY, PrivateMorning


BAKERY, GARDEN = (Repository(owner="bakery", name=name) for name in ("bread", "garden"))
"""
Two repositories.
"""

FIGURE_SCRIPT = WorkReferenceText().read(
    value="owner/repo:thesis/figure-script", read=None
)
"""
The dataset's next step of the defence.
"""

CALENDAR_EXPORT = WorkReferenceText().read(value="owner/repo#4", read=None)
"""
An idea for the owner's tools that helps somewhat.
"""

THESIS = PlanReferenceText().read(value="owner/repo:thesis", read=None)
"""
The plan holding it.
"""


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
        "PhD. 0 of at least 18 points. 3 tasks.",
        "Own tools. 0 of at most 9 points. Put off by you.",
        "Startup. 0 points. Nothing known to help is ready.",
        "1. Frees work with a near deadline.",
        "2. PhD is furthest behind. The defence first.",
        "3. PhD is furthest behind.",
        "4. Nobody knows whom it helps.",
        "Make the build\u2026: Put off by you.",
        "Calendar export loses\u2026: Your rule keeps new ideas back.",
    ]


def test_the_task_that_keeps_the_next_goal_moving_says_so(morning: PrivateMorning):
    """
    On its card and in the reasons of the list, with the name the goal has before the
    colon of its title.
    """
    folder = morning.private_folder
    goals = Goals.read_from(folder=folder)
    defence, *_ = goals.goals
    talk = replace(
        defence,
        identifier="talk",
        title="the talk: ten slides",
        deadline=MONDAY + timedelta(days=21),
        works=(CALENDAR_EXPORT,),
    )
    earlier = replace(defence, deadline=MONDAY + timedelta(days=20))
    replace(goals, goals=(earlier, talk)).write_to(folder=folder)
    rewrite_list(morning=morning)

    day = morning.day_with_answers
    [moving] = [task for task in day.today if task.work == CALENDAR_EXPORT]

    assert moving.reason == "Keeps \u201cthe talk\u201d moving."
    assert "One place a day keeps the goal after it moving." in {
        line.text for line in day.list_reasons.listed
    }


def test_a_task_known_to_help_only_by_its_plan_says_so(morning: PrivateMorning):
    """
    The figure script, which has no judgement of its own then.
    """
    folder = morning.private_folder
    benefits = BenefitJudgements.read_from(folder=folder)
    replace(
        benefits,
        judgements=tuple(
            replace(judgement, work=THESIS)
            if judgement.work == FIGURE_SCRIPT
            else judgement
            for judgement in benefits.judgements
        ),
    ).write_to(folder=folder)
    rewrite_list(morning=morning)

    assert [
        line
        for line in lines_of(morning.day_with_answers.list_reasons)
        if "judged" in line.casefold()
    ] == ["2. PhD is furthest behind. The defence first. Judged by its plan."]


def test_the_startup_line_says_how_many_issues_go_first(morning: PrivateMorning):
    """
    Once an account is named whose issues do, and how many repositories nobody could
    read them of: the one whose pull requests and issues both failed counts once.
    """
    folder = morning.private_folder
    replace(
        OwnerSettings.read_from(folder=folder),
        priority_issue_authors=(GitHubAccount(login="bakery-client"),),
    ).write_to(folder=folder)
    observations = Observations.read_from(folder=folder)
    replace(
        observations,
        sources=tuple(
            ObservedSource(
                name=listing.source_name(repository=repository),
                read_at=None,
                problem="refused",
            )
            for listing, repository in (
                (RepositoryListing.PULL_REQUESTS, BAKERY),
                (RepositoryListing.ISSUES, BAKERY),
                (RepositoryListing.ISSUES, GARDEN),
            )
        ),
    ).write_to(folder=folder)
    rewrite_list(morning=morning)

    [startup] = [
        line
        for line in lines_of(morning.day_with_answers.list_reasons)
        if line.startswith("Startup.")
    ]
    assert startup.endswith("Issues listed first: 0. Repositories not read: 2.")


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
        ("Startup.", "It moves no task yet. Nothing known to help is ready."),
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
