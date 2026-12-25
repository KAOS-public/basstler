"""
Tests for the trial page's comparisons: which one is asked, what an answer holds and how
its time is counted.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from playwright.sync_api import expect

from .fake_database import Collection, Document, Refusal
from .trial_page import ButtonName, PageScript, TrialPage

FIRST_PAIR, SECOND_PAIR = "pair-secret-1", "pair-secret-2"
"""
The newest set's comparisons, in order.
"""

READING_MILLISECONDS = 5_000
"""
How long the reader looks at a comparison.
"""

SLACK_MILLISECONDS = 2_500
"""
The most the test itself adds to a reading time.
"""


def answers_of(trial_page: TrialPage) -> dict[str, Document]:
    """
    :return: The stored answers by the comparison they answer.
    """
    return trial_page.database.documents(collection=Collection.PAIR_ANSWERS)


def look_at_comparison(trial_page: TrialPage) -> None:
    """
    Bring the comparison into view and let the page notice.
    """
    trial_page.page.locator("#comparisons-title").scroll_into_view_if_needed()
    trial_page.page.locator("#pair").scroll_into_view_if_needed()
    trial_page.page.wait_for_timeout(100)


# %% asking and answering


def test_the_newest_set_is_answered_one_by_one_and_undone(trial_page: TrialPage):
    """
    An answer brings the next comparison, and undoing it brings the last one back.
    """
    trial_page.load_unfolded()
    progress = trial_page.comparison_progress()
    expect(progress).to_have_text("1 of 2")
    trial_page.tap(name=ButtonName.LEFT)
    expect(progress).to_have_text("2 of 2")
    trial_page.tap(name=ButtonName.CANNOT_TELL)
    expect(progress).to_have_text("All 2 are answered.")
    trial_page.wait_for_writes(count=2)
    answers = answers_of(trial_page)
    assert {name: answer["answer"] for name, answer in answers.items()} == {
        FIRST_PAIR: "left",
        SECOND_PAIR: "cannot_tell",
    }

    trial_page.reload_unfolded()
    trial_page.tap(name=ButtonName.UNDO_COMPARISON)

    expect(progress).to_have_text("2 of 2")
    trial_page.wait_for_writes(count=3)
    assert "undone" not in answers[FIRST_PAIR]
    assert answers[SECOND_PAIR]["answer"] == "cannot_tell"
    assert answers[SECOND_PAIR]["undone"]


def test_an_undone_comparison_is_asked_again_and_counts_for_no_day(
    trial_page: TrialPage,
):
    """
    Its document stays, on this device as on another.
    """
    now = datetime.now(tz=UTC).isoformat()
    answers_of(trial_page)[FIRST_PAIR] = {"answer": "left", "at": now, "undone": True}
    trial_page.load_unfolded()
    expect(trial_page.comparison_progress()).to_have_text("1 of 2")
    expect(trial_page.button(name=ButtonName.UNDO_COMPARISON)).to_have_count(0)

    trial_page.tap(name=ButtonName.RIGHT)
    expect(trial_page.comparison_progress()).to_have_text("2 of 2")
    trial_page.wait_for_writes(count=1)

    answer = answers_of(trial_page)[FIRST_PAIR]
    assert (answer["answer"], answer["again"]) == ("right", True)
    assert "undone" not in answer


@pytest.mark.parametrize(
    ("name", "answer"), [(ButtonName.LEFT, "left"), (ButtonName.RIGHT, "right")]
)
def test_each_side_is_answered_by_its_own_button(
    trial_page: TrialPage, name: ButtonName, answer: str
):
    """
    The button below a side stands for that side.
    """
    trial_page.load_unfolded()

    trial_page.tap(name=name)
    expect(trial_page.comparison_progress()).to_have_text("2 of 2")

    trial_page.wait_for_writes(count=1)
    assert answers_of(trial_page)[FIRST_PAIR]["answer"] == answer


def test_a_double_tap_answers_one_comparison(trial_page: TrialPage):
    """
    The next comparison appears under the finger and must not be answered by it.
    """
    trial_page.load_unfolded()

    trial_page.button(name=ButtonName.LEFT).dblclick()
    expect(trial_page.comparison_progress()).to_have_text("2 of 2")

    trial_page.wait_for_writes(count=1)
    assert list(answers_of(trial_page)) == [FIRST_PAIR]


def test_a_double_tap_on_undo_takes_back_one_comparison(trial_page: TrialPage):
    """
    One undo is one answer.
    """
    trial_page.load_unfolded()
    for progress, name in [
        ("1 of 2", ButtonName.LEFT),
        ("2 of 2", ButtonName.LEFT),
    ]:
        expect(trial_page.comparison_progress()).to_have_text(progress)
        trial_page.tap(name=name)
    expect(trial_page.comparison_progress()).to_have_text("All 2 are answered.")

    trial_page.wait_out_second_tap()
    trial_page.button(name=ButtonName.UNDO_COMPARISON).dblclick()
    expect(trial_page.comparison_progress()).to_have_text("2 of 2")

    trial_page.wait_for_writes(count=3)
    stored = answers_of(trial_page)
    assert [name for name in stored if stored[name].get("undone")] == [SECOND_PAIR]


def test_a_new_set_waits_until_the_shown_one_is_answered(trial_page: TrialPage):
    """
    The comparison being read stays, and so does the undo of the last answer.
    """
    trial_page.load_unfolded()
    pairs = trial_page.database.documents(collection=Collection.PAIRS)
    pairs["newer"] = {
        "set": "secret-set-11",
        "order": 1,
        "left": {"title": "Wax the table"},
        "right": {"title": "Clean the pan"},
    }

    trial_page.deliver_changes()
    for progress in ("1 of 2", "2 of 2"):
        expect(trial_page.comparison_progress()).to_have_text(progress)
        trial_page.tap(name=ButtonName.LEFT)
    expect(trial_page.comparison_progress()).to_have_text("1 of 1")
    expect(trial_page.page.locator("#left-title")).to_have_text("Wax the table")

    trial_page.tap(name=ButtonName.UNDO_COMPARISON)
    expect(trial_page.comparison_progress()).to_have_text("2 of 2")


def new_set(*, name: str, count: int) -> dict[str, Document]:
    """
    :return: The comparisons of a set called *name*.
    """
    return {
        f"{name}-{order}": {
            "set": name,
            "order": order,
            "left": {"title": f"Side {order} of {name}"},
            "right": {"title": "Another side"},
        }
        for order in range(1, count + 1)
    }


def test_the_next_set_waits_behind_the_unfinished_one(trial_page: TrialPage):
    """
    Two sets written ahead are asked in their order, also after a reload.
    """
    pairs = trial_page.database.documents(collection=Collection.PAIRS)
    pairs.clear()
    pairs.update(new_set(name="set-9", count=2) | new_set(name="set-10", count=3))
    trial_page.load_unfolded()
    left = trial_page.page.locator("#left-title")
    expect(left).to_have_text("Side 1 of set-9")
    trial_page.tap(name=ButtonName.LEFT)
    trial_page.wait_for_writes(count=1)

    trial_page.reload_unfolded()
    expect(left).to_have_text("Side 2 of set-9")
    trial_page.tap(name=ButtonName.LEFT)

    expect(left).to_have_text("Side 1 of set-10")
    expect(trial_page.comparison_progress()).to_have_text("1 of 3")


def test_a_set_older_than_an_answered_one_is_not_asked(trial_page: TrialPage):
    """
    What was passed over stays so.
    """
    pairs = trial_page.database.documents(collection=Collection.PAIRS)
    pairs.update(new_set(name="secret-set-9", count=2))
    answered = {"answer": "left", "ms": 8_000, "at": "2031-03-04T03:00:00Z"}
    answers_of(trial_page).update({FIRST_PAIR: answered, SECOND_PAIR: answered})
    trial_page.load_unfolded()

    expect(trial_page.comparison_progress()).to_have_text("All 2 are answered.")


def test_twelve_comparisons_are_enough_for_a_day(trial_page: TrialPage):
    """
    The next ones wait for tomorrow, and the last answer can still be taken back.
    """
    pairs = trial_page.database.documents(collection=Collection.PAIRS)
    pairs.clear()
    pairs.update(new_set(name="set-1", count=12) | new_set(name="set-2", count=12))
    now = datetime.now(tz=UTC).isoformat()
    for order in range(1, 12):
        answers_of(trial_page)[f"set-1-{order}"] = {"answer": "left", "at": now}
    trial_page.load_unfolded()
    progress = trial_page.comparison_progress()
    expect(progress).to_have_text("12 of 12")

    trial_page.tap(name=ButtonName.LEFT)
    expect(progress).to_have_text("12 are enough for today. The next show tomorrow.")
    expect(trial_page.page.locator("#pair")).to_be_hidden()
    trial_page.wait_for_writes(count=1)

    trial_page.reload_unfolded()
    trial_page.tap(name=ButtonName.UNDO_COMPARISON)
    expect(progress).to_have_text("12 of 12")


def test_the_next_set_shows_on_the_day_after(trial_page: TrialPage):
    """
    Only the answers of the day itself count.
    """
    pairs = trial_page.database.documents(collection=Collection.PAIRS)
    pairs.clear()
    pairs.update(new_set(name="set-1", count=12) | new_set(name="set-2", count=12))
    yesterday = (datetime.now(tz=UTC) - timedelta(days=1)).isoformat()
    for order in range(1, 13):
        answers_of(trial_page)[f"set-1-{order}"] = {"answer": "left", "at": yesterday}
    trial_page.load_unfolded()

    expect(trial_page.comparison_progress()).to_have_text("1 of 12")
    expect(trial_page.page.locator("#left-title")).to_have_text("Side 1 of set-2")


def test_a_comparison_whose_words_change_starts_anew(trial_page: TrialPage):
    """
    A tap aimed at the old words does not count, nor does the time spent on them.
    """
    trial_page.load_unfolded()
    look_at_comparison(trial_page)
    trial_page.pass_time(milliseconds=READING_MILLISECONDS)
    pair = trial_page.database.documents(collection=Collection.PAIRS)[FIRST_PAIR]
    pair["left"]["title"] = "Oil the gate"

    trial_page.deliver_changes()
    trial_page.button(name=ButtonName.LEFT).click()
    assert trial_page.database.write_count == 0
    trial_page.tap(name=ButtonName.LEFT)
    trial_page.wait_for_writes(count=1)

    assert answers_of(trial_page)[FIRST_PAIR]["ms"] < SLACK_MILLISECONDS


def test_the_focus_moves_to_the_next_comparison(trial_page: TrialPage):
    """
    A screen reader reads out the new question, and the next key reaches its first side.
    """
    trial_page.load_unfolded()

    trial_page.button(name=ButtonName.RIGHT).press("Enter")

    expect(trial_page.comparison_progress()).to_have_text("2 of 2")
    expect(trial_page.page.locator("#pair-question")).to_be_focused()


def test_no_comparison_is_asked_from_a_copy_of_an_earlier_visit(trial_page: TrialPage):
    """
    Such a copy may miss the last answers and would ask for them again.
    """
    answered = {"answer": "left", "ms": 8_000, "at": "2031-03-04T03:00:00Z"}
    answers_of(trial_page).update({FIRST_PAIR: answered, SECOND_PAIR: answered})
    trial_page.database.cached_collections = {
        Collection.PAIR_ANSWERS: {FIRST_PAIR: answered}
    }
    trial_page.load_unfolded()
    expect(trial_page.titles()).to_have_count(3)
    expect(trial_page.page.locator("#pair")).to_be_hidden()

    trial_page.database.cached_collections = {}
    trial_page.deliver_changes()

    expect(trial_page.comparison_progress()).to_have_text("All 2 are answered.")


def test_a_failed_answer_never_replaces_a_stored_one(trial_page: TrialPage):
    """
    An answer given meanwhile on another device stands, whichever was first.
    """
    trial_page.load_unfolded()
    trial_page.database.write_refusal = Refusal.UNAVAILABLE
    trial_page.tap(name=ButtonName.LEFT)
    expect(trial_page.unsaved_bar()).to_be_visible()
    stored = {"answer": "right", "ms": 8_000, "at": "2021-03-04T03:00:00Z"}
    answers_of(trial_page)[FIRST_PAIR] = stored
    trial_page.database.write_refusal = None

    trial_page.deliver_changes()
    trial_page.tap(name=ButtonName.TRY_AGAIN)
    expect(trial_page.unsaved_bar()).to_be_hidden()
    trial_page.wait_out_second_tap()

    assert trial_page.database.write_count == 1
    assert answers_of(trial_page) == {FIRST_PAIR: stored}


def test_nothing_on_the_page_names_a_comparisons_set_or_identifier(
    trial_page: TrialPage,
):
    """
    Either could tell the reader which rule proposed which side.
    """
    trial_page.load_unfolded()
    expect(trial_page.comparison_progress()).to_have_text("1 of 2")

    assert "secret" not in trial_page.page.content()


# %% the reading time


def test_only_the_time_in_view_counts_and_each_comparison_starts_anew(
    trial_page: TrialPage,
):
    """
    Waiting folded away, or behind another application, is no reading.
    """
    trial_page.load()
    trial_page.pass_time(milliseconds=60_000)
    trial_page.open_part_of_today(title="A few comparisons")
    expect(trial_page.comparison_progress()).to_have_text("1 of 2")
    look_at_comparison(trial_page)
    trial_page.pass_time(milliseconds=READING_MILLISECONDS)
    trial_page.tap(name=ButtonName.LEFT)
    expect(trial_page.comparison_progress()).to_have_text("2 of 2")
    trial_page.run(script=PageScript.HIDE)
    trial_page.pass_time(milliseconds=60_000)
    trial_page.tap(name=ButtonName.LEFT)
    expect(trial_page.comparison_progress()).to_have_text("All 2 are answered.")

    trial_page.wait_for_writes(count=2)
    answers = answers_of(trial_page)
    first_time, second_time = answers[FIRST_PAIR]["ms"], answers[SECOND_PAIR]["ms"]
    assert 0 <= first_time - READING_MILLISECONDS < SLACK_MILLISECONDS
    assert second_time < SLACK_MILLISECONDS


def test_a_comparison_taller_than_the_screen_counts(trial_page: TrialPage):
    """
    Any visible part of it is enough.
    """
    pair = trial_page.database.documents(collection=Collection.PAIRS)[FIRST_PAIR]
    for side in ("left", "right"):
        pair[side]["text"] = "It creaks each morning when somebody leaves. " * 60
    trial_page.load_unfolded()
    look_at_comparison(trial_page)
    trial_page.pass_time(milliseconds=READING_MILLISECONDS)

    trial_page.tap(name=ButtonName.LEFT)
    expect(trial_page.comparison_progress()).to_have_text("2 of 2")

    trial_page.wait_for_writes(count=1)
    assert answers_of(trial_page)[FIRST_PAIR]["ms"] >= READING_MILLISECONDS


def test_typing_elsewhere_is_no_reading(trial_page: TrialPage):
    """
    The time stands still while the reader notes a need beside the comparison.
    """
    trial_page.load_unfolded()
    look_at_comparison(trial_page)
    field = trial_page.page.locator("#need-problem")
    for letter in "quiet":
        field.press_sequentially(letter)
        trial_page.pass_time(milliseconds=1_000)

    trial_page.tap(name=ButtonName.LEFT)
    expect(trial_page.comparison_progress()).to_have_text("2 of 2")

    trial_page.wait_for_writes(count=1)
    assert answers_of(trial_page)[FIRST_PAIR]["ms"] < SLACK_MILLISECONDS


def test_an_answer_given_after_an_undo_says_so(trial_page: TrialPage):
    """
    Its time holds only the second reading.
    """
    trial_page.load_unfolded()
    trial_page.tap(name=ButtonName.LEFT)
    expect(trial_page.comparison_progress()).to_have_text("2 of 2")
    trial_page.wait_for_writes(count=1)
    assert "again" not in answers_of(trial_page)[FIRST_PAIR]
    trial_page.tap(name=ButtonName.UNDO_COMPARISON)
    expect(trial_page.comparison_progress()).to_have_text("1 of 2")
    trial_page.wait_out_second_tap()

    trial_page.tap(name=ButtonName.RIGHT)
    expect(trial_page.comparison_progress()).to_have_text("2 of 2")

    trial_page.wait_for_writes(count=3)
    assert answers_of(trial_page)[FIRST_PAIR]["again"] is True
