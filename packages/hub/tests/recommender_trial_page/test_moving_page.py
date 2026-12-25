"""
Tests for taps while the trial page moves by itself: what went away under the finger
must not make it answer something else.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Locator, Page, expect

from .fake_database import TEST_FILES, Collection, Refusal
from .trial_page import ButtonName, PageScript, Spot, TrialPage, Viewport

RETRY_MILLISECONDS = 5_000
"""
How long the page waits before it first tries again by itself.
"""

BETWEEN_TWO_TAPS_MILLISECONDS = 200
"""
The time between the taps of a hasty reader.
"""

MOMENT_MILLISECONDS = 300
"""
Long enough for a tap to be saved.
"""


SAME_PLACE_PIXELS = 8
"""
How far a control may move and still count as standing where it was.
"""

AIMED_AT_HEIGHT = 450
"""
How far down the screen the button is that the reader aims at, in pixels.
"""


@pytest.fixture(params=[True, False], ids=["held in place", "moving"])
def is_held_in_place(request: pytest.FixtureRequest, trial_page: TrialPage) -> bool:
    """
    :return: Whether the browser scrolls along when something above the screen changes
        its height; Safari does not.
    """
    if not request.param:
        trial_page.page.on("load", stop_scrolling_along)
    return request.param


def stop_scrolling_along(page: Page) -> None:
    """
    Make the browser leave the page where it is, whatever grows above the screen.
    """
    page.add_style_tag(path=TEST_FILES / "do_not_scroll_along.css")


def fail_the_first_entry(trial_page: TrialPage) -> None:
    """
    Load the page and let its answer "I needed this today" fail once.
    """
    trial_page.load_unfolded()
    trial_page.database.write_refusal = Refusal.UNAVAILABLE
    trial_page.button(name=ButtonName.NEEDED).click()
    expect(trial_page.unsaved_bar()).to_be_visible()
    trial_page.wait_out_second_tap()
    trial_page.database.write_refusal = None


def answers_of(trial_page: TrialPage) -> list[tuple[str, str]]:
    """
    :return: The entry and the action of every stored answer.
    """
    feedback = trial_page.database.documents(collection=Collection.FEEDBACK)
    return [(answer["item"], answer["action"]) for answer in feedback.values()]


def button_of_second_entry(trial_page: TrialPage, *, name: ButtonName) -> Locator:
    """
    :return: The second entry's button called *name*.
    """
    return trial_page.page.get_by_role("button", name=name, exact=True).nth(1)


def test_a_save_that_succeeds_by_itself_does_not_redirect_a_tap(
    trial_page: TrialPage, is_held_in_place: bool
):
    """
    The line about the failure goes and the entries below move up, unless the browser
    holds them in their place: then the tap reaches what it was aimed at.
    """
    fail_the_first_entry(trial_page)
    aimed_at = button_of_second_entry(trial_page, name=ButtonName.NEEDED)
    aimed_at.evaluate(PageScript.SCROLL_TO_HEIGHT.source, AIMED_AT_HEIGHT)
    spot = trial_page.spot_of(control=aimed_at)

    trial_page.pass_time(milliseconds=RETRY_MILLISECONDS)
    expect(trial_page.unsaved_bar()).to_be_hidden()
    trial_page.tap_spot(spot=spot)
    trial_page.page.wait_for_timeout(MOMENT_MILLISECONDS)

    reached = [("rec-b", "needed")] if is_held_in_place else []
    assert answers_of(trial_page) == [("rec-a", "needed"), *reached]


@pytest.mark.parametrize("is_second_tap", [True, False])
def test_a_tap_on_try_again_never_answers_what_is_behind_the_bar(
    trial_page: TrialPage, is_second_tap: bool
):
    """
    The bar goes after the reader's first tap, or by itself just before the only one.
    """
    fail_the_first_entry(trial_page)
    spot = trial_page.spot_of(control=trial_page.button(name=ButtonName.TRY_AGAIN))
    button_of_second_entry(trial_page, name=ButtonName.NOT_NOW).evaluate(
        PageScript.SCROLL_TO_HEIGHT.source, spot.top
    )

    if is_second_tap:
        trial_page.tap_spot(spot=spot)
        trial_page.page.wait_for_timeout(BETWEEN_TWO_TAPS_MILLISECONDS)
    else:
        trial_page.pass_time(milliseconds=RETRY_MILLISECONDS)
    expect(trial_page.unsaved_bar()).to_be_hidden()
    trial_page.tap_spot(spot=spot)
    trial_page.page.wait_for_timeout(MOMENT_MILLISECONDS)

    assert answers_of(trial_page) == [("rec-a", "needed")]


def test_a_second_tap_on_try_again_does_not_wait_for_the_save(trial_page: TrialPage):
    """
    The pause starts with the first tap, whatever the bar does meanwhile.
    """
    fail_the_first_entry(trial_page)
    trial_page.button(name=ButtonName.TRY_AGAIN).click()

    trial_page.button(name=ButtonName.DONE).dispatch_event("click")
    trial_page.page.wait_for_timeout(MOMENT_MILLISECONDS)

    assert answers_of(trial_page) == [("rec-a", "needed")]


# %% changes made elsewhere


def test_an_entry_that_grows_does_not_redirect_a_tap(
    trial_page: TrialPage, is_held_in_place: bool
):
    """
    A corrected entry pushes the ones below it down, unless the browser holds them in
    their place: then the tap reaches what it was aimed at.
    """
    trial_page.load_unfolded()
    aimed_at = button_of_second_entry(trial_page, name=ButtonName.NEEDED)
    aimed_at.evaluate(PageScript.SCROLL_TO_HEIGHT.source, AIMED_AT_HEIGHT)
    spot = trial_page.spot_of(control=aimed_at)
    entry = trial_page.database.documents(collection=Collection.RECOMMENDATIONS)[
        "rec-a"
    ]
    entry["title"] = f"{entry['title']}, and the ones below it as well"

    trial_page.deliver_changes()
    trial_page.tap_spot(spot=spot)
    trial_page.page.wait_for_timeout(MOMENT_MILLISECONDS)

    assert answers_of(trial_page) == ([("rec-b", "needed")] if is_held_in_place else [])


def test_a_tap_that_does_nothing_says_so(trial_page: TrialPage):
    """
    The reader is not left believing that the answer was given.
    """
    trial_page.load()
    trial_page.database.documents(collection=Collection.RECOMMENDATIONS)["rec-a"][
        "title"
    ] = "Label jars"
    trial_page.deliver_changes()
    trial_page.button(name=ButtonName.DONE).click()

    ignored = trial_page.page.get_by_text("so your tap did nothing")
    expect(ignored).to_be_visible()
    trial_page.pass_time(milliseconds=5_000)
    expect(ignored).to_be_hidden()


def test_a_tap_counts_while_its_control_is_still_under_the_finger(
    trial_page: TrialPage,
):
    """
    It moved by less than its own height, so the tap was aimed at it before as well.
    """
    trial_page.load(viewport=Viewport.USUAL_PHONE)
    button = trial_page.button(name=ButtonName.NEEDED)
    spot = trial_page.spot_of(control=button)
    entry = trial_page.database.documents(collection=Collection.RECOMMENDATIONS)[
        "rec-a"
    ]
    entry["goal"] = {"title": "The soup book"}

    trial_page.deliver_changes()
    moved = trial_page.spot_of(control=button).top - spot.top
    trial_page.tap_spot(spot=Spot(left=spot.left, top=spot.top + moved / 2))
    trial_page.wait_for_writes(count=1)

    assert moved > SAME_PLACE_PIXELS
    assert answers_of(trial_page) == [("rec-a", "needed")]


def test_the_button_for_a_new_list_does_not_catch_a_tap_as_it_appears(
    trial_page: TrialPage,
):
    """
    It lies over the list, so a tap at that moment was aimed at the list.
    """
    trial_page.load_unfolded()
    titles = trial_page.titles().all_inner_texts()
    trial_page.page.mouse.click(1, 1)
    trial_page.database.make_new_list(day="2031-03-05")

    trial_page.deliver_changes()
    trial_page.button(name=ButtonName.NEW_LIST).click()

    assert trial_page.titles().all_inner_texts() == titles


def test_a_bar_that_changes_its_words_does_not_catch_a_tap(trial_page: TrialPage):
    """
    "Discard" gives up something else than it did when the reader aimed at it.
    """
    trial_page.load_unfolded(viewport=Viewport.DESKTOP)
    trial_page.database.write_refusal = Refusal.UNAVAILABLE
    trial_page.button(name=ButtonName.LEFT).click()
    expect(trial_page.unsaved_bar()).to_be_visible()
    trial_page.database.write_refusal = Refusal.INVALID_ARGUMENT

    trial_page.pass_time(milliseconds=RETRY_MILLISECONDS)
    expect(trial_page.button(name=ButtonName.TRY_AGAIN)).to_be_hidden()
    trial_page.button(name=ButtonName.DISCARD).click()

    expect(trial_page.unsaved_bar()).to_be_visible()
