"""
Tests for reviewing an entry's open pull request: the button, what it unfolds and the
commands it copies.
"""

from __future__ import annotations

from typing import Any

import pytest
from playwright.sync_api import Locator, expect

from basstler.github.repository import PullRequestReference
from basstler.plan_site.review_command import (
    PullRequestReview,
    ReviewCopyButton,
    ReviewProgram,
)

from .fake_database import TEST_FILES, Collection, Document
from .trial_page import PageScript, TrialPage

# %% the entry's pull request

ADDRESS = "https://github.com/pantry-tools/label-maker/pull/7"
"""
The page of an invented pull request.
"""

OTHER_ADDRESS = "https://github.com/pantry-tools/label-maker/pull/8"
"""
The page of another one.
"""

REVIEW = PullRequestReview(pull_request=PullRequestReference.from_url(url=ADDRESS))
"""
What the plan site offers for the pull request.
"""


def pull_request_link(**fields: Any) -> Document:
    """
    :return: A link to the open pull request, with *fields* in place of its own.
    """
    return {
        "kind": "pull_request",
        "title": "Print labels that survive steam",
        "url": ADDRESS,
        "state": "open",
    } | fields


def content_of(page: TrialPage) -> Document:
    """
    :return: The stored content of the first entry.
    """
    return page.database.documents(collection=Collection.RECOMMENDATIONS)["rec-a"]


def entry(page: TrialPage) -> Locator:
    """
    :return: The first entry of the list.
    """
    return page.page.locator("#recommendations > li").first


def review_button(holder: Locator) -> Locator:
    """
    :return: The button offering the review.
    """
    return holder.get_by_role("button", name=PullRequestReview.label, exact=True)


def open_review(page: TrialPage) -> None:
    """
    Unfold what the first entry's review button offers.
    """
    page.wait_out_second_tap()
    review_button(entry(page)).click()
    page.wait_out_second_tap()


def copy_button(page: TrialPage, *, button: ReviewCopyButton) -> Locator:
    """
    :return: The first entry's button that is like the plan site's *button*.
    """
    return entry(page).get_by_title(button.explanation, exact=True)


def box(page: TrialPage, *, label: str) -> Locator:
    """
    :return: One of the first entry's tick boxes.
    """
    return entry(page).get_by_role("checkbox", name=label, exact=True)


def load_with(page: TrialPage, *links: Document) -> TrialPage:
    """
    :return: The page, loaded with *links* on its first entry, recording copies.
    """
    content_of(page)["links"] = list(links)
    page.page.add_init_script(path=TEST_FILES / "record_copies.js")
    return page.load()


# %% the button


@pytest.mark.parametrize("state", ["open", "open, a draft"])
def test_an_entry_with_an_open_pull_request_offers_a_review(
    trial_page: TrialPage, state: str
):
    """
    It is seen without unfolding anything, folded and marked by an arrow.
    """
    load_with(trial_page, pull_request_link(state=state))
    button = review_button(entry(trial_page))

    expect(button).to_be_visible()
    expect(button).to_have_attribute("aria-expanded", "false")
    expect(button).to_have_text("Review ▾")
    expect(button.locator("[aria-hidden=true]")).to_have_text("▾")
    expect(copy_button(trial_page, button=REVIEW.copy_buttons[0])).to_be_hidden()


def test_pressing_it_unfolds_and_folds_the_choices(trial_page: TrialPage):
    """
    Both boxes are ticked at first, and each button says where its command goes.
    """
    load_with(trial_page, pull_request_link())
    button = review_button(entry(trial_page))

    open_review(trial_page)

    expect(button).to_have_attribute("aria-expanded", "true")
    expect(button).to_have_text("Review ▴")
    for label in ["With values", "With agents"]:
        expect(box(trial_page, label=label)).to_be_checked()
    for offered in REVIEW.copy_buttons:
        expect(copy_button(trial_page, button=offered)).to_have_text(offered.label)
        expect(copy_button(trial_page, button=offered)).to_be_visible()
    expect(entry(trial_page).get_by_title("Uses your Claude usage")).to_be_visible()
    expect(
        entry(trial_page).get_by_title(
            "Runs the pull request's tests on the computer that builds the page"
        )
    ).to_be_visible()

    open_review(trial_page)

    expect(button).to_have_attribute("aria-expanded", "false")
    expect(copy_button(trial_page, button=REVIEW.copy_buttons[0])).to_be_hidden()


@pytest.mark.parametrize("with_values", [True, False], ids=["values", "no values"])
@pytest.mark.parametrize("with_agents", [True, False], ids=["agents", "no agents"])
@pytest.mark.parametrize(
    ("place", "program"),
    tuple(enumerate([ReviewProgram.SESSION, ReviewProgram.TERMINAL])),
)
def test_each_button_copies_the_command_of_the_ticked_boxes(
    trial_page: TrialPage,
    place: int,
    program: ReviewProgram,
    with_values: bool,
    with_agents: bool,
):
    """
    The command is the one the plan site copies.
    """
    load_with(trial_page, pull_request_link())
    open_review(trial_page)
    box(trial_page, label="With values").set_checked(with_values)
    box(trial_page, label="With agents").set_checked(with_agents)
    button = copy_button(trial_page, button=REVIEW.copy_buttons[place])

    button.click()

    expect(button).to_have_text("Copied")
    assert trial_page.page.evaluate("window.copied") == REVIEW.command(
        program=program, with_values=with_values, with_agents=with_agents
    )


def test_a_refused_copy_selects_the_command(trial_page: TrialPage):
    """
    The reader copies it by hand, as with every other command.
    """
    content_of(trial_page)["links"] = [pull_request_link()]
    trial_page.page.add_init_script(path=TEST_FILES / "refuse_copies.js")
    trial_page.load()
    open_review(trial_page)
    offered = REVIEW.copy_buttons[0]

    copy_button(trial_page, button=offered).click()

    expect(entry(trial_page).get_by_text(offered.commands[1][1])).to_be_visible()
    assert (
        trial_page.page.evaluate("getSelection().toString()") == offered.commands[1][1]
    )


def test_the_first_open_pull_request_is_the_one_reviewed(trial_page: TrialPage):
    """
    A merged one before it and an open one after it are passed over.
    """
    load_with(
        trial_page,
        pull_request_link(url=OTHER_ADDRESS, state="merged"),
        pull_request_link(),
        pull_request_link(url=OTHER_ADDRESS),
    )
    open_review(trial_page)

    copy_button(trial_page, button=REVIEW.copy_buttons[0]).click()

    assert (
        trial_page.page.evaluate("window.copied")
        == REVIEW.copy_buttons[0].commands[1][1]
    )


def test_the_choices_stay_as_left_when_the_entry_is_drawn_again(trial_page: TrialPage):
    """
    News of the same entry folds nothing and ticks nothing.
    """
    load_with(trial_page, pull_request_link())
    open_review(trial_page)
    box(trial_page, label="With values").uncheck()
    content_of(trial_page)["title"] = "Label every jar"

    trial_page.deliver_changes()

    expect(entry(trial_page)).to_contain_text("Label every jar")
    expect(review_button(entry(trial_page))).to_have_attribute("aria-expanded", "true")
    expect(box(trial_page, label="With values")).not_to_be_checked()
    expect(box(trial_page, label="With agents")).to_be_checked()


# %% how to start


@pytest.mark.parametrize(
    ("command", "shown"),
    [
        ("/review-page pantry-tools/label-maker#7", False),
        ("/review-page pantry-tools/label-maker#7 --values", False),
        ("print-labels --shelf top", True),
        ("review-page pantry-tools/label-maker#7 --serve", True),
    ],
)
def test_how_to_start_repeats_no_review_command(
    trial_page: TrialPage, command: str, shown: bool
):
    """
    The button is the one place offering it.
    """
    content_of(trial_page)["start"] = {"command": command}
    load_with(trial_page, pull_request_link())
    trial_page.unfold()

    expect(
        entry(trial_page).locator(".command code").filter(has_text=command)
    ).to_have_count(int(shown))


def test_without_the_button_how_to_start_keeps_the_review_command(
    trial_page: TrialPage,
):
    """
    Nothing else offers it then.
    """
    command = REVIEW.copy_buttons[0].commands[1][1]
    content_of(trial_page)["start"] = {"command": command}
    load_with(trial_page, pull_request_link(state="merged"))
    trial_page.unfold()

    expect(entry(trial_page).locator(".command code")).to_have_text(command)


# %% no button


@pytest.mark.parametrize(
    "link",
    [
        pull_request_link(state="merged"),
        pull_request_link(state="closed"),
        pull_request_link(state="reopened later"),
        pull_request_link(state=None),
        pull_request_link(kind="issue"),
        pull_request_link(url="http://github.com/pantry-tools/label-maker/pull/7"),
        pull_request_link(url="https://example.org/pantry-tools/label-maker/pull/7"),
        pull_request_link(url="https://github.com/pantry-tools/label-maker/issues/7"),
        pull_request_link(url=f"{ADDRESS}/files"),
        pull_request_link(url="https://github.com/pantry tools/x;ls/pull/7"),
    ],
    ids=lambda link: f"{link['kind']} {link['state']} {link['url']}",
)
def test_anything_but_an_open_pull_request_has_no_button(
    trial_page: TrialPage, link: Document
):
    """
    Only an address of the form of a pull request's page names a command.
    """
    load_with(trial_page, link)

    expect(review_button(entry(trial_page))).to_have_count(0)


def test_the_button_is_large_enough_to_tap(trial_page: TrialPage):
    """
    So are what it unfolds.
    """
    load_with(trial_page, pull_request_link())
    open_review(trial_page)

    assert trial_page.run(script=PageScript.TARGETS_TOO_SMALL) == []
