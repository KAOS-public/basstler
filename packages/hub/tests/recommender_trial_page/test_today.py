"""
Tests for what the daily page's first part says around the list: what an entry is for,
this week's shares and from when the facts are.
"""

from __future__ import annotations

from typing import Any

import pytest
from playwright.sync_api import expect

from .fake_database import Collection, Document, FakeDatabase, Refusal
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
            "1. Build · Your own tools · about an hour",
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
            "Goal: The soup book, due 9 May, 66 days left, just enough time",
            "Goal: The spring fair, due 5 March, 1 day left, not enough time",
        ]
    )


@pytest.mark.parametrize(
    ("days_left", "words"),
    [
        (0, "today"),
        (-1, "1 day late"),
        (-12, "12 days late"),
        (None, "9 May, just enough time"),
    ],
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
    What is planned is never told as reached, and nothing needs its colour.
    """
    daily_page.load()

    shares = daily_page.section(name=SHARES).locator("#share-entries li")

    expect(shares).to_contain_text(
        [
            "5 points done, 3 more planned. 4 of the minimum of 9 are still to do,"
            " and 3 of them are planned.",
            "2 points done, 1 more planned.",
            "4 points done, 3 more planned. With what is planned it goes 1.5 over the"
            " maximum of 5.5.",
        ]
    )
    expect(shares).to_contain_text(["PhD", "Research software", "Your own tools"])


@pytest.mark.parametrize(
    ("share", "words"),
    [
        (
            {"done": 9, "planned": 0, "least": 9},
            "9 points done, nothing more planned. The minimum of 9 is reached.",
        ),
        (
            {"done": 0, "planned": 12, "least": 10},
            "0 points done, 12 more planned. 10 of the minimum of 10 are still to do,"
            " and all of them are planned.",
        ),
        (
            {"done": 8, "planned": 1, "least": 9},
            "1 of the minimum of 9 is still to do, and it is planned.",
        ),
        (
            {"done": 5, "planned": 0, "least": 9},
            "4 of the minimum of 9 are still to do, and none of them is planned.",
        ),
        (
            {"done": 5, "least": 9},
            "5 points done, what is still planned is not known. 4 of the minimum of 9"
            " are still to do.",
        ),
        (
            {"done": 1, "planned": 0, "most": 5},
            "It stays within the maximum of 5.",
        ),
        ({"done": 7, "planned": 1, "most": 5}, "That is 2 over the maximum of 5."),
        ({"done": 4, "most": 5}, "is not known. The maximum is 5."),
        (
            {"planned": 2, "least": 9},
            "How much is done is not known, 2 more planned. The minimum is 9.",
        ),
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


def test_a_share_tells_the_readers_time_apart_from_all_finished_work(
    linked_page: TrialPage,
):
    """
    Each number has a line of its own, and one that is not known is never a zero.
    """
    linked_page.load()
    rows = linked_page.page.locator("#share-entries > li")

    tools = rows.filter(has_text="Your own tools").locator("p")
    expect(tools.nth(0)).to_have_text("Your own time: 2 points (the limits use this)")
    expect(tools.nth(1)).to_have_text("All finished work, also by sessions: 14 points")
    side = rows.filter(has_text="Side").locator("p")
    expect(side.nth(0)).to_have_text("Your own time: not known (the limits use this)")


@pytest.mark.parametrize(
    ("share_counts", "limits", "result"),
    [
        (
            "my_time",
            "The limits, minimum and maximum, use your own time.",
            "It stays within the maximum of 5.5.",
        ),
        (
            "landed_work",
            "The limits, minimum and maximum, use all finished work, also by sessions.",
            "That is 8.5 over the maximum of 5.5.",
        ),
    ],
)
def test_the_limits_use_the_number_the_list_names(
    linked_page: TrialPage, share_counts: str, limits: str, result: str
):
    """
    The page names it, and says that the reader's own time is a low estimate.
    """
    linked_page.database.the_list()["share_counts"] = share_counts
    linked_page.load()

    words = linked_page.page.locator("#share-counts")
    expect(words).to_contain_text(limits)
    expect(words).to_contain_text("Your own time is a low estimate")
    tools = linked_page.page.locator("#share-entries > li").nth(1)
    expect(tools).to_contain_text(result)


def test_two_numbers_without_a_choice_say_that_it_is_missing(linked_page: TrialPage):
    """
    The page does not guess which of them counts.
    """
    del linked_page.database.the_list()["share_counts"]
    linked_page.load()

    expect(linked_page.page.locator("#share-counts")).to_contain_text(
        "Nothing says which of the two numbers the limits use."
    )


def test_shares_of_an_older_list_have_one_number(daily_page: TrialPage):
    """
    Nothing is said of a second one.
    """
    daily_page.load()

    expect(daily_page.page.locator("#share-entries > li")).to_have_count(3)
    expect(daily_page.page.locator("#share-counts")).to_be_hidden()
    expect(daily_page.page.locator("#shares")).not_to_contain_text("Your own time:")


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


@pytest.mark.parametrize(
    ("source", "above", "below"),
    [
        ({"read_at": None}, "The cellar (never read)", "Never read"),
        ({}, "The cellar (never read)", "Never read"),
        (
            {"read_at": "2030-12-04T05:00:00Z"},
            "The cellar (facts from 4 December)",
            "Read 4 December",
        ),
        (
            {"read_at": "last week"},
            "The cellar (not known when it was read)",
            "Not known when it was read",
        ),
    ],
)
def test_a_source_read_never_or_long_ago_is_named_without_a_problem(
    daily_page: TrialPage, source: Document, above: str, below: str
):
    """
    Nobody has to have written down that something went wrong.
    """
    listed = daily_page.database.the_list()
    listed["madeAt"] = "2031-03-04T06:00:00Z"
    listed["sources"] = [{"name": "The cellar"} | source]
    daily_page.load()

    expect(daily_page.page.locator("#sources-missing")).to_have_text(
        f"Not read this time: {above}."
    )
    expect(daily_page.page.locator("#source-entries li p")).to_have_text(below)


@pytest.mark.parametrize(
    ("made_at", "words"),
    [
        (None, "Nothing says when this list was made, so it may be old."),
        ("this morning", "Nothing says when this list was made, so it may be old."),
        (
            "2099-01-01T00:00:00Z",
            "This list says that it was made later than now, so its age is not known.",
        ),
    ],
)
def test_a_list_of_unknown_age_says_so(
    daily_page: TrialPage, made_at: str | None, words: str
):
    """
    Not knowing how old it is must not read as new.
    """
    daily_page.database.the_list()["madeAt"] = made_at
    daily_page.load()

    expect(daily_page.page.locator("#notice")).to_have_text(words)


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


READ_TODAY = {"name": "The shelf plans", "read_at": "2031-03-04T05:00:00Z"}
"""
A source that was read for the list.
"""


@pytest.mark.parametrize(
    ("changes", "words"),
    [
        ({"total": 7}, "Nothing is wrong"),
        (
            {"total": 7, "sources": [{"name": "Plans", "read_at": None}]},
            "Not everything could be read, so something may be missing.",
        ),
        ({"total": 40}, "But 33 pieces of work are counted that had no place on it"),
        ({"total": 7, "shown": "none"}, "It does not say whether that is right."),
    ],
)
def test_an_empty_list_is_right_only_when_nothing_speaks_against_it(
    daily_page: TrialPage, changes: Document, words: str
):
    """
    Seven pieces are left out for reasons that are named.
    """
    listed = daily_page.database.the_list()
    listed |= {"shown": 0, "madeAt": "2031-03-04T06:00:00Z", "sources": [READ_TODAY]}
    listed |= changes
    daily_page.database.documents(collection=Collection.RECOMMENDATIONS).clear()
    daily_page.load()

    expect(daily_page.page.locator("#list-empty")).to_contain_text(words)
    is_right = words == "Nothing is wrong"
    expect(daily_page.page.get_by_text("Nothing is wrong")).to_have_count(int(is_right))


def test_an_empty_list_that_cannot_be_read_is_not_called_right(daily_page: TrialPage):
    """
    The notice above it says what is wrong.
    """
    daily_page.database.the_list()["shown"] = 0
    daily_page.database.documents(collection=Collection.RECOMMENDATIONS).clear()
    daily_page.load()
    daily_page.database.unreadable_collections = {
        Collection.RECOMMENDATIONS: Refusal.REVOKED
    }
    daily_page.deliver_changes()

    expect(daily_page.page.locator("#notice")).to_contain_text(
        "Some of the saved data cannot be read."
    )
    expect(daily_page.page.get_by_text("Nothing is wrong")).to_have_count(0)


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

    expect(daily_page.page.locator("#left-out-reasons li").last).to_have_text(
        "4 waiting for a goal you have not decided."
    )
    expect(daily_page.page.locator("#recommendations .facts").nth(2)).to_contain_text(
        "Write · PhD, only by the plan's label · half a day"
    )
