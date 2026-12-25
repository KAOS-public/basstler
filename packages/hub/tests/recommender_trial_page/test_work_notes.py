"""
Tests for noting work that no repository shows: three taps, a note and an undo.
"""

from __future__ import annotations

from datetime import date, timedelta
from itertools import permutations
from typing import Any

import pytest
from playwright.sync_api import Locator, expect

from .fake_database import Collection, Document, Refusal
from .trial_page import ButtonName, TrialPage

TAPS = ("PhD", "Reading", "Half a day")
"""
The three taps of the note used here.
"""

STORED = {"area": "phd", "kind": "read", "length": "half_day"}
"""
What those taps store, but for the day.
"""

SHOWN = "PhD: reading, half a day"
"""
What the page says of it.
"""

NOTE = "Two chapters on bread"
"""
What the reader adds to it.
"""


def box(page: TrialPage) -> Locator:
    """
    :return: The part of the page about other work.
    """
    return page.page.locator("#work")


def tap(page: TrialPage, *, name: str) -> None:
    """
    Tap one of the part's buttons.
    """
    page.wait_out_second_tap()
    box(page).get_by_role("button", name=name, exact=True).click()


def note_work(page: TrialPage, *, taps: tuple[str, ...] = TAPS) -> None:
    """
    Tap *taps* in the open part.
    """
    for name in taps:
        tap(page, name=name)


def rows(page: TrialPage) -> Locator:
    """
    :return: The notes shown.
    """
    return box(page).locator("#work-entries > li")


def stored(page: TrialPage) -> Document:
    """
    :return: The one stored note.
    """
    return page.database.only_document(collection=Collection.WORK_NOTES)


def today() -> Document:
    """
    :return: The day of a note made now.
    """
    return {"day": date.today().isoformat()}


def earlier_note(*, days: int, **fields: Any) -> Document:
    """
    :return: A note made *days* ago.
    """
    day = (date.today() - timedelta(days=days)).isoformat()
    return STORED | {"day": day, "at": f"{day}T10:00:00.000Z"} | fields


# %% three taps


@pytest.mark.parametrize("taps", [*permutations(TAPS)])
def test_three_taps_in_any_order_note_other_work(
    trial_page: TrialPage, taps: tuple[str, ...]
):
    """
    The third saves it, once, and no button stays pressed.
    """
    trial_page.load_unfolded()
    note_work(trial_page, taps=taps[:2])
    trial_page.wait_out_second_tap()
    box(trial_page).get_by_role("button", name=taps[2], exact=True).dblclick()
    trial_page.wait_for_writes(count=1)

    expect(rows(trial_page)).to_have_count(1)
    expect(rows(trial_page)).to_contain_text(f"Saved: {SHOWN}")
    expect(rows(trial_page)).to_contain_text("Noted by you")
    expect(box(trial_page).locator("[aria-pressed=true]")).to_have_count(0)
    assert stored(trial_page) == STORED | today()


def test_two_taps_wait_for_the_third(trial_page: TrialPage):
    """
    They are still there after a reload, and a second tap on one takes it back.
    """
    trial_page.load_unfolded()
    note_work(trial_page, taps=TAPS[:2])
    trial_page.reload_unfolded()
    reading = box(trial_page).get_by_role("button", name=TAPS[1], exact=True)
    expect(reading).to_have_attribute("aria-pressed", "true")

    tap(trial_page, name=TAPS[1])
    tap(trial_page, name=TAPS[2])
    expect(reading).to_have_attribute("aria-pressed", "false")
    assert trial_page.database.write_count == 0

    tap(trial_page, name="A meeting")
    trial_page.wait_for_writes(count=1)
    assert stored(trial_page) == STORED | today() | {"kind": "meeting"}


# %% the note and the undo


def test_a_note_is_added_in_its_own_time(trial_page: TrialPage):
    """
    It is optional and saves itself.
    """
    trial_page.load_unfolded()
    note_work(trial_page)
    field = rows(trial_page).get_by_label("What was it? (optional)")
    field.fill(NOTE)
    field.blur()
    trial_page.wait_for_writes(count=2)

    assert stored(trial_page) == STORED | today() | {"text": NOTE}
    trial_page.reload_unfolded()
    expect(field).to_have_value(NOTE)


def test_an_undone_note_can_be_brought_back(trial_page: TrialPage):
    """
    Its document stays, marked, and comes back with its text.
    """
    trial_page.load_unfolded()
    note_work(trial_page)
    rows(trial_page).get_by_label("What was it? (optional)").fill(NOTE)
    tap(trial_page, name=ButtonName.UNDO)
    expect(rows(trial_page)).to_have_count(0)
    expect(trial_page.unsaved_bar()).to_be_hidden()
    documents = trial_page.database.documents(collection=Collection.WORK_NOTES)
    trial_page.wait_for_writes(count=3)
    trial_page.reload_unfolded()
    assert [document["undone"] for document in documents.values()] == [True]

    tap(trial_page, name="Bring it back")

    expect(rows(trial_page)).to_contain_text(f"Saved: {SHOWN}")
    assert stored(trial_page) == STORED | today() | {"text": NOTE}


def test_news_does_not_disturb_a_note_that_is_typed(trial_page: TrialPage):
    """
    Another device's note comes once the reader has left the field.
    """
    trial_page.load_unfolded()
    note_work(trial_page)
    field = rows(trial_page).get_by_label("What was it? (optional)")
    field.fill(NOTE)
    documents = trial_page.database.documents(collection=Collection.WORK_NOTES)
    documents["other"] = earlier_note(days=0, kind="build")

    trial_page.deliver_changes()
    expect(field).to_be_focused()
    expect(rows(trial_page)).to_have_count(1)

    field.blur()
    trial_page.deliver_changes()
    expect(rows(trial_page)).to_have_count(2)
    trial_page.wait_for_writes(count=2)
    assert NOTE in [document.get("text") for document in documents.values()]


# %% failed writes


def test_a_note_that_could_not_be_saved_survives_a_reload(trial_page: TrialPage):
    """
    It is saved once, with its text, when the reader tries again.
    """
    trial_page.database.write_refusal = Refusal.UNAVAILABLE
    trial_page.load_unfolded()
    note_work(trial_page)
    field = rows(trial_page).get_by_label("What was it? (optional)")
    field.fill(NOTE)
    field.blur()
    expect(rows(trial_page)).to_contain_text("Not saved")
    trial_page.reload_unfolded()
    expect(rows(trial_page)).to_contain_text("Not saved")
    trial_page.database.write_refusal = None

    trial_page.tap(name=ButtonName.TRY_AGAIN)

    expect(rows(trial_page)).to_contain_text(f"Saved: {SHOWN}")
    assert stored(trial_page) == STORED | today() | {"text": NOTE}


def test_a_note_given_up_can_be_brought_back(trial_page: TrialPage):
    """
    Giving up a refused save does not lose what was tapped.
    """
    trial_page.database.write_refusal = Refusal.INVALID_ARGUMENT
    trial_page.load_unfolded()
    note_work(trial_page)
    expect(trial_page.unsaved_bar()).to_be_visible()
    trial_page.tap(name=ButtonName.DISCARD)
    expect(rows(trial_page)).to_have_count(0)
    trial_page.database.write_refusal = None

    tap(trial_page, name="Bring it back")

    expect(rows(trial_page)).to_contain_text(f"Saved: {SHOWN}")
    assert stored(trial_page) == STORED | today()


def test_a_page_whose_notes_cannot_be_read_says_so_there(trial_page: TrialPage):
    """
    The list above it stays without a complaint.
    """
    trial_page.database.unreadable_collections[Collection.WORK_NOTES] = (
        Refusal.UNAVAILABLE
    )
    trial_page.load_unfolded()

    expect(box(trial_page)).to_contain_text("This part cannot be read right now")
    expect(trial_page.page.locator("#notice")).to_be_hidden()


# %% what is shown


def test_only_notes_of_the_last_seven_days_are_shown(trial_page: TrialPage):
    """
    One taken back is not among them, and values this page does not know are shown as
    they are.
    """
    trial_page.database.documents(collection=Collection.WORK_NOTES).update(
        {
            "old": earlier_note(days=7),
            "undone": earlier_note(days=1, undone=True),
            "strange": earlier_note(days=6, kind="singing", area="choir", length=None),
            "recent": earlier_note(days=1, text=NOTE),
        }
    )
    trial_page.load_unfolded()

    expect(rows(trial_page)).to_have_count(2)
    expect(rows(trial_page).first).to_contain_text(SHOWN)
    expect(rows(trial_page).last).to_contain_text("choir: singing")


@pytest.mark.parametrize(
    ("noted", "words"),
    [
        (1.5, "5 points done, 1.5 of them noted by you, 3 more planned"),
        (1, "5 points done, 1 of them noted by you, 3 more planned"),
    ],
)
def test_a_share_tells_what_the_reader_noted(
    daily_page: TrialPage, noted: float, words: str
):
    """
    Work seen in a repository is not mixed up with it.
    """
    daily_page.database.the_list()["shares"][0]["noted"] = noted
    daily_page.load_unfolded()
    shares = daily_page.page.locator("#share-entries li")

    expect(shares.first).to_contain_text(words)
    expect(shares.last).not_to_contain_text("noted by you")
