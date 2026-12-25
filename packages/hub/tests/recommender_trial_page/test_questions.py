"""
Tests for the daily page's questions: which are asked, and what one tap on an answer
does.
"""

from __future__ import annotations

from typing import Any

import pytest
from playwright.sync_api import Locator, expect

from .fake_database import Collection, Document, FakeDatabase, Refusal
from .trial_page import ButtonName, Device, TrialPage

FINISHED = "question-finished"
"""
The sample question that has a proof and takes a note.
"""

YES = "Yes, it is finished (recommended)"
"""
The recommended answer to it.
"""

NO = "No"
"""
Another answer to it.
"""

NOTE_LABEL = "Note (optional)"
"""
The label of the note to an answer.
"""

NEXT_DAY = "2031-03-05"
"""
The day after the sample questions'.
"""

MOMENT_MILLISECONDS = 300
"""
Long enough for a page to do all it can with what it was given.
"""


def question(page: TrialPage, *, number: int = 0) -> Locator:
    """
    :return: One of the questions shown.
    """
    return page.page.locator("#question-entries > li").nth(number)


def option(page: TrialPage, *, name: str, number: int = 0) -> Locator:
    """
    :return: The button giving one answer to the question.
    """
    return question(page, number=number).get_by_role("button", name=name, exact=True)


def answers(page: TrialPage) -> dict[str, Document]:
    """
    :return: The stored answers.
    """
    return page.database.documents(collection=Collection.QUESTION_ANSWERS)


# %% which questions


def test_the_questions_of_the_day_are_asked_with_their_proof(daily_page: TrialPage):
    """
    An earlier day's question is asked no more.
    """
    daily_page.load()
    stored = daily_page.database.documents(collection=Collection.QUESTIONS)

    expect(daily_page.page.locator("#question-entries h3")).to_have_text(
        [stored[name]["title"] for name in [FINISHED, "question-wanted"]]
    )
    proof = question(daily_page).get_by_role("link", name="See the proof")
    expect(question(daily_page)).to_contain_text(stored[FINISHED]["proof"]["text"])
    expect(proof).to_have_attribute("href", stored[FINISHED]["proof"]["url"])


def test_no_more_than_two_questions_are_asked(daily_page: TrialPage):
    """
    A third of the same day stays in the database.
    """
    stored = daily_page.database.documents(collection=Collection.QUESTIONS)
    stored["question-third"] = stored["question-wanted"] | {"order": 3}
    daily_page.load()

    expect(daily_page.page.locator("#question-entries > li")).to_have_count(2)


def test_a_list_whose_day_has_no_questions_asks_none(daily_page: TrialPage):
    """
    Those of the day before are not asked again.
    """
    stored = daily_page.database.documents(collection=Collection.QUESTIONS)
    for content in stored.values():
        content["day"] = "2031-03-03"
    daily_page.load()

    expect(daily_page.titles().first).to_be_visible()
    expect(daily_page.page.locator("#questions")).to_be_hidden()
    expect(daily_page.page.locator("#to-questions")).to_be_hidden()


def test_an_answer_to_an_earlier_question_can_be_undone_when_none_is_asked(
    daily_page: TrialPage,
):
    """
    The new list came without questions.
    """
    daily_page.load()
    option(daily_page, name=YES).click()
    daily_page.wait_for_writes(count=1)
    daily_page.database.make_new_list(day=NEXT_DAY)
    daily_page.deliver_changes()
    daily_page.tap(name=ButtonName.NEW_LIST)

    expect(daily_page.page.locator("#earlier-title")).to_have_text(
        "What you said earlier (1)"
    )


def test_the_header_counts_the_questions_still_open(daily_page: TrialPage):
    """
    The link leads to them and goes once all are answered.
    """
    daily_page.load()
    link = daily_page.page.locator("#to-questions")
    expect(link).to_have_text("2 questions")
    link.click()
    expect(daily_page.page.locator("#questions-title")).to_be_in_viewport()

    option(daily_page, name=YES).click()
    expect(link).to_have_text("1 question")
    option(daily_page, name="No, drop it", number=1).click()

    expect(link).to_be_hidden()


@pytest.mark.parametrize("proof", [None, {}, {"text": " "}, "it landed"])
def test_no_answer_is_recommended_without_proof_that_work_is_finished(
    daily_page: TrialPage, proof: Any
):
    """
    A plan that has not changed is no proof.
    """
    asked = daily_page.database.documents(collection=Collection.QUESTIONS)[FINISHED]
    asked["proof"] = proof
    daily_page.load()

    expect(option(daily_page, name="Yes, it is finished")).to_be_visible()
    expect(question(daily_page)).not_to_contain_text("(recommended)")


# %% one tap


def test_one_tap_answers_a_question_and_undo_takes_it_back(daily_page: TrialPage):
    """
    The answer survives a reload, and its undo leaves the document marked.
    """
    daily_page.load()
    option(daily_page, name=YES).click()
    expect(question(daily_page)).to_contain_text("Saved: Yes, it is finished")
    daily_page.wait_for_writes(count=1)
    only = daily_page.database.only_document
    assert only(collection=Collection.QUESTION_ANSWERS) == {"option": "yes"}
    assert set(answers(daily_page)[FINISHED]) == {"option", "at", "changedAt"}

    daily_page.reload()
    expect(option(daily_page, name=YES)).to_have_attribute("aria-pressed", "true")
    question(daily_page).get_by_role("button", name=ButtonName.UNDO).click()

    expect(option(daily_page, name=YES)).to_have_attribute("aria-pressed", "false")
    daily_page.wait_for_writes(count=2)
    assert only(collection=Collection.QUESTION_ANSWERS) == {
        "option": "yes",
        "undone": True,
    }
    daily_page.reload()
    expect(option(daily_page, name=YES)).to_have_attribute("aria-pressed", "false")


def test_another_option_replaces_the_answer(daily_page: TrialPage):
    """
    No undo is needed to change one's mind, and the note stays.
    """
    daily_page.load()
    option(daily_page, name=YES).click()
    question(daily_page).get_by_label(NOTE_LABEL).fill("the switch is new")
    question(daily_page).get_by_label(NOTE_LABEL).blur()
    daily_page.wait_for_writes(count=2)

    daily_page.wait_out_second_tap()
    option(daily_page, name=NO).click()
    daily_page.wait_for_writes(count=3)

    assert daily_page.database.only_document(
        collection=Collection.QUESTION_ANSWERS
    ) == {"option": "no", "note": "the switch is new"}


def test_an_answer_given_again_brings_its_note_back(daily_page: TrialPage):
    """
    An undo takes nothing away that was written.
    """
    daily_page.load()
    option(daily_page, name=YES).click()
    note = question(daily_page).get_by_label(NOTE_LABEL)
    note.fill("the switch is new")
    note.blur()
    daily_page.wait_for_writes(count=2)
    question(daily_page).get_by_role("button", name=ButtonName.UNDO).click()
    daily_page.wait_for_writes(count=3)
    daily_page.reload()

    option(daily_page, name=YES).click()
    daily_page.wait_for_writes(count=4)

    expect(note).to_have_value("the switch is new")
    assert daily_page.database.only_document(
        collection=Collection.QUESTION_ANSWERS
    ) == {"option": "yes", "note": "the switch is new"}


def test_only_a_question_that_takes_a_note_has_a_field_for_it(daily_page: TrialPage):
    """
    The field appears with the answer it belongs to.
    """
    daily_page.load()
    expect(question(daily_page).get_by_label(NOTE_LABEL)).to_be_hidden()

    option(daily_page, name=NO).click()
    option(daily_page, name="Yes, keep it", number=1).click()

    expect(question(daily_page).get_by_label(NOTE_LABEL)).to_be_visible()
    expect(question(daily_page, number=1).get_by_label(NOTE_LABEL)).to_be_hidden()


def test_an_answer_that_cannot_be_saved_says_so_and_is_kept(daily_page: TrialPage):
    """
    It goes the same careful way as an answer to the list.
    """
    daily_page.database.write_refusal = Refusal.UNAVAILABLE
    daily_page.load()
    option(daily_page, name=YES).click()
    expect(question(daily_page)).to_contain_text("Not saved: ")
    expect(daily_page.unsaved_bar()).to_contain_text("1 change is not saved")
    daily_page.reload()

    daily_page.database.write_refusal = None
    daily_page.tap(name=ButtonName.TRY_AGAIN)

    expect(question(daily_page)).to_contain_text("Saved: Yes, it is finished")
    assert answers(daily_page)[FINISHED]["option"] == "yes"


# %% other devices and other days


@pytest.mark.parametrize(
    ("other_option", "note"),
    [("yes", "seen from the garden"), ("no", None)],
)
def test_an_older_answer_adds_its_note_only_to_the_same_one(
    device: Device, other_device: Device, other_option: str, note: str | None
):
    """
    A phone that was offline does not replace what was answered later elsewhere.
    """
    device.database.answer_everything_from(other=FakeDatabase.with_daily_samples())
    device.database.write_refusal = Refusal.UNAVAILABLE
    phone = device.new_tab().load()
    option(phone, name=YES).click()
    question(phone).get_by_label(NOTE_LABEL).fill("seen from the garden")
    question(phone).get_by_label(NOTE_LABEL).blur()
    expect(phone.unsaved_bar()).to_be_visible()
    phone.reload()
    phone.database.write_refusal = None
    answers(phone)[FINISHED] = {
        "option": other_option,
        "at": "2099-01-01T00:00:00.000Z",
        "changedAt": "2099-01-01T00:00:00.000Z",
    }

    phone.tap(name=ButtonName.TRY_AGAIN)
    expect(phone.unsaved_bar()).to_be_hidden()

    stored = phone.database.only_document(collection=Collection.QUESTION_ANSWERS)
    assert stored == {"option": other_option} | ({"note": note} if note else {})


def test_two_devices_answering_at_once_leave_one_answer(
    device: Device, other_device: Device
):
    """
    The question's own name is its answer's, so the later tap changes the earlier.
    """
    device.database.answer_everything_from(other=FakeDatabase.with_daily_samples())
    phone, computer = device.new_tab().load(), other_device.new_tab().load()
    option(computer, name=YES).click()
    computer.wait_for_writes(count=1)

    option(phone, name=NO).click()
    phone.wait_for_writes(count=2)

    assert phone.database.only_document(collection=Collection.QUESTION_ANSWERS) == {
        "option": "no"
    }
    assert phone.database.leases.keys() == {f"question_answers/{FINISHED}"}


def test_the_next_days_questions_come_with_the_next_days_list(daily_page: TrialPage):
    """
    A question does not change under the finger, and the last answers stay undoable.
    """
    daily_page.load()
    option(daily_page, name=YES).click()
    daily_page.wait_for_writes(count=1)
    stored = daily_page.database.documents(collection=Collection.QUESTIONS)
    stored["question-next"] = stored["question-old"] | {"day": NEXT_DAY}
    daily_page.database.make_new_list(day=NEXT_DAY)
    daily_page.deliver_changes()
    expect(daily_page.page.locator("#question-entries > li")).to_have_count(2)

    daily_page.tap(name=ButtonName.NEW_LIST)
    expect(daily_page.page.locator("#question-entries h3")).to_have_text(
        [stored["question-old"]["title"]]
    )
    daily_page.wait_out_second_tap()
    daily_page.page.get_by_text("What you said earlier (1)").click()
    earlier = daily_page.page.locator("#earlier-questions li")
    expect(earlier).to_contain_text("Yes, it is finished")
    daily_page.wait_out_second_tap()
    earlier.get_by_role("button").click()

    expect(earlier).to_have_count(0)
    daily_page.wait_for_writes(count=2)
    assert answers(daily_page)[FINISHED]["undone"]


def test_a_reworded_question_does_not_catch_a_tap(daily_page: TrialPage):
    """
    An answer that took the place of another is not given by a tap meant for that one.
    """
    daily_page.load()
    daily_page.page.locator("#to-questions").click()
    daily_page.wait_out_second_tap()
    options = daily_page.database.documents(collection=Collection.QUESTIONS)[
        "question-wanted"
    ]["options"]
    options[0]["key"], options[1]["key"] = options[1]["key"], options[0]["key"]
    options[0]["text"], options[1]["text"] = "No, drop it", "Yes, keep it"
    spot = daily_page.spot_of(control=option(daily_page, name="Yes, keep it", number=1))

    daily_page.deliver_changes()
    daily_page.tap_spot(spot=spot)
    daily_page.page.wait_for_timeout(MOMENT_MILLISECONDS)

    assert daily_page.database.write_count == 0


def test_questions_that_come_before_their_list_wait_for_it(daily_page: TrialPage):
    """
    The shown ones stay until the reader asks for the new list.
    """
    daily_page.load()
    stored = daily_page.database.documents(collection=Collection.QUESTIONS)
    stored["question-next"] = stored["question-old"] | {"day": NEXT_DAY}

    daily_page.deliver_changes()
    daily_page.page.wait_for_timeout(MOMENT_MILLISECONDS)

    expect(daily_page.page.locator("#question-entries > li")).to_have_count(2)
