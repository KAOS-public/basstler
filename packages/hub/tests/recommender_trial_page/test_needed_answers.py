"""
Tests for questions of which some answers count only with a day or a sentence: how begun
work ends and what becomes of a goal.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Locator, expect

from .fake_database import Collection, Document, Refusal
from .trial_page import ButtonName, PagePart, TrialPage

ENDING = 0
"""
The place of the sample question about begun work, which proposes a day.
"""

PASSED_GOAL = 1
"""
The place of the sample question about a goal whose day has passed.
"""

FINISH = "Finish it by Friday 14 March"
"""
The answer that names a day.
"""

CLOSE = "Stop, and write what I learned"
"""
The answer that needs a sentence.
"""

LATER = "Put it back among the ideas"
"""
The answer that needs nothing.
"""

NEW_DAY = "It gets a new day"
"""
The answer that needs a day none is proposed for.
"""

DAY_LABEL = "By which day?"
"""
The label of the field for a day.
"""

SENTENCE_LABEL = "Write it in one sentence"
"""
The label of the field for a sentence.
"""

LEARNED = "Glue holds better than nails."
"""
What the reader learned.
"""

MOMENT_MILLISECONDS = 300
"""
Long enough for a page to do all it can with what it was given.
"""


def question(page: TrialPage, *, number: int) -> Locator:
    """
    :return: One of the questions shown.
    """
    return page.page.locator("#question-entries > li").nth(number)


def pick(page: TrialPage, *, name: str, number: int = ENDING) -> None:
    """
    Tap one of a question's answers.
    """
    page.wait_out_second_tap()
    question(page, number=number).get_by_role("button", name=name, exact=True).click()


def answer(page: TrialPage) -> Document:
    """
    :return: The one stored answer.
    """
    return page.database.only_document(collection=Collection.QUESTION_ANSWERS)


def expect_nothing_stored(page: TrialPage) -> None:
    """
    Give the page a moment, then check that it wrote nothing.
    """
    page.page.wait_for_timeout(MOMENT_MILLISECONDS)
    assert page.database.write_count == 0


# %% a day


def test_a_proposed_day_is_taken_with_one_tap_and_can_be_changed(
    further_page: TrialPage,
):
    """
    The day is a field of its own, never a text.
    """
    further_page.load()

    pick(further_page, name=FINISH)
    further_page.wait_for_writes(count=1)
    assert answer(further_page) == {"option": "finish", "day": "2031-03-14"}

    day = question(further_page, number=ENDING).get_by_label(DAY_LABEL)
    expect(day).to_have_attribute("type", "date")
    expect(day).to_have_value("2031-03-14")
    day.fill("2031-04-02")
    day.blur()
    further_page.wait_for_writes(count=2)
    assert answer(further_page) == {"option": "finish", "day": "2031-04-02"}


@pytest.mark.parametrize("day", ["2020-01-01", ""])
def test_an_answer_without_a_day_to_come_waits_for_one(
    further_page: TrialPage, day: str
):
    """
    It says what it lacks and is not taken for saved, also after a reload.
    """
    further_page.load()
    pick(further_page, name=NEW_DAY, number=PASSED_GOAL)
    shown = question(further_page, number=PASSED_GOAL)
    shown.get_by_label(DAY_LABEL).fill(day)
    shown.get_by_label(DAY_LABEL).blur()

    expect(shown).to_contain_text(f"Not saved yet: {NEW_DAY}")
    expect(shown).to_contain_text("Choose a day from today on.")
    expect_nothing_stored(further_page)
    expect(further_page.page.locator("#to-questions")).to_have_text("2 questions")
    further_page.reload()
    expect(shown).to_contain_text(f"Not saved yet: {NEW_DAY}")

    shown.get_by_label(DAY_LABEL).fill("2031-06-01")
    shown.get_by_label(DAY_LABEL).blur()
    further_page.wait_for_writes(count=1)
    assert answer(further_page) == {"option": "new_day", "day": "2031-06-01"}
    expect(shown).to_contain_text(f"Saved: {NEW_DAY}")


# %% a sentence


def test_stopping_work_waits_for_what_was_learned(further_page: TrialPage):
    """
    The sentence and the answer are stored together, and never one alone.
    """
    further_page.load()
    pick(further_page, name=CLOSE)
    shown = question(further_page, number=ENDING)

    expect(shown).to_contain_text(f"Not saved yet: {CLOSE}")
    expect(shown).to_contain_text("One sentence is needed.")
    expect_nothing_stored(further_page)
    shown.get_by_label(SENTENCE_LABEL).fill(LEARNED)
    shown.get_by_label(SENTENCE_LABEL).blur()

    further_page.wait_for_writes(count=1)
    assert answer(further_page) == {"option": "close", "note": LEARNED}
    expect(shown).to_contain_text(f"Saved: {CLOSE}")


def test_a_needed_sentence_cannot_be_emptied_again(further_page: TrialPage):
    """
    The stored one stays until there is another.
    """
    further_page.load()
    pick(further_page, name=CLOSE)
    sentence = question(further_page, number=ENDING).get_by_label(SENTENCE_LABEL)
    sentence.fill(LEARNED)
    sentence.blur()
    further_page.wait_for_writes(count=1)

    sentence.fill("")
    sentence.blur()
    further_page.page.wait_for_timeout(MOMENT_MILLISECONDS)

    expect(question(further_page, number=ENDING)).to_contain_text(
        "Not saved yet. One sentence is needed."
    )
    assert further_page.database.write_count == 1
    assert answer(further_page) == {"option": "close", "note": LEARNED}


def test_another_answer_takes_nothing_along_that_was_not_meant_for_it(
    further_page: TrialPage,
):
    """
    What was written to the first is there again when it is picked again.
    """
    further_page.load()
    pick(further_page, name=CLOSE)
    sentence = question(further_page, number=ENDING).get_by_label(SENTENCE_LABEL)
    sentence.fill(LEARNED)
    sentence.blur()
    further_page.wait_for_writes(count=1)

    pick(further_page, name=LATER)
    further_page.wait_for_writes(count=2)
    assert answer(further_page) == {"option": "later", "note": None}
    pick(further_page, name=FINISH)
    further_page.wait_for_writes(count=3)
    assert answer(further_page) == {
        "option": "finish",
        "day": "2031-03-14",
        "note": None,
    }

    pick(further_page, name=CLOSE)
    further_page.wait_for_writes(count=4)
    assert answer(further_page) == {"option": "close", "day": None, "note": LEARNED}


def test_undo_gives_up_an_answer_that_waits(further_page: TrialPage):
    """
    The answer given before it counts as before.
    """
    further_page.load()
    pick(further_page, name=LATER)
    further_page.wait_for_writes(count=1)
    pick(further_page, name=CLOSE)
    shown = question(further_page, number=ENDING)
    expect(shown).to_contain_text(f"Not saved yet: {CLOSE}")

    further_page.wait_out_second_tap()
    shown.get_by_role("button", name=ButtonName.UNDO).click()

    expect(shown).to_contain_text(f"Saved: {LATER}")
    assert further_page.database.write_count == 1
    assert answer(further_page) == {"option": "later"}


def test_a_question_stays_while_an_answer_to_it_waits(further_page: TrialPage):
    """
    The next day's question comes once it is saved or given up.
    """
    further_page.load()
    pick(further_page, name=CLOSE)
    question(further_page, number=ENDING).get_by_label(SENTENCE_LABEL).blur()
    stored = further_page.database.documents(collection=Collection.QUESTIONS)
    title = stored["question-finished"]["title"]
    stored["question-next"] = stored.pop("question-finished") | {"title": "Another"}

    further_page.deliver_changes()
    expect(question(further_page, number=ENDING)).to_contain_text(title)
    further_page.wait_out_second_tap()
    question(further_page, number=ENDING).get_by_role(
        "button", name=ButtonName.UNDO
    ).click()
    further_page.page.locator("#questions-title").focus()
    further_page.deliver_changes()

    expect(question(further_page, number=ENDING)).to_contain_text("Another")


def test_a_question_that_does_not_say_what_it_needs_is_asked_the_same_way(
    further_page: TrialPage,
):
    """
    Stopping work without a word on what was learned is never stored.
    """
    questions = further_page.database.documents(collection=Collection.QUESTIONS)
    for option in questions["question-finished"]["options"]:
        option.pop("needs", None)
    further_page.load()

    pick(further_page, name=CLOSE)

    expect(question(further_page, number=ENDING)).to_contain_text(
        "One sentence is needed."
    )
    expect_nothing_stored(further_page)


@pytest.mark.parametrize("kind", ["finished", "decision", "a_kind_to_come"])
@pytest.mark.parametrize("key", ["close", "stop", "ended", "dropped"])
def test_an_end_asks_for_its_sentence_in_every_kind_of_question(
    further_page: TrialPage, kind: str, key: str
):
    """
    It is never called optional, also where the question forgets to say it.
    """
    asked = further_page.database.documents(collection=Collection.QUESTIONS)[
        "question-finished"
    ]
    asked["kind"] = kind
    asked["options"] = [{"key": key, "text": CLOSE}]
    further_page.load()

    pick(further_page, name=CLOSE)

    shown = question(further_page, number=ENDING)
    expect(shown).to_contain_text("One sentence is needed.")
    expect(shown).not_to_contain_text("Saved: ")
    expect(shown).not_to_contain_text("(optional)")
    expect_nothing_stored(further_page)


@pytest.mark.parametrize("key", ["finish", "new_day", "other_day", "not_before"])
def test_a_day_is_chosen_in_a_date_field_in_every_kind_of_question(
    further_page: TrialPage, key: str
):
    """
    Also where the question forgets to say that it needs one.
    """
    asked = further_page.database.documents(collection=Collection.QUESTIONS)[
        "question-finished"
    ]
    asked["kind"] = "a_kind_to_come"
    asked["options"] = [{"key": key, "text": NEW_DAY}]
    del asked["proposed_day"]
    further_page.load()

    pick(further_page, name=NEW_DAY)

    day = question(further_page, number=ENDING).get_by_label(DAY_LABEL)
    expect(day).to_have_attribute("type", "date")
    expect_nothing_stored(further_page)


# %% saving


def test_a_failed_answer_is_given_up_without_losing_its_sentence(
    further_page: TrialPage,
):
    """
    It waits in its own field for the next try.
    """
    further_page.load()
    further_page.database.write_refusal = Refusal.INVALID_ARGUMENT
    pick(further_page, name=CLOSE)
    sentence = question(further_page, number=ENDING).get_by_label(SENTENCE_LABEL)
    sentence.fill(LEARNED)
    sentence.blur()
    expect(further_page.unsaved_bar()).to_be_visible()
    further_page.tap(name=ButtonName.DISCARD)
    expect(further_page.unsaved_bar()).to_be_hidden()
    further_page.database.write_refusal = None

    pick(further_page, name=CLOSE)
    further_page.wait_for_writes(count=2)

    assert answer(further_page) == {"option": "close", "note": LEARNED}


def test_the_kinds_of_question_are_told_in_words(further_page: TrialPage):
    """
    None of them blames the reader.
    """
    further_page.load()

    expect(further_page.page.locator("#question-entries .card-kind")).to_have_text(
        ["Finish it or stop it?", "The day of this goal has passed"]
    )


@pytest.mark.parametrize(
    ("kind", "words"),
    [
        ("real_date", "Is this day real?"),
        ("goal_cannot_be_met", "This goal cannot be ready in time"),
        ("what_learned", "What did you learn?"),
    ],
)
def test_a_question_about_a_day_says_what_it_is_about(
    further_page: TrialPage, kind: str, words: str
):
    """
    The other kinds are told in words as well.
    """
    questions = further_page.database.documents(collection=Collection.QUESTIONS)
    questions["question-finished"]["kind"] = kind
    further_page.load()

    expect(question(further_page, number=ENDING)).to_contain_text(words)


# %% when new ideas may come


def test_the_rule_for_new_ideas_is_a_setting_like_the_others(further_page: TrialPage):
    """
    It is in use and confirmed until the reader taps another.
    """
    further_page.load()
    further_page.open_part(part=PagePart.YOU)
    setting = further_page.page.locator("#setting-entries > li").last

    expect(setting).to_contain_text(
        "In use: One for each piece brought to an end, confirmed"
    )
    setting.get_by_role("button", name="Only for a goal").click()

    further_page.wait_for_writes(count=1)
    assert further_page.database.only_document(
        collection=Collection.SETTING_ANSWERS
    ) == {"value": "goals_only"}
