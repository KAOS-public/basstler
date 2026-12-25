"""
Tests for the daily page's picture of the coming weeks, and the same facts in words.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from playwright.sync_api import Locator, expect

from .fake_database import FakeDatabase
from .trial_page import PagePart, TrialPage


def open_weeks(page: TrialPage) -> Locator:
    """
    :return: The rows of the picture, on the loaded page's second part.
    """
    page.load()
    page.open_part(part=PagePart.WEEKS)
    return page.page.locator("#week-rows > li.week")


# %% the picture


def test_every_week_shows_what_is_planned_of_what_it_holds(daily_page: TrialPage):
    """
    A week that holds more than it should says so.
    """
    weeks = open_weeks(daily_page)

    expect(weeks.locator(".amount")).to_have_text(
        ["16 of 16", "18 of 16, too full", "7 of 8", "12 of 16", "0 of 0", "14 of 16"]
    )


def test_a_week_that_does_not_say_what_it_holds_is_never_too_full(
    daily_page: TrialPage,
):
    """
    Only what is planned is known of it, in the picture and in words.
    """
    del daily_page.database.the_week_plan()["weeks"][1]["capacity"]
    weeks = open_weeks(daily_page)

    expect(weeks.nth(1).locator(".amount")).to_have_text("18")
    expect(daily_page.page.locator("#week-words li").nth(1)).to_contain_text(
        "Week of 10 March: 18 points."
    )


def test_an_area_keeps_its_place_and_width_in_every_week(daily_page: TrialPage):
    """
    The order of the areas is the same in each week, and a point is as wide in all.
    """
    bars = open_weeks(daily_page).locator(".stack")

    expect(bars.nth(0).locator("i")).to_have_text(["9", "2", "5"])
    expect(bars.nth(1).locator("i")).to_have_text(["10", "3", "5"])
    first, second = (
        bars.nth(number).locator("i").first.bounding_box() for number in (0, 1)
    )
    assert first
    assert second
    assert first["width"] / 9 == pytest.approx(second["width"] / 10, rel=0.05)
    expect(daily_page.page.locator("#week-legend li")).to_have_text(
        ["PhD", "Research software", "Your own tools", "How much fits in the week"]
    )


def test_a_bar_reads_out_its_areas(daily_page: TrialPage):
    """
    What the picture shows by colour is there for a reader who sees none.
    """
    bars = open_weeks(daily_page).locator(".stack")

    expect(bars.first).to_have_attribute(
        "aria-label", "PhD 9, Research software 2, Your own tools 5"
    )


def test_the_goals_days_stand_in_the_weeks_they_fall_in(daily_page: TrialPage):
    """
    A day after the last week stands behind it and is called later.
    """
    open_weeks(daily_page)

    expect(daily_page.page.locator("#week-rows > li")).to_contain_text(
        [
            "3 Mar",
            "10 Mar",
            "Last day to start The spring fair: Wednesday 12 March",
            "17 Mar",
            "Last day to start The soup book: Wednesday 19 March",
            "24 Mar",
            "The spring fair is due: Friday 28 March",
            "31 Mar",
            "7 Apr",
            "Later: The soup book is due: Friday 9 May",
        ]
    )


def test_a_start_that_has_passed_is_named_as_missed(daily_page: TrialPage):
    """
    It stands at the first week, where it can still be seen.
    """
    daily_page.database.the_week_plan()["goals"][0]["startBy"] = "2020-01-01"
    open_weeks(daily_page)

    expect(daily_page.page.locator("#week-rows > li").nth(1)).to_have_text(
        "The soup book should have been started by 1 January 2020"
    )


def test_the_running_week_is_marked(daily_page: TrialPage):
    """
    The others are named by their Monday.
    """
    monday = date.today() - timedelta(days=date.today().weekday())
    daily_page.database.the_week_plan()["weeks"][0]["monday"] = monday.isoformat()
    weeks = open_weeks(daily_page)

    expect(weeks.first).to_contain_text("This week")
    expect(weeks.nth(1)).to_contain_text("10 Mar")


# %% the same facts in words


def test_the_weeks_are_told_in_words_too(daily_page: TrialPage):
    """
    Nothing is only in the picture.
    """
    open_weeks(daily_page)
    daily_page.page.get_by_text("The same weeks in words").click()

    words = daily_page.page.locator("#week-words li")

    expect(words).to_contain_text(
        [
            "Week of 3 March: 16 of 16 points. PhD 9, Research software 2,"
            " Your own tools 5.",
            "Week of 10 March: 18 of 16 points, too full.",
            "Week of 17 March",
            "Week of 24 March",
            "Week of 31 March: 0 of 0 points. Nothing is planned.",
            "Week of 7 April",
        ]
    )


def test_every_goal_says_when_it_must_start_and_what_is_left(daily_page: TrialPage):
    """
    Its open and ready points show whether it could start now.
    """
    open_weeks(daily_page)
    first, second = daily_page.database.the_week_plan()["goals"]

    goals = daily_page.page.locator("#goal-entries li")

    expect(goals).to_contain_text([first["title"], second["title"]])
    expect(goals.first).to_contain_text(
        "PhD · due 9 May · enough time only if you go faster"
    )
    expect(goals.first).to_contain_text(
        "Start by 19 March. 24 points are open, 8 of them are ready to start."
    )
    expect(goals.first).to_contain_text(first["note"])
    expect(goals.nth(1)).to_contain_text("due 28 March · enough time")


def test_a_goal_whose_last_start_is_not_known_says_so(daily_page: TrialPage):
    """
    It gets no place in the picture.
    """
    goal = daily_page.database.the_week_plan()["goals"][0]
    del goal["startBy"], goal["openPoints"]
    open_weeks(daily_page)

    expect(daily_page.page.locator("#goal-entries li").first).to_contain_text(
        "The last day to start is not known. How much is open is not known."
    )
    expect(
        daily_page.page.get_by_text("Last day to start The soup book")
    ).to_have_count(0)


def test_an_old_plan_says_how_old_it_is(daily_page: TrialPage):
    """
    It is shown all the same.
    """
    samples = FakeDatabase.with_daily_samples(age=timedelta(days=4))
    daily_page.database.answer_everything_from(other=samples)
    weeks = open_weeks(daily_page)

    expect(weeks).to_have_count(6)
    expect(daily_page.page.locator("#weeks-old")).to_have_text(
        "This plan is 4 days old. Some of it may no longer be true."
    )


# %% how fast work is finished


def test_a_goal_is_held_against_the_measured_and_the_planned_pace(
    further_page: TrialPage,
):
    """
    Without a measured pace the page never says that there is enough time.
    """
    open_weeks(further_page)
    goals = further_page.page.locator("#goal-entries > li")

    expect(goals.first).to_contain_text("due 9 May · not enough time")
    expect(goals.first).to_contain_text(
        "At the pace of your last weeks there is not enough time; at your planned pace"
        " there is enough time."
    )
    expect(goals.nth(1)).to_contain_text("due 28 March · pace not known")
    expect(goals.nth(1)).to_contain_text(
        "The pace of your last weeks is not known; at your planned pace there is"
        " enough time only if you go faster."
    )


def test_the_pace_of_each_area_stands_next_to_the_planned_one(further_page: TrialPage):
    """
    An area with too few finished weeks says that its pace is not known.
    """
    open_weeks(further_page)

    expect(further_page.page.locator("#pace-entries li")).to_have_text(
        [
            "PhD: 5 points finished in a usual week, between 2 and 9."
            " The plan counts on 8 a week.",
            "Research software: pace not known. The plan counts on 3 a week.",
            "All areas together: 11 points finished in a usual week, between 6 and 15."
            " The plan counts on 16 a week.",
        ]
    )


@pytest.mark.parametrize(
    ("made_at", "words"),
    [
        (None, "Nothing says when this plan was made, so it may be old."),
        (
            "2099-01-01T00:00:00Z",
            "This plan says that it was made later than now, so its age is not known.",
        ),
    ],
)
def test_a_plan_of_unknown_age_says_so(
    daily_page: TrialPage, made_at: str | None, words: str
):
    """
    Not knowing how old it is must not read as new.
    """
    daily_page.database.the_week_plan()["madeAt"] = made_at
    open_weeks(daily_page)

    expect(daily_page.page.locator("#weeks-old")).to_have_text(words)


def test_a_day_of_the_wrong_kind_stops_nothing(daily_page: TrialPage):
    """
    The parts after the weeks are shown all the same.
    """
    plan = daily_page.database.the_week_plan()
    plan["goals"][0] |= {"deadline": 20310509, "startBy": 5}
    plan["weeks"][1]["monday"] = 7
    open_weeks(daily_page)
    daily_page.open_part(part=PagePart.YOU)

    expect(daily_page.page.locator("#setting-entries > li")).to_have_count(2)
