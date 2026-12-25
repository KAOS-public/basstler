"""
Tests for what the daily page's first part says around the list: what an entry is for,
this week's shares and from when the facts are.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from .fake_database import Collection, Document, FakeDatabase, Refusal
from .trial_page import PagePart, TrialPage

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
    daily_page.load_unfolded()

    expect(daily_page.page.locator("#recommendations .goal:visible")).to_have_text(
        [
            "Goal: The soup book, due 9 May, 66 days left, enough time only if you go faster",
            "Goal: The spring fair, due 5 March, 1 day left, not enough time",
        ]
    )


@pytest.mark.parametrize(
    ("days_left", "words"),
    [
        (0, "today"),
        (-1, "1 day late"),
        (-12, "12 days late"),
        (None, "9 May, enough time only if you go faster"),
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


# %% what was noticed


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


def test_a_source_that_was_not_read_is_named_below_the_list(daily_page: TrialPage):
    """
    The page says from when its facts are, and leaves out the sources that were read.
    """
    daily_page.load()

    expect(daily_page.page.locator("#sources-missing")).to_have_text(
        "Not read this time: The kitchen diary (facts from 1 March),"
        " The shopping lists (never read)."
    )


def test_many_sources_that_were_not_read_are_counted_below_the_list(
    daily_page: TrialPage,
):
    """
    Their names stand where the facts come from.
    """
    names = ["The cellar", "The attic", "The shed", "The garden"]
    listed = daily_page.database.the_list()
    listed["sources"] = [{"name": name, "read_at": None} for name in names]
    daily_page.load()

    expect(daily_page.page.locator("#sources-missing")).to_have_text(
        "Not read this time: 4 of the 4 sources, named under \u201cThis week\u201d."
    )
    expect(daily_page.page.locator("#source-entries li b")).to_have_text(names)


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

    expect(daily_page.page.locator("#list-day")).to_have_text(words)


def test_every_source_says_when_it_was_read(daily_page: TrialPage):
    """
    The reasons are folded away with it.
    """
    daily_page.load_unfolded()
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
    ("shown", "words", "question_count"),
    [
        (0, "There is nothing on the list today.", 2),
        (None, "There is no list yet.", 0),
    ],
)
def test_a_day_without_entries_says_what_there_is_to_do(
    daily_page: TrialPage, shown: int | None, words: str, question_count: int
):
    """
    The questions of an empty list's day are asked; without a list there is no day.
    """
    entries = daily_page.database.documents(collection=Collection.RECOMMENDATIONS)
    entries.clear()
    daily_page.database.the_list()["shown"] = shown
    if shown is None:
        daily_page.database.documents(collection=Collection.TODAY).clear()
    daily_page.load()

    expect(daily_page.page.locator("#list-empty")).to_contain_text(words)
    expect(daily_page.page.locator("#questions li")).to_have_count(question_count)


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
