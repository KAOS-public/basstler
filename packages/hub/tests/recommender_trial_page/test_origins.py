"""
Tests for what an entry says about where it comes from: the problem the reader named,
the work that waits for it, how far it is and what makes a new idea worth it.
"""

from __future__ import annotations

from playwright.sync_api import Locator, expect

from .fake_database import Collection
from .trial_page import PageScript, TrialPage

NAMED = "You named this problem in 4 reviews on 3 days, maybe in 1 more"
"""
How often the sample entry's problem was named.
"""


def entry(page: TrialPage, *, number: int = 0) -> Locator:
    """
    :return: One of the list's entries.
    """
    return page.page.locator("#recommendations > li").nth(number)


# %% the problem named in reviews


def test_an_entry_shows_in_which_reviews_its_problem_was_named(further_page: TrialPage):
    """
    One line, with the reviews behind a tap; one that is not certain says maybe.
    """
    further_page.load()
    named = further_page.database.documents(collection=Collection.RECOMMENDATIONS)[
        "rec-a"
    ]
    links = entry(further_page).locator(".origin a")
    expect(links.first).to_be_hidden()

    further_page.page.get_by_text(NAMED).click()

    expect(entry(further_page).get_by_text(named["problem"])).to_be_visible()
    expect(links).to_have_text(
        [
            "Review of 10 February",
            "Review of 10 February",
            "Review of 14 February",
            "Review of 2 March",
            "Maybe: review of 3 March",
        ]
    )
    for link, review in zip(links.all(), named["came_from"], strict=True):
        expect(link).to_have_attribute("href", review["url"])


def test_a_problem_only_maybe_named_is_no_fact(further_page: TrialPage):
    """
    The line itself says maybe.
    """
    named = further_page.database.documents(collection=Collection.RECOMMENDATIONS)[
        "rec-a"
    ]
    named["came_from"] = named["came_from"][-1:]
    further_page.load()

    expect(entry(further_page).locator(".origin summary")).to_have_text(
        "Maybe you named this problem in 1 review"
    )


def test_an_entry_without_an_origin_says_nothing_of_one(daily_page: TrialPage):
    """
    Nothing is shown that is not in the data.
    """
    daily_page.load()

    expect(daily_page.page.locator(".origin")).to_have_count(0)
    expect(daily_page.page.get_by_text("Needed first for")).to_have_count(0)
    expect(daily_page.page.get_by_text("Why this new idea")).to_have_count(0)


# %% how far it is


def test_an_entry_says_whether_it_was_begun(further_page: TrialPage):
    """
    Work that is aimed at a goal says so with its goal, not with a word of its own.
    """
    further_page.load()

    facts = further_page.page.locator("#recommendations .facts")
    expect(facts.first).to_contain_text("Build · half finished · Your own tools")
    expect(facts.nth(1)).to_contain_text("Decide · a new idea · Side")


def test_a_new_idea_says_why_it_and_no_other(further_page: TrialPage):
    """
    What nobody knows is said with it.
    """
    further_page.load()
    reasons = further_page.database.documents(collection=Collection.RECOMMENDATIONS)[
        "rec-b"
    ]["why_new"]
    entry(further_page, number=1).locator(".opener").click()
    further_page.wait_out_second_tap()
    entry(further_page, number=1).get_by_text("What it helps, how to start").click()

    for reason in reasons:
        expect(
            entry(further_page, number=1).get_by_text(reason, exact=True)
        ).to_be_visible()


def test_an_entry_names_what_waits_for_it(further_page: TrialPage):
    """
    It stands below the buttons, apart from the goal.
    """
    further_page.load_unfolded()

    expect(entry(further_page, number=2).locator(".later")).to_have_text(
        "Needed first for \u201cPrint the soup book\u201d"
    )


def test_an_entry_shows_its_first_step_without_unfolding(daily_page: TrialPage):
    """
    An entry nobody gave one says nothing about it there.
    """
    daily_page.load()

    expect(entry(daily_page).locator(".first-step")).to_have_text(
        "First step: Print the labels first."
    )
    expect(entry(daily_page).locator(".first-step")).to_be_in_viewport()
    expect(entry(daily_page, number=1).locator(".first-step")).to_be_hidden()


def test_what_to_do_now_stands_above_the_command(daily_page: TrialPage):
    """
    It takes the first step's place on the entry, whose own words stay with the command.
    """
    entries = daily_page.database.documents(collection=Collection.RECOMMENDATIONS)
    action = "Write a label for each jar and glue it on."
    entries["rec-a"]["next_action"] = action
    daily_page.load()

    first = entry(daily_page)
    expect(first.locator(".first-step")).to_have_text(f"Do now: {action}")
    expect(first.locator(".first-step")).to_be_in_viewport()
    daily_page.run(script=PageScript.UNFOLD_EVERYTHING)
    start = first.locator(".start").filter(has_text=action)
    command = first.locator(".command")
    expect(start).to_be_visible()
    assert start.bounding_box()["y"] < command.bounding_box()["y"]
    expect(
        first.get_by_text(entries["rec-a"]["start"]["text"], exact=True)
    ).to_be_visible()


# %% all the others


def test_the_header_counts_begun_work_and_ideas_without_a_reproach(
    further_page: TrialPage,
):
    """
    What the two words mean stands below the list.
    """
    further_page.load()

    expect(further_page.page.locator("#counts")).to_have_text(
        "3 on today's list, 37 more open or waiting. "
        "All your open work: 6 half finished and 25 ideas."
    )
    further_page.page.get_by_text("Why 37 more are not on it").click()
    expect(further_page.page.locator("#left-out-reasons li")).to_contain_text(
        [
            "30 had no room today.",
            "5 handed over to someone else.",
            "2 put off by you.",
            "That is a fact, not a fault.",
            "They are kept and never lost.",
        ]
    )
