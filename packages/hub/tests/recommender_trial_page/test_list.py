"""
Tests for the trial page's list: which entries it shows, what it says about them and how
a new list takes its place.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from playwright.sync_api import expect

from .fake_database import Collection, FakeDatabase
from .trial_page import ButtonName, PageScript, TrialPage, Viewport

NEXT_DAY = "2031-03-05"
"""
The day after the sample list's.
"""

NEW_TITLE = "Wash the blue teapot"
"""
The title of the new list's one entry.
"""

# %% the shown entries


def test_only_the_entries_of_the_lists_day_are_shown_in_order(trial_page: TrialPage):
    """
    An entry of an earlier list stays in the database and off the page.
    """
    trial_page.load()
    entries = trial_page.database.documents(collection=Collection.RECOMMENDATIONS)

    expect(trial_page.titles()).to_have_text(
        [entries[name]["title"] for name in ["rec-a", "rec-b", "rec-c"]]
    )


def test_every_entry_of_the_total_is_accounted_for(trial_page: TrialPage):
    """
    The header says how many are not on the list, and a line below it why.
    """
    trial_page.load()

    expect(trial_page.page.locator("#counts")).to_have_text(
        "3 on today's list, 37 more open or waiting."
    )
    trial_page.page.get_by_text("Why 37 more are not on it").click()
    expect(trial_page.page.locator("#left-out-reasons li")).to_have_text(
        ["30 had no room today.", "5 handed over to someone else.", "2 put off by you."]
    )


def test_a_help_that_is_not_known_looks_like_a_gap(trial_page: TrialPage):
    """
    Not knowing whether something helps must not read as it helping little.
    """
    trial_page.load(viewport=Viewport.DESKTOP)
    helps = trial_page.page.locator("#recommendations > li").first.locator(".helps div")

    expect(helps).to_contain_text(["a lot", "some", "little", "not known"])
    assert helps.evaluate_all(PageScript.FILLED_STEPS.source) == [3, 2, 1, 0]
    expect(helps.nth(3).locator(".gap")).to_have_count(1)


def test_a_help_judged_as_none_is_no_gap(trial_page: TrialPage):
    """
    Having looked and found no help differs from never having looked.
    """
    trial_page.load(viewport=Viewport.DESKTOP)
    helps = (
        trial_page.page.locator("#recommendations > li").nth(1).locator(".helps div")
    )

    expect(helps).to_contain_text(["no help found", "little", "not known", "not known"])
    assert helps.evaluate_all(PageScript.FILLED_STEPS.source) == [0, 1, 0, 0]
    expect(helps.first.locator(".gap")).to_have_count(0)
    expect(helps.nth(2).locator(".gap")).to_have_count(1)


@pytest.mark.parametrize(
    ("age", "is_old"),
    [(timedelta(hours=35), False), (timedelta(hours=37), True)],
)
def test_an_old_list_says_so(trial_page: TrialPage, age: timedelta, is_old: bool):
    """
    A list older than a day and a half says how old it is.
    """
    trial_page.database.answer_everything_from(other=FakeDatabase.with_samples(age=age))
    trial_page.load()
    expect(trial_page.titles()).to_have_count(3)

    expect(trial_page.page.get_by_text("This list is 37 hours old")).to_have_count(
        int(is_old)
    )


# %% a new list


def test_a_new_list_waits_for_the_reader(trial_page: TrialPage):
    """
    A tap aimed at an entry still counts for that entry when a new list has arrived.
    """
    trial_page.load()
    day = trial_page.database.the_list()["day"]

    trial_page.database.make_new_list(day=NEXT_DAY)
    trial_page.deliver_changes()
    trial_page.tap(name=ButtonName.DONE)
    expect(trial_page.page.get_by_text("Saved: you did it")).to_be_visible()

    expect(trial_page.titles()).to_have_count(3)
    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert (feedback["item"], feedback["day"]) == ("rec-a", day)

    trial_page.tap(name=ButtonName.NEW_LIST)

    expect(trial_page.titles()).to_have_text([NEW_TITLE])
    expect(trial_page.button(name=ButtonName.NEW_LIST)).to_be_hidden()


def test_a_fresh_load_shows_the_newest_list_at_once(trial_page: TrialPage):
    """
    A copy of an earlier visit gives way to the database's answer without a question.
    """
    trial_page.database.cached_collections = FakeDatabase.with_samples().collections
    trial_page.database.make_new_list(day=NEXT_DAY)
    trial_page.load()
    expect(trial_page.titles()).to_have_count(3)

    trial_page.database.cached_collections = {}
    trial_page.deliver_changes()

    expect(trial_page.titles()).to_have_text([NEW_TITLE])
    expect(trial_page.button(name=ButtonName.NEW_LIST)).to_be_hidden()


def test_a_day_whose_entries_have_not_arrived_is_not_offered(trial_page: TrialPage):
    """
    The old list stays while the new one is still empty.
    """
    trial_page.load()

    trial_page.database.the_list()["day"] = NEXT_DAY
    trial_page.deliver_changes()

    expect(trial_page.titles()).to_have_count(3)
    expect(trial_page.button(name=ButtonName.NEW_LIST)).to_be_hidden()


def test_answers_to_the_earlier_list_stay_undoable(trial_page: TrialPage):
    """
    After a change of list, the answers to the last one are folded away below the new.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.page.get_by_text("Saved: you did it")).to_be_visible()
    trial_page.database.make_new_list(day=NEXT_DAY)
    trial_page.reload()
    expect(trial_page.titles()).to_have_text([NEW_TITLE])
    entries = trial_page.database.documents(collection=Collection.RECOMMENDATIONS)

    trial_page.page.get_by_text("What you said earlier (1)").click()
    earlier = trial_page.page.locator("#earlier-entries li")
    expect(earlier).to_contain_text(entries["rec-a"]["title"])
    earlier.get_by_role("button").click()

    expect(earlier).to_have_count(0)
    trial_page.wait_for_writes(count=2)
    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback["undone"]


def test_an_answer_to_an_entry_the_list_dropped_stays_undoable(trial_page: TrialPage):
    """
    A list remade on the same day may leave out what was already answered.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.page.get_by_text("Saved: you did it")).to_be_visible()
    entries = trial_page.database.documents(collection=Collection.RECOMMENDATIONS)
    del entries["rec-a"]
    trial_page.database.the_list()["shown"] = 2

    trial_page.reload()
    trial_page.page.get_by_text("What you said earlier (1)").click()
    trial_page.page.locator("#earlier-entries").get_by_role("button").click()
    trial_page.wait_for_writes(count=2)

    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback["undone"]


def test_a_list_still_being_written_is_not_shown(trial_page: TrialPage):
    """
    Fewer entries than the list says it has are not passed off as the list.
    """
    entries = trial_page.database.documents(collection=Collection.RECOMMENDATIONS)
    late_entry = entries.pop("rec-c")
    trial_page.load()
    expect(
        trial_page.page.get_by_text("The list is still being written")
    ).to_be_visible()
    expect(trial_page.titles()).to_have_count(0)

    entries["rec-c"] = late_entry
    trial_page.deliver_changes()

    expect(trial_page.titles()).to_have_count(3)


def test_a_reworded_entry_does_not_catch_a_tap(trial_page: TrialPage):
    """
    A shorter title moves the buttons, so a tap aimed at them before does not count.
    """
    trial_page.load()
    entries = trial_page.database.documents(collection=Collection.RECOMMENDATIONS)
    entries["rec-a"]["title"] = "Label jars"

    trial_page.deliver_changes()
    trial_page.button(name=ButtonName.DONE).click()

    assert trial_page.database.write_count == 0


def test_an_entry_kept_for_the_next_day_starts_without_an_answer(trial_page: TrialPage):
    """
    An answer counts for the day it was given on, also when the entry comes back.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.page.get_by_text("Saved: you did it")).to_be_visible()
    entries = trial_page.database.documents(collection=Collection.RECOMMENDATIONS)
    entries["rec-a"]["day"] = NEXT_DAY
    trial_page.database.the_list().update(day=NEXT_DAY, shown=1)

    trial_page.reload()

    expect(trial_page.titles()).to_have_text([entries["rec-a"]["title"]])
    expect(trial_page.button(name=ButtonName.DONE)).to_have_attribute(
        "aria-pressed", "false"
    )


def test_new_words_for_an_entry_leave_the_field_being_typed_in_alone(
    trial_page: TrialPage,
):
    """
    An entry that is only reworded changes in place, without the focus or the text.
    """
    trial_page.load()
    trial_page.button(name=ButtonName.WRONG_PLACE).click()
    trial_page.button(name=ButtonName.ADD_MORE).click()
    note = trial_page.field(label="Note (optional)")
    note.press_sequentially("half a sen")

    entries = trial_page.database.documents(collection=Collection.RECOMMENDATIONS)
    entries["rec-a"]["title"] = "Label every jar"
    trial_page.deliver_changes()
    expect(trial_page.titles().first).to_have_text("Label every jar")
    trial_page.page.keyboard.type("tence")

    expect(note).to_be_focused()
    expect(note).to_have_value("half a sentence")


# %% the footer


def test_the_footer_shows_what_the_list_says_of_itself(trial_page: TrialPage):
    """
    The page adds no claim of its own.
    """
    trial_page.load()

    expect(trial_page.page.locator("footer")).to_have_text(
        trial_page.database.the_list()["footer"]
    )


def test_a_list_without_a_footer_shows_none(trial_page: TrialPage):
    """
    No empty band is left where the footer would stand.
    """
    del trial_page.database.the_list()["footer"]
    trial_page.load()
    expect(trial_page.titles()).to_have_count(3)

    expect(trial_page.page.locator("footer")).to_be_hidden()
