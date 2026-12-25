"""
Tests for the two answers to an entry that exclude each other: having done it and
putting it off.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Locator, expect

from .fake_database import Collection, Document, FakeDatabase, Refusal
from .trial_page import ButtonName, TrialPage

EVENT = "When something is done"
"""
The choice that puts an entry off until something has happened.
"""

EVENT_LABEL = "What has to be done first? (optional)"
"""
The label of the text naming what has to happen.
"""

EVENT_TEXT = "the review of the label printer"
"""
What the reader waits for here.
"""

NOT_NOW_DETAIL = {"until": "after", "untilDay": None, "after": EVENT_TEXT}
"""
What putting off stores of it.
"""

LONGEST_RETRY_MILLISECONDS = 30_000
"""
How long the page waits at most before it tries a failed change again by itself.
"""


def standing(database: FakeDatabase) -> dict[str, Document]:
    """
    :return: The detail of every answer that counts, by its action.
    """
    feedback = database.documents(collection=Collection.FEEDBACK).values()
    return {
        answer["action"]: answer["detail"]
        for answer in feedback
        if answer and not answer.get("undone")
    }


def expect_pressed(page: TrialPage, *, name: ButtonName, is_pressed: bool) -> None:
    """
    Expect the first entry's button called *name* to be pressed or not.
    """
    expect(page.button(name=name)).to_have_attribute(
        "aria-pressed", str(is_pressed).lower()
    )


def put_off(page: TrialPage) -> Locator:
    """
    Put the first entry off until something is done.

    :return: The field naming what that is.
    """
    page.tap(name=ButtonName.NOT_NOW)
    page.page.get_by_role("button", name=EVENT).click()
    field = page.field(label=EVENT_LABEL)
    field.fill(EVENT_TEXT)
    field.blur()
    page.wait_until(
        condition=lambda: standing(page.database) == {"not_now": NOT_NOW_DETAIL}
    )
    return field


@pytest.mark.parametrize(
    ("first", "second", "action"),
    [
        (ButtonName.NOT_NOW, ButtonName.DONE, "done"),
        (ButtonName.DONE, ButtonName.NOT_NOW, "not_now"),
    ],
)
def test_the_later_of_two_excluding_answers_takes_the_place_of_the_first(
    trial_page: TrialPage, first: ButtonName, second: ButtonName, action: str
):
    """
    Only one is stored and pressed, and the page says which one it replaces.
    """
    trial_page.load()
    trial_page.tap(name=first)
    trial_page.tap(name=second)

    trial_page.wait_until(
        condition=lambda: standing(trial_page.database) == {action: {}}
    )
    expect_pressed(trial_page, name=first, is_pressed=False)
    expect_pressed(trial_page, name=second, is_pressed=True)
    expect(
        trial_page.page.get_by_text(f"instead of \u201c{first}\u201d")
    ).to_be_visible()


@pytest.mark.parametrize("is_reloaded", [False, True])
def test_an_undo_brings_back_the_answer_before_with_its_words(
    trial_page: TrialPage, is_reloaded: bool
):
    """
    A tap on "I did it" by mistake costs nothing, also once the page was closed.
    """
    trial_page.load()
    field = put_off(trial_page)
    trial_page.tap(name=ButtonName.DONE)
    trial_page.wait_until(
        condition=lambda: standing(trial_page.database) == {"done": {}}
    )
    if is_reloaded:
        trial_page.reload()

    trial_page.tap(name=ButtonName.UNDO)

    trial_page.wait_until(
        condition=lambda: standing(trial_page.database) == {"not_now": NOT_NOW_DETAIL}
    )
    expect_pressed(trial_page, name=ButtonName.DONE, is_pressed=False)
    expect_pressed(trial_page, name=ButtonName.NOT_NOW, is_pressed=True)
    expect(trial_page.page.get_by_text("Saved: not now")).to_be_visible()
    expect(field).to_have_value(EVENT_TEXT)


def test_an_undo_brings_back_having_done_it(trial_page: TrialPage):
    """
    The other order works the same.
    """
    trial_page.load()
    trial_page.tap(name=ButtonName.DONE)
    trial_page.tap(name=ButtonName.NOT_NOW)

    trial_page.tap(name=ButtonName.UNDO)

    trial_page.wait_until(
        condition=lambda: standing(trial_page.database) == {"done": {}}
    )
    expect_pressed(trial_page, name=ButtonName.DONE, is_pressed=True)
    expect_pressed(trial_page, name=ButtonName.NOT_NOW, is_pressed=False)


def test_a_second_undo_leaves_no_answer(trial_page: TrialPage):
    """
    What was brought back is taken back for good, however often the reader changed.
    """
    trial_page.load()
    for name in [ButtonName.NOT_NOW, ButtonName.DONE, ButtonName.NOT_NOW]:
        trial_page.tap(name=name)

    trial_page.tap(name=ButtonName.UNDO)
    expect_pressed(trial_page, name=ButtonName.DONE, is_pressed=True)
    trial_page.tap(name=ButtonName.UNDO)

    trial_page.wait_until(condition=lambda: standing(trial_page.database) == {})
    expect_pressed(trial_page, name=ButtonName.DONE, is_pressed=False)
    expect_pressed(trial_page, name=ButtonName.NOT_NOW, is_pressed=False)


def test_an_answer_never_stored_comes_back_with_its_words(trial_page: TrialPage):
    """
    Nothing arrived while the database could not be reached, and nothing is lost.
    """
    trial_page.load()
    trial_page.database.write_refusal = Refusal.UNAVAILABLE
    trial_page.tap(name=ButtonName.NOT_NOW)
    expect(trial_page.unsaved_bar()).to_be_visible()
    trial_page.wait_out_second_tap()
    trial_page.page.get_by_role("button", name=EVENT).click()
    field = trial_page.field(label=EVENT_LABEL)
    field.fill(EVENT_TEXT)
    field.blur()
    trial_page.tap(name=ButtonName.DONE)
    expect_pressed(trial_page, name=ButtonName.DONE, is_pressed=True)
    trial_page.database.write_refusal = None
    trial_page.wait_out_second_tap()
    trial_page.pass_time(milliseconds=LONGEST_RETRY_MILLISECONDS)
    trial_page.wait_until(
        condition=lambda: standing(trial_page.database) == {"done": {}}
    )

    trial_page.tap(name=ButtonName.UNDO)

    trial_page.wait_until(
        condition=lambda: standing(trial_page.database) == {"not_now": NOT_NOW_DETAIL}
    )


def test_giving_up_a_failed_answer_brings_back_the_one_before(trial_page: TrialPage):
    """
    The answer that was to be replaced had already been taken back.
    """
    trial_page.load()
    put_off(trial_page)
    day = trial_page.database.the_list()["day"]
    trial_page.database.refused_paths = {f"feedback/{day}:rec-a:done"}
    trial_page.tap(name=ButtonName.DONE)
    expect(trial_page.unsaved_bar()).to_be_visible()
    trial_page.wait_until(condition=lambda: standing(trial_page.database) == {})

    trial_page.tap(name=ButtonName.DISCARD)

    trial_page.wait_until(
        condition=lambda: standing(trial_page.database) == {"not_now": NOT_NOW_DETAIL}
    )
    expect_pressed(trial_page, name=ButtonName.NOT_NOW, is_pressed=True)


def test_of_two_answers_that_both_stand_the_later_counts(trial_page: TrialPage):
    """
    Two devices without a connection can store both; taking back the later shows the
    other.
    """
    feedback = trial_page.database.documents(collection=Collection.FEEDBACK)
    day = trial_page.database.the_list()["day"]
    for action, hour in [("done", 8), ("not_now", 9)]:
        moment = f"2025-01-02T{hour:02}:00:00.000Z"
        feedback[f"{day}:rec-a:{action}"] = {
            "item": "rec-a",
            "day": day,
            "action": action,
            "detail": {},
            "at": moment,
            "changedAt": moment,
        }
    trial_page.load()
    expect_pressed(trial_page, name=ButtonName.NOT_NOW, is_pressed=True)
    expect_pressed(trial_page, name=ButtonName.DONE, is_pressed=False)

    trial_page.tap(name=ButtonName.UNDO)

    expect_pressed(trial_page, name=ButtonName.NOT_NOW, is_pressed=False)
    expect_pressed(trial_page, name=ButtonName.DONE, is_pressed=True)


def test_an_undo_on_a_later_day_brings_back_the_answer_before(trial_page: TrialPage):
    """
    The answers of an earlier list are taken back below the list.
    """
    trial_page.load()
    put_off(trial_page)
    trial_page.tap(name=ButtonName.DONE)
    trial_page.wait_until(
        condition=lambda: standing(trial_page.database) == {"done": {}}
    )
    trial_page.database.make_new_list(day="2031-03-05")
    trial_page.reload()
    trial_page.page.locator("#earlier-title").click()
    earlier = trial_page.page.locator("#earlier-entries > li")

    earlier.get_by_role("button").click()

    trial_page.wait_until(
        condition=lambda: standing(trial_page.database) == {"not_now": NOT_NOW_DETAIL}
    )
    expect(earlier).to_contain_text(["Not now"])
    expect(earlier).to_contain_text([EVENT_TEXT])


def test_putting_off_until_a_day_asks_for_the_day(trial_page: TrialPage):
    """
    Until one is chosen the page does not pass the answer off as complete.
    """
    trial_page.load()
    trial_page.tap(name=ButtonName.NOT_NOW)

    trial_page.page.get_by_role("button", name="Until a day I choose").click()

    expect(
        trial_page.page.get_by_text("Saved: not now. The day is still missing")
    ).to_be_visible()
