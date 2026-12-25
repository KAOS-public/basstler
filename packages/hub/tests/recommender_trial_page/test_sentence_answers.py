"""
Tests for the entries that ask the reader something and take one sentence as the answer.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Locator, expect

from .fake_database import Collection, Document
from .trial_page import ButtonName, TrialPage

QUESTION = "When did the drawer last stick, and how long did it take?"
"""
What the first entry asks here.
"""

SENTENCE = "Last week, for ten minutes."
"""
What the reader answers.
"""


@pytest.fixture
def asking_page(trial_page: TrialPage) -> TrialPage:
    """
    :return: The page whose first entry asks a question.
    """
    entry = trial_page.database.documents(collection="recommendations")["rec-a"]
    entry |= {"task_kind": "answer", "question": QUESTION}
    trial_page.load()
    return trial_page


def sentence_field(page: TrialPage) -> Locator:
    """
    :param page: A page whose first entry asks a question.
    :return: The field for its answer.
    """
    return page.field(label=QUESTION)


def answer_stored(page: TrialPage) -> Document:
    """
    :param page: A page.
    :return: The only answer to an entry its database holds.
    """
    return page.database.only_document(collection=Collection.FEEDBACK)


def test_a_question_is_answered_in_its_own_field(asking_page: TrialPage):
    """
    No button has to be tapped first, and the answer is there again after a reload.
    """
    field = sentence_field(asking_page)
    field.fill(SENTENCE)
    field.blur()
    asking_page.wait_for_writes(count=1)

    assert answer_stored(asking_page) == {
        "item": "rec-a",
        "day": asking_page.database.the_list()["day"],
        "action": "answer",
        "detail": {"note": SENTENCE},
    }
    asking_page.reload()
    expect(sentence_field(asking_page)).to_have_value(SENTENCE)


def test_a_question_cannot_be_said_to_be_done(asking_page: TrialPage):
    """
    Answering does not end the work it is about, so only putting it off is offered
    beside the field.
    """
    entry = asking_page.page.locator("#recommendations > li").first

    expect(entry.locator(".actions button:visible")).to_have_text([ButtonName.NOT_NOW])


def test_a_changed_sentence_replaces_the_first_one(asking_page: TrialPage):
    """
    One question has one answer.
    """
    field = sentence_field(asking_page)
    for text in ("Never.", SENTENCE):
        field.fill(text)
        field.blur()
    asking_page.wait_for_writes(count=2)

    assert answer_stored(asking_page)["detail"] == {"note": SENTENCE}


@pytest.mark.parametrize("is_emptied", [True, False])
def test_a_sentence_can_be_taken_back(asking_page: TrialPage, is_emptied: bool):
    """
    With the button, or by leaving nothing in the field.
    """
    field = sentence_field(asking_page)
    field.fill(SENTENCE)
    field.blur()
    asking_page.wait_for_writes(count=1)

    if is_emptied:
        field.fill("")
        field.blur()
    else:
        asking_page.tap(name=ButtonName.UNDO)
    asking_page.wait_for_writes(count=2)

    assert answer_stored(asking_page)["undone"] is True
    expect(field).to_have_value("")
