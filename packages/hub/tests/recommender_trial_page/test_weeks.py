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
        ["PhD", "Research software", "Own tools", "What a week holds"]
    )


def test_a_bar_reads_out_its_areas(daily_page: TrialPage):
    """
    What the picture shows by colour is there for a reader who sees none.
    """
    bars = open_weeks(daily_page).locator(".stack")

    expect(bars.first).to_have_attribute(
        "aria-label", "PhD 9, Research software 2, Own tools 5"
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
            "Week of 3 March: 16 of 16 points. PhD 9, Research software 2, Own tools 5.",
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
    expect(goals.first).to_contain_text("PhD · due 9 May · tight")
    expect(goals.first).to_contain_text(
        "Start by 19 March. 24 points are open, 8 of them are ready to start."
    )
    expect(goals.first).to_contain_text(first["note"])
    expect(goals.nth(1)).to_contain_text("fits")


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
