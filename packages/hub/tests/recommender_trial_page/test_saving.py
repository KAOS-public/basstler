"""
Tests for how the trial page saves: when the database is slow, refuses, loses a reply or
is not there, and when two devices or tabs write at once.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from .fake_database import Availability, Collection
from .trial_page import ButtonName, Device, TrialPage

ONE_CHANGE = "1 change is not saved"
"""
How the bar about one failed change starts.
"""

SILENCE_MILLISECONDS = 11_000
"""
Longer than the page waits before it says that the database is slow.
"""

# %% refused writes


def test_a_failed_answer_is_shown_and_saved_on_the_next_try(trial_page: TrialPage):
    """
    An answer the database refused stays on the page, over a reload too, and the page
    sends it again only when told to.
    """
    trial_page.load()
    trial_page.database.refuses_writes = True
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.page.get_by_text("Not saved: ")).to_be_visible()
    expect(trial_page.unsaved_bar()).to_contain_text(ONE_CHANGE)
    assert trial_page.database.documents(collection=Collection.FEEDBACK) == {}

    trial_page.database.refuses_writes = False
    write_count = trial_page.database.write_count
    trial_page.reload()
    expect(trial_page.unsaved_bar()).to_contain_text(ONE_CHANGE)
    assert trial_page.database.write_count == write_count

    trial_page.try_again()
    expect(trial_page.unsaved_bar()).to_be_hidden()
    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback["action"] == "done"


def test_an_answer_undone_before_it_was_saved_is_forgotten(trial_page: TrialPage):
    """
    There is nothing left to save, so nothing is asked of the reader.
    """
    trial_page.load()
    trial_page.database.holds_writes = True
    trial_page.button(name=ButtonName.DONE).click()
    trial_page.button(name=ButtonName.UNDO).click()

    trial_page.database.refuses_writes = True
    trial_page.database.holds_writes = False

    expect(trial_page.button(name=ButtonName.DONE)).to_have_attribute(
        "aria-pressed", "false"
    )
    trial_page.page.wait_for_timeout(200)
    expect(trial_page.unsaved_bar()).to_be_hidden()
    assert trial_page.database.documents(collection=Collection.FEEDBACK) == {}


def test_a_change_whose_document_is_gone_can_be_discarded(trial_page: TrialPage):
    """
    Trying again would never help, so the page offers a way out.
    """
    preferences = trial_page.database.documents(collection=Collection.PREFERENCES)
    preferences["one"] = {"text": "quiet kitchens", "direction": "more"}
    trial_page.load()
    del preferences["one"]
    trial_page.page.locator("#preference-entries").get_by_role(
        "button", name="End"
    ).click()
    expect(trial_page.unsaved_bar()).to_contain_text(ONE_CHANGE)
    expect(trial_page.button(name=ButtonName.TRY_AGAIN)).to_be_hidden()

    trial_page.wait_out_second_tap()
    trial_page.button(name=ButtonName.DISCARD).click()

    expect(trial_page.unsaved_bar()).to_be_hidden()
    trial_page.reload()
    expect(trial_page.unsaved_bar()).to_be_hidden()


# %% slow writes


def test_a_slow_save_is_named(trial_page: TrialPage):
    """
    The reader learns that the page has to stay open.
    """
    trial_page.load()
    trial_page.database.holds_writes = True
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.unsaved_bar()).to_be_hidden()

    trial_page.pass_time(milliseconds=SILENCE_MILLISECONDS)

    expect(trial_page.unsaved_bar()).to_be_visible()
    expect(trial_page.unsaved_bar()).to_contain_text("Still saving")
    trial_page.database.holds_writes = False
    expect(trial_page.unsaved_bar()).to_be_hidden()


def test_one_document_gets_one_write_at_a_time(trial_page: TrialPage):
    """
    A pick made while the tap is still being saved waits for it.
    """
    trial_page.load()
    trial_page.database.holds_writes = True
    trial_page.button(name=ButtonName.NEEDED).click()
    trial_page.button(name=ButtonName.WAS_THERE).click()
    expect(trial_page.button(name=ButtonName.WAS_THERE)).to_have_attribute(
        "aria-pressed", "true"
    )

    trial_page.database.holds_writes = False
    trial_page.wait_for_writes(count=2)

    assert trial_page.database.overlapping_paths == set()
    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback["detail"]["strength"] == "was_there"


def test_a_save_cut_off_by_closing_the_page_is_offered_again(device: Device):
    """
    An answer still on its way when the page closes is not lost, nor is a pick after it.
    """
    closed_page = device.new_tab().load()
    device.database.holds_writes = True
    closed_page.button(name=ButtonName.WRONG_PLACE).click()
    closed_page.page.get_by_role("button", name="Should be lower").first.click()
    closed_page.page.close()
    device.database.holds_writes = False

    reopened_page = device.new_tab().load()
    expect(reopened_page.unsaved_bar()).to_contain_text(ONE_CHANGE)
    reopened_page.try_again()

    expect(reopened_page.unsaved_bar()).to_be_hidden()
    feedback = device.database.only_document(collection=Collection.FEEDBACK)
    assert (feedback["action"], feedback["detail"]) == (
        "wrong_rank",
        {"should": "lower"},
    )


def test_a_save_whose_reply_was_lost_is_not_asked_about_again(trial_page: TrialPage):
    """
    The database shows that it did arrive.
    """
    trial_page.load()
    trial_page.database.loses_replies = True
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.unsaved_bar()).to_contain_text(ONE_CHANGE)

    trial_page.reload()

    expect(trial_page.button(name=ButtonName.DONE)).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(trial_page.unsaved_bar()).to_be_hidden()


# %% two devices and two tabs


def test_trying_again_keeps_the_newer_answer_of_another_device(
    device: Device, other_device: Device
):
    """
    A failed pick gives way to the one made later elsewhere, and both notes are kept.
    """
    phone = device.new_tab().load()
    phone.button(name=ButtonName.WRONG_PLACE).click()
    phone.button(name=ButtonName.ADD_MORE).click()
    expect(phone.page.get_by_text("Saved: ")).to_be_visible()
    device.database.refuses_writes = True
    phone.page.get_by_role("button", name="Should be lower").first.click()
    phone.field(label="Note (optional)").fill("after the lamp")
    phone.field(label="Note (optional)").blur()
    expect(phone.unsaved_bar()).to_contain_text(ONE_CHANGE)
    device.database.refuses_writes = False

    computer = other_device.new_tab().load()
    computer.button(name=ButtonName.ADD_MORE).click()
    computer.page.get_by_role("button", name="Should be higher").first.click()
    computer.wait_until(
        condition=lambda: (
            device.database.only_document(collection=Collection.FEEDBACK)["detail"]
            == {"should": "higher"}
        )
    )

    phone.deliver_changes()
    phone.try_again()
    expect(phone.unsaved_bar()).to_be_hidden()

    feedback = device.database.only_document(collection=Collection.FEEDBACK)
    assert feedback["detail"] == {"should": "higher", "note": "after the lamp"}


def test_two_tabs_keep_each_others_unsent_text_and_answers(device: Device):
    """
    What one tab stores leaves alone what the other did.
    """
    first_tab, second_tab = device.new_tab().load(), device.new_tab().load()
    device.database.refuses_writes = True
    first_tab.page.locator("#need-problem").fill("no timer")
    first_tab.button(name=ButtonName.DONE).click()
    expect(first_tab.unsaved_bar()).to_contain_text(ONE_CHANGE)
    second_tab.page.locator("#preference-text").fill("fewer lamps")
    second_tab.button(name=ButtonName.NOT_NOW).click()
    expect(second_tab.unsaved_bar()).to_contain_text(ONE_CHANGE)
    first_tab.page.close()
    second_tab.page.close()

    reopened_tab = device.new_tab().load()

    expect(reopened_tab.page.locator("#need-problem")).to_have_value("no timer")
    expect(reopened_tab.page.locator("#preference-text")).to_have_value("fewer lamps")
    expect(reopened_tab.unsaved_bar()).to_contain_text("2 changes are not saved")


@pytest.mark.parametrize("is_carried_by_the_viewer", [False, True])
def test_unsent_text_survives_a_reload(device: Device, is_carried_by_the_viewer: bool):
    """
    Typed text and picked answers come back, from the browser or from the viewer.
    """
    if is_carried_by_the_viewer:
        device.let_viewer_carry_state()
    trial_page = device.new_tab().load()
    form = trial_page.page.locator("#need-form")
    form.locator("#need-problem").fill("no timer")
    form.get_by_role("button", name="Hours").click()

    trial_page.reload()

    expect(form.locator("#need-problem")).to_have_value("no timer")
    expect(form.get_by_role("button", name="Hours")).to_have_attribute(
        "aria-pressed", "true"
    )


# %% no database


def test_opening_the_page_writes_nothing(trial_page: TrialPage):
    """
    Reading the list leaves the database as it was.
    """
    trial_page.load()
    expect(trial_page.titles()).to_have_count(3)

    assert trial_page.database.write_count == 0


def test_a_silent_database_is_named_after_a_while(trial_page: TrialPage):
    """
    A database that never answers is not left looking like one still loading.
    """
    trial_page.database.availability = Availability.SILENT
    trial_page.load()
    late = trial_page.page.get_by_text("has not answered yet")
    expect(trial_page.page.get_by_text("Loading the list.")).to_be_visible()
    expect(late).to_have_count(0)

    trial_page.pass_time(milliseconds=SILENCE_MILLISECONDS)

    expect(late).to_be_visible()


def test_a_database_that_cannot_be_read_is_named(trial_page: TrialPage):
    """
    A list that cannot be read must not look like a day without one.
    """
    trial_page.database.refuses_reads = True
    trial_page.load()

    expect(trial_page.page.get_by_text("cannot be read. Reload")).to_be_visible()
