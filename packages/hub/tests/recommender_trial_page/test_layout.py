"""
Tests for how the trial page looks on every screen and theme, whatever its data holds.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from playwright.sync_api import expect

from .fake_database import Availability, Collection, FakeDatabase
from .trial_page import ButtonName, ColorScheme, PageScript, TrialPage, Viewport

HOSTILE_TEXT = '<img src=x onerror="throw new Error()"><b>bold</b>'
"""
A text that would run a script and turn bold if the page read it as markup.
"""

LONG_TITLE = "Sort every spoon by length " * 12 + "a-word-without-a-break" * 12
"""
A title of many words and one word wider than a phone.
"""

# %% the data shown


def changed_everywhere(*, text: str) -> FakeDatabase:
    """
    :return: The sample documents with *text* in place of every text shown.
    """
    database = FakeDatabase.with_samples()
    listed = database.the_list()
    listed["note"] = text
    listed["footer"] = text
    listed["hidden"][0]["reason"] = text
    for entry in database.documents(collection=Collection.RECOMMENDATIONS).values():
        reason = {"text": text, "url": text, "basis": text}
        entry |= {"title": text, "area": text, "effort": text, "details": text}
        entry["reasons"] = [reason, reason]
        entry["start"] = {"command": text, "url": text, "text": text}
        entry["helps"] = {"work": text}
    for pair in database.documents(collection=Collection.PAIRS).values():
        side = {"title": text, "text": text}
        pair |= {"question": text, "left": side, "right": side}
    written = {"at": listed["madeAt"]}
    database.documents(collection=Collection.NEEDS)["need"] = written | {
        "problem": text,
        "doing": text,
        "hasSolution": True,
        "solution": text,
    }
    database.documents(collection=Collection.PREFERENCES)["preference"] = written | {
        "text": text,
        "area": text,
    }
    return database


# %% every screen and theme


@pytest.mark.parametrize("color_scheme", list(ColorScheme))
@pytest.mark.parametrize("viewport", list(Viewport))
@pytest.mark.parametrize(
    "shown_database",
    [
        pytest.param(FakeDatabase, id="empty"),
        pytest.param(
            lambda: FakeDatabase(availability=Availability.MISSING), id="missing"
        ),
        pytest.param(FakeDatabase.with_samples, id="full"),
        pytest.param(lambda: changed_everywhere(text=LONG_TITLE), id="long"),
        pytest.param(lambda: changed_everywhere(text=HOSTILE_TEXT), id="hostile"),
    ],
)
def test_the_page_fits_the_screen_and_every_finger_and_eye(
    trial_page: TrialPage,
    shown_database: Callable[[], FakeDatabase],
    viewport: Viewport,
    color_scheme: ColorScheme,
):
    """
    Nothing is wider than the screen, too small to tap or too faint to read, however
    much is unfolded.
    """
    trial_page.database.answer_everything_from(other=shown_database())
    trial_page.load(viewport=viewport, color_scheme=color_scheme)
    expect(trial_page.page.get_by_text("Loading")).to_have_count(0)
    if trial_page.titles().count():
        trial_page.button(name=ButtonName.NEEDED).click()
        trial_page.button(name=ButtonName.ADD_MORE).click()
        trial_page.button(name=ButtonName.WRONG_PLACE).click()
    trial_page.run(script=PageScript.UNFOLD_EVERYTHING)

    assert trial_page.run(script=PageScript.FITS_ITS_WIDTH)
    assert trial_page.run(script=PageScript.TARGETS_TOO_SMALL) == []
    assert trial_page.run(script=PageScript.TEXTS_HARD_TO_READ) == []


def test_a_phone_shows_what_an_entry_asks_without_unfolding(trial_page: TrialPage):
    """
    The first screen holds the first entry's title, its first reason and all buttons.
    """
    trial_page.load(viewport=Viewport.PHONE)
    first_entry = trial_page.page.locator("#recommendations > li").first
    content = trial_page.database.documents(collection=Collection.RECOMMENDATIONS)[
        "rec-a"
    ]

    expect(first_entry.locator("details")).not_to_have_attribute("open", "")
    expect(first_entry.get_by_role("heading")).to_be_in_viewport(ratio=1)
    expect(first_entry.get_by_text(content["reasons"][0]["text"])).to_be_in_viewport()
    for name in [
        ButtonName.NEEDED,
        ButtonName.NOT_NOW,
        ButtonName.WRONG_PLACE,
        ButtonName.DONE,
    ]:
        button = first_entry.get_by_role("button", name=name, exact=True)
        expect(button).to_be_in_viewport(ratio=1)


def test_the_save_button_of_a_need_covers_no_field(trial_page: TrialPage):
    """
    It stands after the fields, also while only the first of them is on the screen.
    """
    trial_page.load(viewport=Viewport.PHONE)

    trial_page.page.locator("#need-title").scroll_into_view_if_needed()

    expect(trial_page.page.locator("#need-problem")).to_be_in_viewport()
    expect(trial_page.page.locator("#need-save")).not_to_be_in_viewport()


# %% text and links from the data


def test_text_from_the_data_is_never_markup(trial_page: TrialPage):
    """
    A text is shown as it is written in the data.
    """
    trial_page.database.answer_everything_from(
        other=changed_everywhere(text=HOSTILE_TEXT)
    )
    trial_page.load()

    expect(trial_page.titles().first).to_have_text(HOSTILE_TEXT)
    expect(trial_page.page.locator("img")).to_have_count(0)


@pytest.mark.parametrize(
    ("address", "is_linked"),
    [
        ("https://example.org/salt", True),
        ("http://example.org/salt", False),
        ("ftp://example.org/salt", False),
        ("//example.org/salt", False),
        ("javascript:throw new Error()", False),
        ("data:text/html,salt", False),
    ],
)
def test_only_a_secure_web_address_becomes_a_link(
    trial_page: TrialPage, address: str, is_linked: bool
):
    """
    Any other address in the data stays off the page.
    """
    entries = trial_page.database.documents(collection=Collection.RECOMMENDATIONS)
    entries["rec-a"] |= {
        "reasons": [{"text": "You looked for the salt.", "url": address}],
        "start": {"url": address},
    }
    trial_page.load()
    expect(trial_page.titles()).to_have_count(3)

    expect(trial_page.page.locator("main a")).to_have_count(2 if is_linked else 0)
