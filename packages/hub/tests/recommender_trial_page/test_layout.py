"""
Tests for how the trial page looks on every screen and theme, whatever its data holds.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from playwright.sync_api import expect

from .fake_database import TEST_FILES, Availability, Collection, FakeDatabase
from .trial_page import (
    ButtonName,
    ColorScheme,
    PagePart,
    PageScript,
    TrialPage,
    Viewport,
)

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


def changed_every_day(*, text: str) -> FakeDatabase:
    """
    :return: The daily documents with *text* in place of every text shown.
    """
    database = FakeDatabase.with_daily_samples()
    link = {"kind": text, "title": text, "url": text, "state": text, "read_at": text}
    listed = database.the_list()
    listed["hidden"][0]["links"] = listed["half_finished"] = [link]
    listed["findings"] = [{"text": text, "fix": text}]
    listed["sources"] = [{"name": text, "read_at": text, "problem": text}]
    listed["shares"] = [{"area": text, "done": 2, "planned": 1, "least": 2, "most": 4}]
    for entry in database.documents(collection=Collection.RECOMMENDATIONS).values():
        entry["goal"] = {"title": text, "deadline": text, "days_left": 3, "fits": text}
        entry |= {"task_kind": text, "links": [link], "needed_first_for": [link]}
    for question in database.documents(collection=Collection.QUESTIONS).values():
        question |= {"title": text, "text": text, "why": text, "kind": text}
        question["links"] = [link]
        question["proof"] = {"text": text, "url": text}
        question["options"] = [{"key": "one", "text": text, "recommended": True}]
    plan = database.the_week_plan()
    plan["note"] = text
    plan["weeks"][0]["areas"] = [{"area": text, "points": 40}]
    plan["weeks"][0]["links"] = plan["goals"][0]["links"] = [link]
    plan["goals"][0] |= {"title": text, "area": text, "note": text}
    for finding in database.documents(collection=Collection.FINDINGS).values():
        finding |= dict.fromkeys(["title", "text", "evidence", "tryThis"], text)
    for count in database.documents(collection=Collection.NEED_COUNTS).values():
        count |= {"title": text, "wordsShown": text}
        count["openWork"] = [link]
    for setting in database.documents(collection=Collection.SETTINGS).values():
        setting |= {"title": text, "text": text}
        setting["options"] = [{"value": 1, "text": text, "recommended": True}]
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
        pytest.param(FakeDatabase.with_daily_samples, id="daily"),
        pytest.param(FakeDatabase.with_further_samples, id="further"),
        pytest.param(FakeDatabase.with_linked_samples, id="linked"),
        pytest.param(lambda: changed_every_day(text=LONG_TITLE), id="long daily"),
        pytest.param(lambda: changed_every_day(text=HOSTILE_TEXT), id="hostile daily"),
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

    for part in PagePart:
        trial_page.open_part(part=part)
        assert trial_page.run(script=PageScript.FITS_ITS_WIDTH)
        assert trial_page.run(script=PageScript.TARGETS_TOO_SMALL) == []
        assert trial_page.run(script=PageScript.TEXTS_HARD_TO_READ) == []


@pytest.mark.parametrize(
    "samples",
    [
        FakeDatabase.with_samples,
        FakeDatabase.with_daily_samples,
        FakeDatabase.with_further_samples,
        FakeDatabase.with_linked_samples,
    ],
    ids=["first trial", "daily", "further", "linked"],
)
@pytest.mark.parametrize("viewport", [Viewport.PHONE, Viewport.USUAL_PHONE])
def test_a_phone_shows_what_an_entry_asks_without_unfolding(
    trial_page: TrialPage, samples: Callable[[], FakeDatabase], viewport: Viewport
):
    """
    The first screen holds the first entry's title, its first reason and all buttons,
    also when it serves a goal, a source was not read and there are questions to answer.
    """
    trial_page.database.answer_everything_from(other=samples())
    trial_page.load(viewport=viewport)
    first_entry = trial_page.page.locator("#recommendations > li").first
    content = trial_page.database.documents(collection=Collection.RECOMMENDATIONS)[
        "rec-a"
    ]

    expect(first_entry.locator("details[open]")).to_have_count(0)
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


@pytest.mark.parametrize(
    "samples",
    [
        FakeDatabase.with_further_samples,
        FakeDatabase.with_linked_samples,
        lambda: changed_every_day(text=LONG_TITLE),
        lambda: changed_everywhere(text=LONG_TITLE),
    ],
    ids=["further", "linked", "long daily", "long"],
)
def test_the_page_holds_letters_twice_as_large(
    trial_page: TrialPage, samples: Callable[[], FakeDatabase]
):
    """
    On a narrow phone nothing is cut off or too small to tap, and no word of the buttons
    for the page's parts is broken.
    """
    trial_page.database.answer_everything_from(other=samples())
    trial_page.page.on(
        "load", lambda page: page.add_style_tag(path=TEST_FILES / "double_letters.css")
    )
    trial_page.load(viewport=Viewport.PHONE)
    trial_page.run(script=PageScript.UNFOLD_EVERYTHING)
    assert trial_page.titles().first.evaluate(PageScript.LETTER_HEIGHT.source) >= 40

    for part in PagePart:
        trial_page.open_part(part=part)
        assert trial_page.run(script=PageScript.FITS_ITS_WIDTH)
        assert trial_page.run(script=PageScript.TARGETS_TOO_SMALL) == []
        assert trial_page.run(script=PageScript.CUT_OFF_TEXTS) == []
        assert trial_page.run(script=PageScript.LETTERS_NOT_ENLARGED) == []
        button = trial_page.page.locator("nav").get_by_role("button", name=part)
        assert button.evaluate(PageScript.LINE_COUNT.source) == 1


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
