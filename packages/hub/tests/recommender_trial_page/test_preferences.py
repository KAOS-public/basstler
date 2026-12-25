"""
Tests for how long a preference counts and what the page says when a limit holds it
back.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from playwright.sync_api import Locator, expect

from .fake_database import Collection
from .trial_page import PagePart, TrialPage

UNTIL_CHANGED = "Until I change it"
"""
The choice that gives a preference no end.
"""

UNTIL_DAY = "Until a day I choose"
"""
The choice that gives it one.
"""


def open_you(page: TrialPage) -> None:
    """
    Load the page and open the part the preferences are in.
    """
    page.load()
    page.open_part(part=PagePart.YOU)


def save(page: TrialPage) -> None:
    """
    Tap the button that adds the preference.
    """
    page.page.locator("#preference-save").click()


def row(page: TrialPage, *, text: str) -> Locator:
    """
    :return: The row of the preference of this *text* that still counts.
    """
    return page.page.locator("#preference-entries > li").filter(has_text=text)


# %% how long it counts


def test_a_preference_counts_until_changed_unless_told_otherwise(trial_page: TrialPage):
    """
    No day is asked for and none is stored.
    """
    open_you(trial_page)
    expect(trial_page.page.get_by_role("button", name=UNTIL_CHANGED)).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(trial_page.page.locator("#preference-until")).to_be_hidden()

    trial_page.page.locator("#preference-text").fill("quiet kitchens")
    save(trial_page)
    trial_page.wait_for_writes(count=1)

    assert trial_page.database.only_document(collection=Collection.PREFERENCES) == {
        "text": "quiet kitchens",
        "direction": "more",
    }
    expect(row(trial_page, text="quiet kitchens")).to_contain_text(
        "until you change it"
    )


def test_a_preference_can_end_on_a_chosen_day(trial_page: TrialPage):
    """
    The next preference starts without an end again.
    """
    last_day = (date.today() + timedelta(weeks=1)).isoformat()
    open_you(trial_page)
    trial_page.page.locator("#preference-text").fill("quiet kitchens")
    trial_page.page.get_by_role("button", name=UNTIL_DAY).click()
    trial_page.page.locator("#preference-until").fill(last_day)
    save(trial_page)
    trial_page.wait_for_writes(count=1)

    stored = trial_page.database.only_document(collection=Collection.PREFERENCES)
    assert stored["until"] == last_day
    expect(trial_page.page.locator("#preference-until")).to_be_hidden()


def test_a_day_that_was_dropped_again_ends_nothing(trial_page: TrialPage):
    """
    Changing one's mind after typing a day leaves a preference without an end.
    """
    open_you(trial_page)
    trial_page.page.locator("#preference-text").fill("quiet kitchens")
    trial_page.page.get_by_role("button", name=UNTIL_DAY).click()
    last_day = (date.today() + timedelta(weeks=1)).isoformat()
    trial_page.page.locator("#preference-until").fill(last_day)
    trial_page.page.get_by_role("button", name="Until I change it").click()
    save(trial_page)
    trial_page.wait_for_writes(count=1)

    stored = trial_page.database.only_document(collection=Collection.PREFERENCES)
    assert "until" not in stored


@pytest.mark.parametrize("day", ["", "2020-01-01"], ids=["none", "past"])
def test_a_chosen_end_needs_a_day_to_come(trial_page: TrialPage, day: str):
    """
    Without one nothing is saved, and the text stays.
    """
    open_you(trial_page)
    trial_page.page.locator("#preference-text").fill("quiet kitchens")
    trial_page.page.get_by_role("button", name=UNTIL_DAY).click()
    trial_page.page.locator("#preference-until").fill(day)
    save(trial_page)

    expect(trial_page.page.locator("#preference-hint")).to_have_text(
        "Choose a day from today on."
    )
    assert trial_page.database.write_count == 0
    expect(trial_page.page.locator("#preference-text")).to_have_value("quiet kitchens")


@pytest.mark.parametrize("text", ["Tools that save time", "Soup before cake"])
def test_an_old_preference_without_an_end_still_counts(
    linked_page: TrialPage, text: str
):
    """
    An empty day and a missing one both mean that it has no end.
    """
    open_you(linked_page)

    expect(row(linked_page, text=text)).to_contain_text("until you change it")


# %% held back by a limit


def test_a_preference_held_back_says_so_and_leads_to_the_limit(linked_page: TrialPage):
    """
    Only the one that is held back says it.
    """
    open_you(linked_page)
    held = row(linked_page, text="Tools that save time")
    (reason,) = linked_page.database.the_list()["preferences_held_back"]
    expect(held).to_contain_text(f"A limit holds this back: {reason['text']}")
    free = row(linked_page, text="Soup before cake")
    expect(free).not_to_contain_text("A limit holds this back")

    held.get_by_role("button", name="Change the limit").click()

    limit = linked_page.page.get_by_role("heading", name="The most for your own tools")
    expect(limit).to_be_focused()
    expect(limit).to_be_in_viewport()


def test_a_limit_that_is_no_setting_is_only_named(linked_page: TrialPage):
    """
    No button leads nowhere.
    """
    settings = linked_page.database.documents(collection=Collection.SETTINGS)
    del settings["tools_most_share"]
    open_you(linked_page)

    held = row(linked_page, text="Tools that save time")
    expect(held).to_contain_text("A limit holds this back")
    expect(held.get_by_role("button", name="Change the limit")).to_have_count(0)
