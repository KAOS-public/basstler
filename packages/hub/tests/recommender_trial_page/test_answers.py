"""
Tests for the answers to an entry of the trial page's list: one tap, the optional
questions after it and the undo.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest
from playwright.sync_api import expect

from .fake_database import Collection, Refusal
from .trial_page import ButtonName, Device, PageScript, TrialPage

TYPING_PAUSE_MILLISECONDS = 1_000
"""
A pause after which the page saves what was typed.
"""

DOING_LABEL = "What were you doing? (optional)"
"""
The label of a field behind "Add more".
"""

NOTE_LABEL = "Note (optional)"
"""
The label of the text about an entry's place.
"""

SAVED = "Saved: "
"""
How the line about a saved answer starts.
"""

# %% one tap


@pytest.mark.parametrize(
    ("name", "action"),
    [
        (ButtonName.NEEDED, "needed"),
        (ButtonName.NOT_NOW, "not_now"),
        (ButtonName.WRONG_PLACE, "wrong_rank"),
        (ButtonName.DONE, "done"),
    ],
)
def test_one_tap_saves_an_answer_that_survives_a_reload_and_can_be_undone(
    trial_page: TrialPage, name: ButtonName, action: str
):
    """
    One tap is enough: the question that follows stays optional.
    """
    trial_page.load()
    button = trial_page.button(name=name)

    button.click()
    expect(trial_page.page.get_by_text(SAVED)).to_be_visible()
    answer = {
        "item": "rec-a",
        "day": trial_page.database.the_list()["day"],
        "action": action,
        "detail": {},
    }
    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback == answer

    trial_page.reload()
    expect(button).to_have_attribute("aria-pressed", "true")

    trial_page.button(name=ButtonName.UNDO).click()
    expect(button).to_have_attribute("aria-pressed", "false")
    trial_page.wait_for_writes(count=2)
    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback == answer | {"undone": True}

    trial_page.reload()
    expect(button).to_have_attribute("aria-pressed", "false")


def test_a_double_tap_saves_one_answer_once(trial_page: TrialPage):
    """
    The second tap finds the answer already given.
    """
    trial_page.load()

    trial_page.button(name=ButtonName.DONE).dblclick()
    expect(trial_page.page.get_by_text(SAVED)).to_be_visible()

    assert trial_page.database.write_count == 1


def test_a_double_tap_on_undo_takes_back_one_answer(trial_page: TrialPage):
    """
    The answer that moves up under the finger stays.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.NEEDED).click()
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.page.get_by_text(SAVED)).to_have_count(2)
    box = trial_page.button(name=ButtonName.UNDO).bounding_box()
    assert box

    trial_page.page.mouse.dblclick(box["x"] + 5, box["y"] + 5)

    expect(trial_page.button(name=ButtonName.NEEDED)).to_have_attribute(
        "aria-pressed", "false"
    )
    expect(trial_page.button(name=ButtonName.DONE)).to_have_attribute(
        "aria-pressed", "true"
    )


def test_two_devices_give_one_answer_that_one_undo_takes_back(
    device: Device, other_device: Device
):
    """
    The same answer to the same entry on the same day is one document.
    """
    phone, computer = device.new_tab().load(), other_device.new_tab().load()
    for page in (phone, computer):
        page.button(name=ButtonName.DONE).click()
        expect(page.page.get_by_text(SAVED)).to_be_visible()

    write_count = device.database.write_count
    phone.button(name=ButtonName.UNDO).click()
    phone.wait_for_writes(count=write_count + 1)
    computer.deliver_changes()

    assert device.database.only_document(collection=Collection.FEEDBACK)["undone"]
    expect(computer.button(name=ButtonName.DONE)).to_have_attribute(
        "aria-pressed", "false"
    )


# %% the optional questions


@pytest.mark.parametrize(
    ("name", "choice", "is_behind_add_more", "label", "text", "detail"),
    [
        pytest.param(
            ButtonName.NEEDED,
            ButtonName.WOULD_HAVE_HELPED,
            False,
            "What did you do instead? (optional)",
            "guessed",
            {"strength": "would_have_helped", "instead": "guessed"},
            id="needed-would-have-helped",
        ),
        pytest.param(
            ButtonName.NEEDED,
            ButtonName.WAS_THERE,
            True,
            DOING_LABEL,
            "cooking",
            {"strength": "was_there", "doing": "cooking"},
            id="needed-was-there",
        ),
        pytest.param(
            ButtonName.NOT_NOW,
            "When something is done",
            False,
            "What has to be done first? (optional)",
            "the shelf",
            {"until": "after", "untilDay": None, "after": "the shelf"},
            id="not-now",
        ),
        pytest.param(
            ButtonName.WRONG_PLACE,
            "Should be lower",
            True,
            "Note (optional)",
            "after the lamp",
            {"should": "lower", "note": "after the lamp"},
            id="wrong-place",
        ),
    ],
)
def test_the_optional_questions_save_themselves(
    trial_page: TrialPage,
    name: ButtonName,
    choice: ButtonName,
    is_behind_add_more: bool,
    label: str,
    text: str,
    detail: dict[str, Any],
):
    """
    A pick is saved at once, and a text when the reader leaves its field.
    """
    trial_page.load()
    trial_page.button(name=name).click()
    trial_page.button(name=choice).click()
    if is_behind_add_more:
        trial_page.button(name=ButtonName.ADD_MORE).click()

    trial_page.field(label=label).fill(text)
    trial_page.field(label=label).blur()
    trial_page.wait_until(
        condition=lambda: (
            detail
            in [
                answer["detail"]
                for answer in trial_page.database.documents(
                    collection=Collection.FEEDBACK
                ).values()
            ]
        )
    )
    expect(trial_page.page.get_by_text("Saved", exact=True)).to_be_visible()

    trial_page.reload()
    trial_page.button(name=ButtonName.ADD_MORE).click()
    expect(trial_page.button(name=choice)).to_have_attribute("aria-pressed", "true")
    expect(trial_page.field(label=label)).to_have_value(text)


def test_only_the_first_question_opens_and_only_after_the_tap(trial_page: TrialPage):
    """
    The other questions wait behind a button, and a reload opens none.
    """
    trial_page.load()
    strength = trial_page.page.locator("#recommendations").get_by_role(
        "button", name=ButtonName.WOULD_HAVE_HELPED
    )

    trial_page.button(name=ButtonName.NEEDED).click()
    expect(strength).to_be_visible()
    expect(trial_page.field(label=DOING_LABEL)).to_be_hidden()
    expect(trial_page.page.get_by_text(SAVED)).to_be_visible()

    trial_page.reload()
    expect(trial_page.page.get_by_text(SAVED)).to_be_visible()
    expect(strength).to_be_hidden()


def test_picking_the_picked_choice_takes_it_back(trial_page: TrialPage):
    """
    A choice tapped by mistake can be cleared without undoing the answer.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.WRONG_PLACE).click()
    lower = trial_page.page.get_by_role("button", name="Should be lower").first

    lower.click()
    expect(lower).to_have_attribute("aria-pressed", "true")
    lower.click()

    expect(lower).to_have_attribute("aria-pressed", "false")


def test_putting_off_until_tomorrow_saves_the_day_it_ends(trial_page: TrialPage):
    """
    The reader's own calendar day decides what tomorrow is.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.NOT_NOW).click()
    trial_page.page.get_by_role("button", name="Until tomorrow").first.click()
    trial_page.wait_for_writes(count=2)

    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback["detail"] == {
        "until": "tomorrow",
        "untilDay": (date.today() + timedelta(days=1)).isoformat(),
    }


def test_work_is_put_off_until_a_day_chosen_in_a_date_field(trial_page: TrialPage):
    """
    A day that has passed is not taken.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.NOT_NOW).click()
    trial_page.page.get_by_role("button", name="Until a day I choose").first.click()
    trial_page.wait_for_writes(count=2)
    day = trial_page.page.get_by_label("Until which day?").first
    expect(day).to_have_attribute("type", "date")

    day.fill("2020-01-01")
    day.blur()
    expect(
        trial_page.page.get_by_text("Choose a day from tomorrow on.")
    ).to_be_visible()
    chosen = (date.today() + timedelta(days=20)).isoformat()
    day.fill(chosen)
    day.blur()
    trial_page.wait_for_writes(count=3)

    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback["detail"] == {"until": "day", "untilDay": chosen}
    trial_page.reload()
    expect(day).to_have_value(chosen)

    trial_page.page.get_by_role("button", name="Add more").first.click()
    trial_page.page.get_by_role("button", name="Until tomorrow").first.click()
    trial_page.wait_for_writes(count=4)
    expect(day).to_be_hidden()


# %% typed text


@pytest.mark.parametrize("is_leaving", [False, True])
def test_typed_text_is_saved_without_a_button(trial_page: TrialPage, is_leaving: bool):
    """
    Pausing is enough, and so is going to another application right after typing.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.NEEDED).click()
    trial_page.button(name=ButtonName.ADD_MORE).click()
    expect(trial_page.page.get_by_text(SAVED)).to_be_visible()
    trial_page.field(label=DOING_LABEL).press_sequentially("cooking")

    if is_leaving:
        trial_page.run(script=PageScript.HIDE)
    else:
        trial_page.pass_time(milliseconds=TYPING_PAUSE_MILLISECONDS)
    expect(trial_page.page.get_by_text("Saved", exact=True)).to_be_visible()

    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback["detail"] == {"doing": "cooking"}


@pytest.mark.parametrize("is_leaving_the_page", [False, True])
def test_leaving_a_field_or_the_page_saves_the_text_at_once(
    trial_page: TrialPage, is_leaving_the_page: bool
):
    """
    The save does not wait for the pause the page otherwise takes.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.NEEDED).click()
    trial_page.button(name=ButtonName.ADD_MORE).click()
    waiting = trial_page.page.get_by_text("Not saved yet")
    trial_page.field(label=DOING_LABEL).fill("cooking")
    expect(waiting).to_be_visible()

    if is_leaving_the_page:
        trial_page.run(script=PageScript.HIDE)
    else:
        trial_page.field(label=DOING_LABEL).blur()

    assert waiting.count() == 0


def test_typed_text_survives_another_choice(trial_page: TrialPage):
    """
    The text is out of sight while the choice does not ask for it, and comes back.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.NEEDED).click()
    trial_page.button(name=ButtonName.WOULD_HAVE_HELPED).click()
    instead = trial_page.field(label="What did you do instead? (optional)")
    instead.fill("guessed")
    trial_page.button(name=ButtonName.WAS_THERE).click()
    expect(instead).to_be_hidden()

    trial_page.button(name=ButtonName.WOULD_HAVE_HELPED).click()

    expect(instead).to_have_value("guessed")


def test_an_answer_given_again_after_its_undo_keeps_what_was_said(
    trial_page: TrialPage,
):
    """
    The undo may have been a slip, so the note is there again, and in sight.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.WRONG_PLACE).click()
    trial_page.button(name=ButtonName.ADD_MORE).click()
    note = trial_page.field(label="Note (optional)")
    note.fill("after the lamp")
    trial_page.button(name=ButtonName.UNDO).click()
    expect(note).to_be_hidden()

    trial_page.tap(name=ButtonName.WRONG_PLACE)

    expect(note).to_be_visible()
    expect(note).to_have_value("after the lamp")
    trial_page.wait_until(
        condition=lambda: (
            trial_page.database.only_document(collection=Collection.FEEDBACK)
            == {
                "item": "rec-a",
                "day": trial_page.database.the_list()["day"],
                "action": "wrong_rank",
                "detail": {"note": "after the lamp"},
            }
        )
    )


def test_a_note_never_stored_survives_the_undo_of_its_answer(trial_page: TrialPage):
    """
    Nothing arrived in the database, so only the page can give the note back.
    """
    trial_page.load()
    trial_page.database.write_refusal = Refusal.UNAVAILABLE
    trial_page.button(name=ButtonName.WRONG_PLACE).click()
    expect(trial_page.unsaved_bar()).to_be_visible()
    trial_page.tap(name=ButtonName.ADD_MORE)
    note = trial_page.field(label=NOTE_LABEL)
    note.fill("after the lamp")
    note.blur()
    trial_page.wait_for_writes(count=2)
    trial_page.wait_out_second_tap()
    trial_page.database.write_refusal = None
    trial_page.tap(name=ButtonName.UNDO)
    expect(trial_page.unsaved_bar()).to_be_hidden()

    trial_page.tap(name=ButtonName.WRONG_PLACE)

    expect(note).to_have_value("after the lamp")
    trial_page.wait_for_writes(count=3)
    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback["detail"] == {"note": "after the lamp"}


def test_a_note_typed_while_its_answer_is_undone_elsewhere_is_kept(
    trial_page: TrialPage,
):
    """
    There is no answer left to save it with, so it waits for the next one.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.WRONG_PLACE).click()
    trial_page.wait_for_writes(count=1)
    trial_page.button(name=ButtonName.ADD_MORE).click()
    trial_page.field(label=NOTE_LABEL).press_sequentially("after the lamp")
    (answer,) = trial_page.database.documents(collection=Collection.FEEDBACK).values()
    answer["undone"] = True
    trial_page.deliver_changes()
    trial_page.pass_time(milliseconds=TYPING_PAUSE_MILLISECONDS)

    trial_page.tap(name=ButtonName.WRONG_PLACE)

    expect(trial_page.field(label=NOTE_LABEL)).to_be_visible()
    trial_page.wait_until(
        condition=lambda: (
            trial_page.database.only_document(collection=Collection.FEEDBACK)["detail"]
            == {"note": "after the lamp"}
        )
    )


def test_a_note_kept_by_the_browser_waits_until_its_answer_is_read(device: Device):
    """
    After a crash, leaving the page before the answers arrive does not drop the note.
    """
    trial_page = device.new_tab().load()
    trial_page.button(name=ButtonName.WRONG_PLACE).click()
    trial_page.wait_for_writes(count=1)
    trial_page.button(name=ButtonName.ADD_MORE).click()
    trial_page.field(label=NOTE_LABEL).fill("after the lamp")
    kept = trial_page.run(script=PageScript.KEPT_TEXT)
    trial_page.page.close()
    documents = device.database.documents(collection=Collection.FEEDBACK)
    for answer in documents.values():
        answer["detail"] = {}
    device.database.unreadable_collections = {Collection.FEEDBACK: Refusal.UNAVAILABLE}

    crashed_page = device.new_tab().load()
    crashed_page.page.evaluate(PageScript.KEEP_TEXT.source, kept)
    crashed_page.reload()
    crashed_page.run(script=PageScript.HIDE)
    device.database.unreadable_collections = {}
    crashed_page.reload()

    expect(crashed_page.field(label=NOTE_LABEL)).to_have_value("after the lamp")


def test_having_done_it_replaces_having_put_it_off(trial_page: TrialPage):
    """
    An entry cannot be both.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.NOT_NOW).click()

    trial_page.button(name=ButtonName.DONE).click()

    expect(trial_page.button(name=ButtonName.DONE)).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(trial_page.button(name=ButtonName.NOT_NOW)).to_have_attribute(
        "aria-pressed", "false"
    )


def test_an_undo_by_keyboard_leaves_the_focus_at_its_entry(trial_page: TrialPage):
    """
    The button is gone, so the entry's title is read out instead.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.DONE).click()

    trial_page.button(name=ButtonName.UNDO).press("Enter")

    expect(trial_page.titles().first).to_be_focused()


def test_an_answers_button_names_its_entry(trial_page: TrialPage):
    """
    A screen reader hears which of the equal buttons it is on.
    """
    trial_page.load()

    for index, title in enumerate(trial_page.titles().all_inner_texts()):
        button = trial_page.page.get_by_role("button", name=ButtonName.DONE).nth(index)
        expect(button).to_have_accessible_description(title.replace("\n", " "))


def test_text_typed_as_a_new_list_is_shown_is_saved_for_the_old(trial_page: TrialPage):
    """
    Showing the new list first saves what was typed about the old one.
    """
    trial_page.load()
    day = trial_page.database.the_list()["day"]
    trial_page.button(name=ButtonName.NEEDED).click()
    trial_page.button(name=ButtonName.ADD_MORE).click()
    trial_page.field(label=DOING_LABEL).press_sequentially("cooking")
    trial_page.database.make_new_list(day="2031-03-05")
    trial_page.deliver_changes()

    trial_page.tap(name=ButtonName.NEW_LIST)
    expect(trial_page.titles()).to_have_count(1)
    trial_page.wait_for_writes(count=2)
    trial_page.page.get_by_text("What you said earlier (1)").click()

    expect(trial_page.page.locator("#earlier-entries")).to_contain_text("cooking")
    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert (feedback["day"], feedback["detail"]) == (day, {"doing": "cooking"})
