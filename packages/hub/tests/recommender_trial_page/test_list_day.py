"""
Tests for what the page says when the list it shows is not today's.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from playwright.sync_api import Locator, expect

from .fake_database import Collection, FakeDatabase
from .trial_page import PageScript, TrialPage

YESTERDAY = "This is yesterday's list."
"""
What the page says of the list of the day before.
"""

NOT_READY = "Today's is not ready yet."
"""
What it adds when it knows that there is no newer one.
"""


def make_list_of(database: FakeDatabase, *, days_ago: int) -> str:
    """
    Date the sample list and its entries *days_ago*.

    :return: The day.
    """
    day = (date.today() - timedelta(days=days_ago)).isoformat()
    listed = database.the_list()
    for entry in database.documents(collection=Collection.RECOMMENDATIONS).values():
        if entry["day"] == listed["day"]:
            entry["day"] = day
    listed["day"] = day
    return day


def line(page: TrialPage) -> Locator:
    """
    :return: The line about the list's day.
    """
    return page.page.locator("#list-day")


@pytest.mark.parametrize("hours", [2, 27])
def test_yesterdays_list_says_so_from_the_first_look(trial_page: TrialPage, hours: int):
    """
    The day decides, not how many hours ago the list was made, and it is no warning.
    """
    trial_page.database.answer_everything_from(
        other=FakeDatabase.with_samples(age=timedelta(hours=hours))
    )
    make_list_of(trial_page.database, days_ago=1)
    trial_page.load()

    expect(line(trial_page)).to_have_text(f"{YESTERDAY} {NOT_READY}")
    expect(line(trial_page)).to_be_in_viewport(ratio=1)
    expect(trial_page.page.locator("#notice")).to_be_hidden()
    ink = trial_page.titles().first.evaluate(PageScript.LETTER_COLOR.source)
    assert line(trial_page).evaluate(PageScript.LETTER_COLOR.source) == ink


def test_todays_list_says_nothing_about_its_day(trial_page: TrialPage):
    """
    Nothing is wrong, so there is nothing to read.
    """
    make_list_of(trial_page.database, days_ago=0)
    trial_page.load()
    expect(trial_page.titles()).to_have_count(3)

    expect(line(trial_page)).to_be_hidden()


def test_an_older_list_names_its_day(trial_page: TrialPage):
    """
    What it says may no longer be true.
    """
    day = date.fromisoformat(make_list_of(trial_page.database, days_ago=4))
    trial_page.load()

    expect(line(trial_page)).to_have_text(
        f"This is the list of {day.day} {day:%B}. {NOT_READY}"
        " Some of it may no longer be true."
    )


def test_a_page_left_open_overnight_says_so_when_it_is_looked_at(trial_page: TrialPage):
    """
    No new list has to arrive for it.
    """
    make_list_of(trial_page.database, days_ago=0)
    trial_page.load()
    expect(line(trial_page)).to_be_hidden()

    trial_page.pass_time(milliseconds=24 * 3_600_000)
    trial_page.run(script=PageScript.LOOK_AGAIN)

    expect(line(trial_page)).to_have_text(f"{YESTERDAY} {NOT_READY}")


def test_a_copy_of_an_earlier_visit_claims_nothing_about_todays_list(
    trial_page: TrialPage,
):
    """
    Only the database itself knows whether there is a newer one.
    """
    make_list_of(trial_page.database, days_ago=1)
    trial_page.database.cached_collections = trial_page.database.collections
    trial_page.load()

    expect(line(trial_page)).to_have_text(YESTERDAY)


def test_a_list_being_written_is_not_called_missing(trial_page: TrialPage):
    """
    Yesterday's stays on the page until every new entry has arrived.
    """
    make_list_of(trial_page.database, days_ago=1)
    trial_page.load()

    trial_page.database.the_list()["day"] = date.today().isoformat()
    trial_page.deliver_changes()

    expect(line(trial_page)).to_have_text(YESTERDAY)
