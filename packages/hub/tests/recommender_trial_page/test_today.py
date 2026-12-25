"""
Tests for what the daily page's first part says around the list: what an entry is for,
this week's shares and from when the facts are.
"""

from __future__ import annotations

from typing import Any

import pytest
from playwright.sync_api import expect

from .fake_database import Collection, FakeDatabase, Refusal
from .trial_page import PagePart, TrialPage

SHARES = "This week"
"""
The heading above the week's shares.
"""

# %% parts of the page


def test_the_page_opens_with_today_and_shows_one_part_at_a_time(daily_page: TrialPage):
    """
    The button of the shown part says that it is the one.
    """
    daily_page.load()
    headings = {
        PagePart.TODAY: "#need-title",
        PagePart.WEEKS: "#weeks-title",
        PagePart.YOU: "#preferences-title",
    }
    for part in [None, PagePart.WEEKS, PagePart.YOU, PagePart.TODAY]:
        if part:
            daily_page.open_part(part=part)
        shown = part or PagePart.TODAY
        expect(daily_page.page.locator("nav [aria-current=page]")).to_have_text(shown)
        for other, heading in headings.items():
            is_shown = other == shown
            expect(daily_page.page.locator(heading)).to_be_visible(visible=is_shown)


def test_a_need_can_be_noted_from_every_part(daily_page: TrialPage):
    """
    The link in the header opens the form and puts the reader in its first field.
    """
    daily_page.load()
    daily_page.open_part(part=PagePart.YOU)

    daily_page.page.locator("#to-need").click()

    expect(daily_page.page.locator("#need-problem")).to_be_focused()
    expect(daily_page.page.locator("#need-problem")).to_be_in_viewport()


def test_a_new_list_is_shown_from_every_part(daily_page: TrialPage):
    """
    The offer brings the reader to the list it is about.
    """
    daily_page.load()
    daily_page.open_part(part=PagePart.WEEKS)
    daily_page.database.make_new_list(day="2031-03-05")
    daily_page.deliver_changes()
    daily_page.wait_out_second_tap()

    daily_page.page.locator("#new-list").click()

    expect(daily_page.titles()).to_have_text(["Wash the blue teapot"])
    expect(daily_page.titles()).to_be_visible()


# %% what an entry is for


def test_an_entry_says_what_kind_of_work_it_is_and_how_long_it_takes(
    daily_page: TrialPage,
):
    """
    The minutes stand in for a missing size, and are not said twice.
    """
    daily_page.load()

    expect(daily_page.page.locator("#recommendations .facts")).to_have_text(
        [
            "1. Build · Own tools · about an hour",
            "2. Decide · Side · about 10 minutes",
            "3. Write · PhD · half a day · about 90 minutes",
        ]
    )


def test_an_entry_says_how_far_its_goal_is(daily_page: TrialPage):
    """
    An entry that serves no dated goal says nothing about one.
    """
    daily_page.load()

    expect(daily_page.page.locator("#recommendations .goal:visible")).to_have_text(
        [
            "The soup book, 9 May, 66 days, tight",
            "The spring fair, 5 March, 1 day, does not fit",
        ]
    )


@pytest.mark.parametrize(
    ("days_left", "words"),
    [(0, "today"), (-1, "1 day late"), (-12, "12 days late"), (None, "9 May, tight")],
)
def test_a_goal_whose_day_has_come_says_so(
    daily_page: TrialPage, days_left: int | None, words: str
):
    """
    Days that are not known are left out.
    """
    entries = daily_page.database.documents(collection=Collection.RECOMMENDATIONS)
    entries["rec-a"]["goal"]["days_left"] = days_left
    daily_page.load()

    expect(
        daily_page.page.locator("#recommendations .goal:visible").first
    ).to_contain_text(words)


# %% this week's shares


def test_the_weeks_shares_are_told_in_words(daily_page: TrialPage):
    """
    What is done and planned, held against the least and the most, needs no colour.
    """
    daily_page.load()

    shares = daily_page.section(name=SHARES).locator("#share-entries li")

    expect(shares).to_contain_text(
        [
            "5 points done, 3 more planned: 8 in all. 1 short of its least, 9.",
            "2 points done, 1 more planned: 3 in all.",
            "4 points done, 3 more planned: 7 in all. 1.5 over its most, 5.5.",
        ]
    )
    expect(shares).to_contain_text(["PhD", "Research software", "Own tools"])


@pytest.mark.parametrize(
    ("share", "words"),
    [
        ({"done": 9, "planned": 0, "least": 9}, "It has its least, 9."),
        ({"done": 1, "planned": 0, "most": 5}, "Within its most, 5."),
        ({"planned": 2, "least": 9}, "What is done is not known."),
    ],
)
def test_a_share_is_held_against_its_bounds(
    daily_page: TrialPage, share: dict[str, Any], words: str
):
    """
    What is not known is said to be so and compared with nothing.
    """
    daily_page.database.the_list()["shares"] = [{"area": "phd"} | share]
    daily_page.load()

    expect(daily_page.page.locator("#share-entries li")).to_contain_text(words)


def test_what_was_noticed_about_the_list_stands_with_the_shares(daily_page: TrialPage):
    """
    Each comes with what can be done about it, where there is something.
    """
    daily_page.load()
    first, second = daily_page.database.the_list()["findings"]

    expect(daily_page.page.locator("#noticed li")).to_have_text(
        [f"{first['text']} {first['fix']}", second["text"]]
    )


# %% from when the facts are


def test_a_source_that_was_not_read_is_named_above_the_list(daily_page: TrialPage):
    """
    The page says from when its facts are, and leaves out the sources that were read.
    """
    daily_page.load()

    expect(daily_page.page.locator("#sources-missing")).to_have_text(
        "Not read this time: The kitchen diary (facts from 1 March),"
        " The shopping lists (never read)."
    )


def test_every_source_says_when_it_was_read(daily_page: TrialPage):
    """
    The reasons are folded away with it.
    """
    daily_page.load()
    daily_page.page.get_by_text("Where the facts come from (3)").click()

    expect(daily_page.page.locator("#source-entries li")).to_contain_text(
        [
            "Read 4 March",
            "Last read 1 March. This time: the drawer was locked",
            "Never read. This time: nobody has found them yet",
        ]
    )


# %% days without all of it


def test_the_first_trials_documents_show_no_empty_new_parts(trial_page: TrialPage):
    """
    What the daily documents would fill stays off a page that has none of them.
    """
    trial_page.load()
    expect(trial_page.titles()).to_have_count(3)

    for absent in ["#questions", "#shares", "#sources-missing", "#to-questions"]:
        expect(trial_page.page.locator(absent)).to_be_hidden()
    expect(trial_page.page.locator("#recommendations .goal:visible")).to_have_count(0)
    trial_page.open_part(part=PagePart.WEEKS)
    expect(
        trial_page.page.get_by_text("There is no plan of the weeks yet.")
    ).to_be_visible()
    trial_page.open_part(part=PagePart.YOU)
    expect(trial_page.page.locator("#finding")).to_be_hidden()
    expect(trial_page.page.locator("#settings")).to_be_hidden()
    expect(trial_page.page.locator("#preference-save")).to_be_visible()


@pytest.mark.parametrize(
    ("shown", "words"),
    [
        (0, "There is nothing on the list today."),
        (None, "There is no list yet."),
    ],
)
def test_a_day_without_entries_says_what_there_is_to_do(
    daily_page: TrialPage, shown: int | None, words: str
):
    """
    The questions stay, also when nothing is worth recommending.
    """
    entries = daily_page.database.documents(collection=Collection.RECOMMENDATIONS)
    entries.clear()
    daily_page.database.the_list()["shown"] = shown
    if shown is None:
        daily_page.database.documents(collection=Collection.TODAY).clear()
    daily_page.load()

    expect(daily_page.page.locator("#list-empty")).to_contain_text(words)
    expect(daily_page.page.locator("#questions li")).to_have_count(2)


def test_a_new_collection_that_cannot_be_read_leaves_the_list_alone(
    daily_page: TrialPage,
):
    """
    Only the part that needs it says so.
    """
    daily_page.database.unreadable_collections = {
        Collection.WEEKS: Refusal.REVOKED,
        Collection.QUESTIONS: Refusal.REVOKED,
    }
    daily_page.load()
    expect(daily_page.titles()).to_have_count(3)

    expect(daily_page.page.locator("#notice")).to_be_hidden()
    expect(daily_page.page.locator("#questions-empty")).to_contain_text(
        "cannot be read right now"
    )
    daily_page.open_part(part=PagePart.WEEKS)
    expect(daily_page.page.locator("#weeks-empty")).to_contain_text(
        "cannot be read right now"
    )


def test_an_old_visits_copy_shows_everything_it_has(daily_page: TrialPage):
    """
    Without a connection the page shows the facts it knew last.
    """
    daily_page.database.cached_collections = (
        FakeDatabase.with_daily_samples().collections
    )
    daily_page.load()

    expect(daily_page.titles()).to_have_count(3)
    expect(daily_page.page.locator("#share-entries li")).to_have_count(3)


def test_reasons_and_areas_the_page_has_never_heard_of_are_shown(
    daily_page: TrialPage,
):
    """
    Whoever makes the list may hide work for a new reason, or say how sure an area is.
    """
    listed = daily_page.database.the_list()
    listed["hidden"] = [
        {"reason": "waiting for a goal you have not decided", "count": 4}
    ]
    entries = daily_page.database.documents(collection=Collection.RECOMMENDATIONS)
    entries["rec-c"]["area"] = "PhD, only by the plan's label"
    daily_page.load()

    expect(daily_page.page.locator("#counts")).to_contain_text(
        "4 hidden: 4 waiting for a goal you have not decided."
    )
    expect(daily_page.page.locator("#recommendations .facts").nth(2)).to_contain_text(
        "Write · PhD, only by the plan's label · half a day"
    )
