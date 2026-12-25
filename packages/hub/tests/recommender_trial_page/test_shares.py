"""
Tests for this week's shares: one sentence for each area, its bar and the number that
the limits use.
"""

from __future__ import annotations

from typing import Any

import pytest
from playwright.sync_api import Locator, expect

from .trial_page import PageScript, TrialPage


def load_shares(page: TrialPage, *shares: dict[str, Any], **listed: Any) -> Locator:
    """
    Load *page* with *shares*, or its samples' where none are given, and unfold them.

    :param listed: Further fields of the day's list.
    :return: The rows of the shares.
    """
    if shares:
        listed["shares"] = [{"area": "phd"} | share for share in shares]
    page.database.the_list().update(listed)
    page.load_unfolded()
    return page.page.locator("#share-entries > li")


# %% one sentence


def test_every_share_is_one_sentence(daily_page: TrialPage):
    """
    What is planned is never told as reached, and nothing needs its colour.
    """
    shares = load_shares(daily_page)

    expect(shares).to_have_text(
        [
            "PhD5 points done, 3 more planned, 4 short of the minimum of 9.",
            "Research software2 points done, 1 more planned.",
            "Your own tools4 points done, 3 more planned, 1.5 over the maximum of 5.5"
            " once the plan is done.",
        ]
    )


@pytest.mark.parametrize(
    ("share", "words"),
    [
        (
            {"done": 9, "planned": 0, "least": 9},
            "9 points done, nothing more planned, minimum of 9 reached.",
        ),
        (
            {"done": 0, "planned": 12, "least": 10},
            "0 points done, 12 more planned, 10 short of the minimum of 10, which the"
            " plan covers.",
        ),
        ({"done": 8, "planned": 1, "least": 9}, "1 short of the minimum of 9, which"),
        ({"done": 5, "planned": 0, "least": 9}, "4 short of the minimum of 9."),
        (
            {"done": 5, "least": 9},
            "5 points done, what is still planned is not known, 4 short of the"
            " minimum of 9.",
        ),
        ({"done": 1, "planned": 0, "most": 5}, "within the maximum of 5 so far."),
        ({"done": 7, "planned": 1, "most": 5}, "2 over the maximum of 5."),
        ({"done": 4, "most": 5}, "is not known, the maximum is 5."),
        (
            {"planned": 2, "least": 9},
            "How much is done is not known, 2 more planned, the minimum is 9.",
        ),
        (
            {"done": 3, "planned": 1, "least": 2, "most": 5},
            "3 points done, 1 more planned, minimum of 2 reached, within the maximum"
            " of 5 so far.",
        ),
    ],
)
def test_a_share_is_held_against_its_limits(
    daily_page: TrialPage, share: dict[str, Any], words: str
):
    """
    What is not known is said to be so and compared with nothing.
    """
    expect(load_shares(daily_page, share)).to_contain_text(words)


@pytest.mark.parametrize(
    ("share", "words"),
    [
        (
            {"done": 7.96, "planned": 1, "least": 8},
            "8 points done, 1 more planned, minimum of 8 reached.",
        ),
        (
            {"done": 7.94, "planned": 0, "least": 8},
            "7.9 points done, nothing more planned, 0.1 short of the minimum of 8.",
        ),
        (
            {"done": 4.84, "planned": 0, "most": 4.8},
            "4.8 points done, nothing more planned, exactly at the maximum of 4.8.",
        ),
        (
            {"done": 0.1 + 0.2, "planned": 0, "most": 0.3},
            "0.3 points done, nothing more planned, exactly at the maximum of 0.3.",
        ),
        (
            {"done": 5, "planned": 0, "most": 5},
            "5 points done, nothing more planned, exactly at the maximum of 5.",
        ),
        (
            {"done": 5, "most": 5},
            "5 points done, what is still planned is not known, exactly at the maximum"
            " of 5.",
        ),
        (
            {"done": 3, "planned": 2.04, "most": 5},
            "3 points done, 2 more planned, exactly at the maximum of 5 once the plan"
            " is done.",
        ),
        (
            {"done": 4.86, "planned": 0, "most": 4.8},
            "4.9 points done, nothing more planned, 0.1 over the maximum of 4.8.",
        ),
        (
            {"done": 2, "planned": 0.04},
            "2 points done, less than 0.1 more planned.",
        ),
        (
            {"done": 0.04, "planned": 1, "least": 0.3},
            "less than 0.1 points done, 1 more planned, 0.3 short of the minimum of 0.3",
        ),
    ],
)
def test_a_share_near_its_limit_never_contradicts_itself(
    daily_page: TrialPage, share: dict[str, Any], words: str
):
    """
    The numbers are compared as they are shown, so nothing is "0 over" or "0 short".
    """
    share_row = load_shares(daily_page, share)

    expect(share_row).to_contain_text(words, ignore_case=True)


# %% two numbers


def test_a_share_tells_the_readers_time_apart_from_all_finished_work(
    linked_page: TrialPage,
):
    """
    The number that the limits use comes first, and an unknown one is never a zero.
    """
    shares = load_shares(linked_page)

    expect(shares.nth(1)).to_contain_text(
        "2 points in your own time (14 counting all finished work), 1 more planned"
    )
    expect(shares.nth(2)).to_contain_text(
        "How much of your own time is not known (1 counting all finished work)"
    )


@pytest.mark.parametrize(
    ("share_counts", "limits", "words"),
    [
        (
            "my_time",
            "The limits, minimum and maximum, use your own time.",
            "2 points in your own time (14 counting all finished work), 1 more planned,"
            " within the maximum of 5.5 so far.",
        ),
        (
            "landed_work",
            "The limits, minimum and maximum, use all finished work, also by sessions.",
            "14 points of all finished work (2 in your own time), 1 more planned, 8.5"
            " over the maximum of 5.5.",
        ),
    ],
)
def test_the_limits_use_the_number_the_list_names(
    linked_page: TrialPage, share_counts: str, limits: str, words: str
):
    """
    The page names it, and says that the reader's own time is a low estimate.
    """
    shares = load_shares(linked_page, share_counts=share_counts)

    explained = linked_page.page.locator("#share-counts")
    expect(explained).to_contain_text(limits)
    expect(explained).to_contain_text("Your own time is a low estimate")
    expect(shares.nth(1)).to_contain_text(words)


def test_two_numbers_without_a_choice_say_that_it_is_missing(linked_page: TrialPage):
    """
    The page does not guess which of them counts.
    """
    shares = load_shares(linked_page, share_counts=None)

    expect(linked_page.page.locator("#share-counts")).to_contain_text(
        "Nothing says which of the two numbers the limits use."
    )
    expect(shares.nth(1)).to_contain_text(
        "2 points in your own time (14 counting all finished work), 1 more planned,"
        " the maximum is 5.5."
    )


def test_shares_of_an_older_list_have_one_number(daily_page: TrialPage):
    """
    Nothing is said of a second one.
    """
    shares = load_shares(daily_page)

    expect(shares).to_have_count(3)
    expect(daily_page.page.locator("#share-counts")).to_be_hidden()
    expect(daily_page.page.locator("#shares")).not_to_contain_text("your own time")


@pytest.mark.parametrize(
    ("share", "words"),
    [
        ({"my_time": 3, "noted": 2}, "3 points in your own time, 2 of them noted by"),
        ({"my_time": 3, "noted": 0.04}, "3 points in your own time, nothing more"),
        ({"my_time": None, "noted": 2}, "How much of your own time is not known,"),
    ],
)
def test_what_the_reader_noted_is_part_of_what_is_known(
    daily_page: TrialPage, share: dict[str, Any], words: str
):
    """
    A part of an unknown number, or one too small to show, is left out.
    """
    share |= {"planned": 0}

    expect(load_shares(daily_page, share, share_counts="my_time")).to_contain_text(
        words
    )


# %% the bar


@pytest.mark.parametrize(
    ("share", "bar"),
    [
        (
            {"done": 4, "planned": 3, "least": 2, "most": 10},
            {"planned": 70, "done": 40, "least": 20, "most": 100},
        ),
        ({"done": 5, "most": 10}, {"done": 50, "most": 100}),
        ({"planned": 5, "least": 10}, {"planned": 50, "least": 100}),
        ({"least": 10, "most": 20}, {"least": 50, "most": 100}),
    ],
)
def test_the_bar_draws_each_amount_at_its_place(
    daily_page: TrialPage, share: dict[str, Any], bar: dict[str, int]
):
    """
    Each part in percent of the largest amount; what is not known is not drawn.
    """
    meter = load_shares(daily_page, share).locator(".meter")

    assert meter.evaluate(PageScript.METER_PARTS.source) == pytest.approx(bar, abs=1)
