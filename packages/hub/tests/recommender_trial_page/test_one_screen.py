"""
Tests for how little of the screen and how few taps today's part takes, also on a day
that fills everything it can show.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Locator, expect

from .fake_database import TEST_FILES, Collection
from .trial_page import ButtonName, PagePart, PageScript, TrialPage, Viewport

SPARE_PIXELS = 40
"""
What the application around the page may take of the screen.
"""

ANSWERS = [
    ButtonName.NEEDED,
    ButtonName.NOT_NOW,
    ButtonName.WRONG_PLACE,
    ButtonName.DONE,
]
"""
The buttons of an entry.
"""


def entry(page: TrialPage, *, number: int = 1) -> Locator:
    """
    :return: The entry of the list at place *number*.
    """
    return page.page.locator("#recommendations > li").nth(number - 1)


def bottom_of(element: Locator) -> float:
    """
    :return: How far below the screen's upper edge *element* ends, in pixels.
    """
    box = element.bounding_box()
    assert box
    return box["y"] + box["height"]


# %% the first screen


@pytest.mark.parametrize("viewport", [Viewport.PHONE, Viewport.USUAL_PHONE])
def test_the_first_screen_answers_what_how_long_why_and_takes_the_answer(
    full_page: TrialPage, viewport: Viewport
):
    """
    A long title, a goal, evidence, a note and unread sources leave room to spare.
    """
    full_page.load(viewport=viewport)
    first = entry(full_page)
    content = full_page.database.documents(collection=Collection.RECOMMENDATIONS)[
        "rec-a"
    ]
    lowest = viewport.value["height"] - SPARE_PIXELS

    step = first.get_by_role("link", name=f"Do now: {content['next_action']}")
    expect(step).to_have_attribute("href", content["start"]["url"])
    expect(first.locator(".facts")).to_contain_text("about 45 minutes")
    for shown in [
        first.get_by_role("heading", name=content["title"]),
        step,
        first.locator(".goal"),
        first.locator(".first-reason"),
        *(first.get_by_role("button", name=name, exact=True) for name in ANSWERS),
    ]:
        expect(shown).to_be_visible()
        assert bottom_of(shown) <= lowest


def test_with_letters_twice_as_large_the_title_and_an_answer_are_on_the_first_screen(
    full_page: TrialPage,
):
    """
    The rest of the entry follows below the buttons.
    """
    full_page.page.on(
        "load", lambda page: page.add_style_tag(path=TEST_FILES / "double_letters.css")
    )
    full_page.load(viewport=Viewport.PHONE)

    expect(entry(full_page).get_by_role("heading")).to_be_in_viewport(ratio=1)
    expect(full_page.button(name=ButtonName.NEEDED)).to_be_in_viewport(ratio=1)


@pytest.mark.parametrize("viewport", [Viewport.PHONE, Viewport.USUAL_PHONE])
def test_the_header_is_one_line(full_page: TrialPage, viewport: Viewport):
    """
    What the list says of itself stands below it, and a need can be noted from the top.
    """
    full_page.load(viewport=viewport)
    header = full_page.page.locator("header")

    expect(header).to_contain_text("What next")
    expect(header).to_contain_text("4 Mar")
    assert bottom_of(header) <= 48
    expect(full_page.page.get_by_role("link", name="Note a need")).to_be_in_viewport()
    unread = full_page.page.get_by_text("Not read this time: ")
    assert bottom_of(unread) > bottom_of(full_page.titles().last)
    full_page.page.get_by_text("Why 35 more are not on it").click()
    note = full_page.database.the_list()["note"]
    expect(full_page.page.locator("#left-out").get_by_text(note)).to_be_visible()


# %% closed entries


def test_only_the_first_entry_is_open(full_page: TrialPage):
    """
    Another one says its title, its kind, its time and one reason, and opens and closes
    with a tap on its title.
    """
    full_page.load()
    contents = full_page.database.documents(collection=Collection.RECOMMENDATIONS)
    closed = entry(full_page, number=5)
    opener = closed.get_by_role("button", name=contents["rec-e"]["title"])

    expect(entry(full_page).locator(".opener")).to_have_count(0)
    expect(closed.locator(".facts")).to_have_text(
        "5. Build · small", use_inner_text=True
    )
    expect(closed).to_contain_text(contents["rec-e"]["reasons"][0]["text"])
    expect(closed.get_by_role("button")).to_have_count(1)
    expect(closed.get_by_role("link")).to_have_count(0)
    expect(opener).to_have_attribute("aria-expanded", "false")

    opener.click()
    full_page.wait_out_second_tap()

    expect(opener).to_have_attribute("aria-expanded", "true")
    for name in ANSWERS:
        expect(closed.get_by_role("button", name=name, exact=True)).to_be_visible()
    expect(closed.get_by_role("link", name="The list is too long")).to_be_visible()
    opener.click()
    expect(closed.get_by_role("button")).to_have_count(1)


def test_a_closed_entry_says_what_was_answered(full_page: TrialPage):
    """
    After a reload it is closed, and its answer is not hidden with it.
    """
    full_page.load()
    second = entry(full_page, number=2)
    second.locator(".opener").click()
    full_page.wait_out_second_tap()
    second.get_by_role("button", name=ButtonName.NOT_NOW, exact=True).click()
    full_page.wait_for_writes(count=1)

    full_page.reload()

    expect(second).to_contain_text("You said: Not now")
    expect(second.get_by_role("button")).to_have_count(1)


def test_a_double_tap_on_a_title_opens_the_entry(full_page: TrialPage):
    """
    The second tap does not close it again.
    """
    full_page.load()

    entry(full_page, number=2).locator(".opener").dblclick()

    expect(entry(full_page, number=2).locator(".opener")).to_have_attribute(
        "aria-expanded", "true"
    )


# %% the parts below the list


def test_today_is_at_most_three_screens_high(full_page: TrialPage):
    """
    Five entries, two questions and the closed parts below them.
    """
    full_page.load(viewport=Viewport.USUAL_PHONE)
    screens = full_page.page.locator("html").evaluate(PageScript.SCREEN_COUNT.source)

    assert screens <= 3


@pytest.mark.parametrize(
    ("title", "shown"),
    [
        ("This week", "#share-entries"),
        ("I just needed something", "#need-problem"),
        ("I worked on something else", "#work-choices"),
        ("A few comparisons", "#pair"),
    ],
)
def test_a_part_below_the_list_opens_with_a_tap(
    full_page: TrialPage, title: str, shown: str
):
    """
    Closed it is one line, and a double tap leaves it open.
    """
    full_page.load()
    content = full_page.page.locator(shown)
    expect(content).to_be_hidden()

    full_page.page.locator(".part > summary").filter(has_text=title).dblclick()

    expect(content).to_be_visible()


def test_what_was_begun_is_not_folded_away_after_a_reload(trial_page: TrialPage):
    """
    A half written need and two of three taps are still in sight.
    """
    trial_page.load_unfolded()
    trial_page.page.locator("#need-problem").fill("no timer")
    trial_page.page.locator("#work").get_by_role("button", name="Reading").click()

    trial_page.reload()

    expect(trial_page.page.locator("#need-problem")).to_be_visible()
    expect(trial_page.page.locator("#work-choices")).to_be_visible()
    expect(trial_page.page.locator("#pair")).to_be_hidden()


def test_a_need_noted_from_another_part_opens_the_form(full_page: TrialPage):
    """
    The link at the top works from everywhere on the page.
    """
    full_page.load()
    full_page.open_part(part=PagePart.WEEKS)

    full_page.page.get_by_role("link", name="Note a need").click()

    expect(full_page.page.locator("#need-problem")).to_be_focused()
    expect(full_page.page.locator("#need-problem")).to_be_in_viewport()
