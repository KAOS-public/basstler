"""
Tests for how the trial page saves: when the database is slow, refuses, loses a reply or
is not there, and when two devices or tabs write at once.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from .fake_database import Availability, Collection, FakeDatabase, Refusal
from .trial_page import ButtonName, Device, PagePart, TrialPage

ONE_CHANGE = "1 change is not saved"
"""
How the bar about one failed change starts.
"""

SILENCE_MILLISECONDS = 11_000
"""
Longer than the page waits before it says that the database is slow.
"""

SHORT_WAIT_MILLISECONDS = 500
"""
Shorter than the page waits before it tries again by itself.
"""

# %% refused writes


def test_a_failed_answer_is_shown_and_saved_on_the_next_try(trial_page: TrialPage):
    """
    An answer the database refused stays on the page, over a reload too, and the page
    sends it again only when told to.
    """
    trial_page.load_unfolded()
    trial_page.database.write_refusal = Refusal.UNAVAILABLE
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.page.get_by_text("Not saved: ")).to_be_visible()
    expect(trial_page.unsaved_bar()).to_contain_text(ONE_CHANGE)
    assert trial_page.database.documents(collection=Collection.FEEDBACK) == {}

    trial_page.database.write_refusal = None
    write_count = trial_page.database.write_count
    trial_page.reload_unfolded()
    expect(trial_page.unsaved_bar()).to_contain_text(ONE_CHANGE)
    assert trial_page.database.write_count == write_count

    trial_page.try_again()
    expect(trial_page.unsaved_bar()).to_be_hidden()
    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback["action"] == "done"


def test_an_answer_undone_before_it_was_saved_is_never_stored(trial_page: TrialPage):
    """
    Once the database can be reached, there is nothing left to save or to ask about.
    """
    trial_page.load_unfolded()
    trial_page.database.write_refusal = Refusal.UNAVAILABLE
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.unsaved_bar()).to_contain_text(ONE_CHANGE)
    trial_page.database.write_refusal = None

    trial_page.tap(name=ButtonName.UNDO)

    expect(trial_page.button(name=ButtonName.DONE)).to_have_attribute(
        "aria-pressed", "false"
    )
    expect(trial_page.unsaved_bar()).to_be_hidden()
    assert trial_page.database.documents(collection=Collection.FEEDBACK) == {}


def test_an_answer_whose_reply_was_lost_is_undone_in_the_database(
    trial_page: TrialPage,
):
    """
    The page cannot know that the answer arrived, so its undo is sent as well.
    """
    trial_page.load_unfolded()
    trial_page.database.loses_replies = True
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.unsaved_bar()).to_contain_text(ONE_CHANGE)
    trial_page.database.loses_replies = False

    trial_page.tap(name=ButtonName.UNDO)
    expect(trial_page.unsaved_bar()).to_be_hidden()

    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback["undone"]


def test_a_failed_change_is_saved_once_the_database_can_be_reached(
    trial_page: TrialPage,
):
    """
    The reader need not ask for it; the page tries again after a while.
    """
    trial_page.load_unfolded()
    trial_page.database.write_refusal = Refusal.UNAVAILABLE
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.unsaved_bar()).to_contain_text(ONE_CHANGE)
    trial_page.database.write_refusal = None

    trial_page.pass_time(milliseconds=SILENCE_MILLISECONDS)
    trial_page.wait_for_writes(count=2)

    expect(trial_page.unsaved_bar()).to_be_hidden()
    assert list(trial_page.database.documents(collection=Collection.FEEDBACK))


def test_a_failed_change_is_saved_as_soon_as_the_connection_returns(
    trial_page: TrialPage,
):
    """
    The browser tells that it is online again, so the page need not wait.
    """
    trial_page.load_unfolded()
    trial_page.database.write_refusal = Refusal.UNAVAILABLE
    trial_page.device.context.set_offline(True)
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.unsaved_bar()).to_contain_text(ONE_CHANGE)
    trial_page.database.write_refusal = None

    trial_page.device.context.set_offline(False)
    trial_page.page.wait_for_timeout(SHORT_WAIT_MILLISECONDS)

    assert trial_page.database.finished_write_count == 2


def test_the_bar_does_not_catch_a_tap_as_it_appears(trial_page: TrialPage):
    """
    It lies over the page, so a tap at that moment was aimed at what it covers.
    """
    trial_page.load_unfolded()
    trial_page.database.write_refusal = Refusal.QUOTA_EXCEEDED
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.unsaved_bar()).to_be_visible()

    trial_page.button(name=ButtonName.DISCARD).click()

    expect(trial_page.unsaved_bar()).to_be_visible()


def test_a_full_storage_is_not_asked_again_and_can_be_given_up(trial_page: TrialPage):
    """
    No repetition makes room, so only the reader decides.
    """
    trial_page.load_unfolded()
    trial_page.database.write_refusal = Refusal.QUOTA_EXCEEDED
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.page.get_by_text("the storage is full")).to_be_visible()

    trial_page.pass_time(milliseconds=SILENCE_MILLISECONDS)
    trial_page.tap(name=ButtonName.DISCARD)

    expect(trial_page.unsaved_bar()).to_be_hidden()
    expect(trial_page.button(name=ButtonName.DONE)).to_have_attribute(
        "aria-pressed", "false"
    )
    assert trial_page.database.write_count == 1


def test_a_change_whose_document_is_gone_can_be_discarded(trial_page: TrialPage):
    """
    Trying again would never help, so the page offers a way out.
    """
    preferences = trial_page.database.documents(collection=Collection.PREFERENCES)
    preferences["one"] = {"text": "quiet kitchens", "direction": "more"}
    trial_page.load_unfolded()
    trial_page.open_part(part=PagePart.YOU)
    del preferences["one"]
    trial_page.page.locator("#preference-entries").get_by_role(
        "button", name="End"
    ).click()
    expect(trial_page.unsaved_bar()).to_contain_text(
        f"{ONE_CHANGE}. Trying again does not help: "
    )
    expect(trial_page.button(name=ButtonName.TRY_AGAIN)).to_be_hidden()

    trial_page.wait_out_second_tap()
    trial_page.button(name=ButtonName.DISCARD).click()

    expect(trial_page.unsaved_bar()).to_be_hidden()
    trial_page.reload_unfolded()
    expect(trial_page.unsaved_bar()).to_be_hidden()


# %% slow writes


def test_a_slow_save_is_named(trial_page: TrialPage):
    """
    The reader learns that the page has to stay open.
    """
    trial_page.load_unfolded()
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
    trial_page.load_unfolded()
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
    closed_page = device.new_tab().load_unfolded()
    device.database.holds_writes = True
    closed_page.button(name=ButtonName.WRONG_PLACE).click()
    closed_page.page.get_by_role("button", name="Should be lower").first.click()
    closed_page.page.close()
    device.database.holds_writes = False

    reopened_page = device.new_tab().load_unfolded()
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
    trial_page.load_unfolded()
    trial_page.database.loses_replies = True
    trial_page.button(name=ButtonName.DONE).click()
    expect(trial_page.unsaved_bar()).to_contain_text(ONE_CHANGE)

    trial_page.reload_unfolded()

    expect(trial_page.button(name=ButtonName.DONE)).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(trial_page.unsaved_bar()).to_be_hidden()


# %% stored answers the page has not read


def store_wrong_place(trial_page: TrialPage) -> None:
    """
    Store the answer another device gave to the first entry.
    """
    day = trial_page.database.the_list()["day"]
    trial_page.database.documents(collection=Collection.FEEDBACK)[
        f"{day}:rec-a:wrong_rank"
    ] = {
        "item": "rec-a",
        "day": day,
        "action": "wrong_rank",
        "detail": {"should": "lower", "note": "after the lamp"},
        "at": "2021-03-04T03:00:00Z",
    }


@pytest.mark.parametrize("is_read_from_a_copy", [False, True])
def test_a_tap_never_empties_an_answer_the_page_could_not_show(
    trial_page: TrialPage, is_read_from_a_copy: bool
):
    """
    With the answers out of reach, or only in an old copy, the document is read before
    it is written, and kept waiting while it cannot be read.
    """
    store_wrong_place(trial_page)
    stored = trial_page.database.only_document(collection=Collection.FEEDBACK)
    if is_read_from_a_copy:
        trial_page.database.cached_collections = {Collection.FEEDBACK: {}}
    else:
        trial_page.database.is_out_of_reach = True
        trial_page.database.unreadable_collections = {
            Collection.FEEDBACK: Refusal.UNAVAILABLE
        }
    trial_page.load_unfolded()

    trial_page.button(name=ButtonName.WRONG_PLACE).click()
    expect(trial_page.unsaved_bar()).to_contain_text(ONE_CHANGE)
    assert trial_page.database.write_count == 0
    trial_page.database.cached_collections = {}
    trial_page.database.is_out_of_reach = False
    trial_page.try_again()

    expect(trial_page.unsaved_bar()).to_be_hidden()
    assert trial_page.database.only_document(collection=Collection.FEEDBACK) == stored


def test_answers_that_could_not_be_read_are_asked_for_again(trial_page: TrialPage):
    """
    A listener that ended before it was set up is replaced by a new one.
    """
    store_wrong_place(trial_page)
    trial_page.database.unreadable_collections = {
        Collection.FEEDBACK: Refusal.UNAVAILABLE
    }
    trial_page.load_unfolded()
    expect(trial_page.page.get_by_text("cannot be read. Reload")).to_be_visible()

    trial_page.database.unreadable_collections = {}
    trial_page.pass_time(milliseconds=30_000)

    expect(trial_page.button(name=ButtonName.WRONG_PLACE)).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(trial_page.page.get_by_text("cannot be read. Reload")).to_have_count(0)


# %% two devices and two tabs


def test_trying_again_keeps_the_newer_answer_of_another_device(
    device: Device, other_device: Device
):
    """
    A failed pick gives way to the one made later elsewhere, and both notes are kept.
    """
    phone = device.new_tab().load_unfolded()
    phone.button(name=ButtonName.WRONG_PLACE).click()
    phone.button(name=ButtonName.ADD_MORE).click()
    expect(phone.page.get_by_text("Saved: ")).to_be_visible()
    device.database.write_refusal = Refusal.UNAVAILABLE
    phone.page.get_by_role("button", name="Should be lower").first.click()
    phone.field(label="Note (optional)").fill("after the lamp")
    phone.field(label="Note (optional)").blur()
    phone.wait_for_writes(count=3)
    expect(phone.unsaved_bar()).to_contain_text(ONE_CHANGE)
    device.database.write_refusal = None

    computer = other_device.new_tab().load_unfolded()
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
    first_tab, second_tab = device.new_tab().load_unfolded(), device.new_tab().load()
    device.database.write_refusal = Refusal.UNAVAILABLE
    first_tab.page.locator("#need-problem").fill("no timer")
    first_tab.button(name=ButtonName.DONE).click()
    expect(first_tab.unsaved_bar()).to_contain_text(ONE_CHANGE)
    second_tab.open_part(part=PagePart.YOU)
    second_tab.page.locator("#preference-text").fill("fewer lamps")
    second_tab.open_part(part=PagePart.TODAY)
    second_tab.button(name=ButtonName.NOT_NOW).click()
    expect(second_tab.unsaved_bar()).to_contain_text(ONE_CHANGE)
    first_tab.page.close()
    second_tab.page.close()

    reopened_tab = device.new_tab().load_unfolded()

    expect(reopened_tab.page.locator("#need-problem")).to_have_value("no timer")
    expect(reopened_tab.page.locator("#preference-text")).to_have_value("fewer lamps")
    expect(reopened_tab.unsaved_bar()).to_contain_text("2 changes are not saved")


@pytest.mark.parametrize("is_carried_by_the_viewer", [False, True])
def test_the_bar_tells_whether_an_unsaved_change_outlives_the_page(
    device: Device, is_carried_by_the_viewer: bool
):
    """
    A browser that keeps nothing for the page loses the change when the page closes.
    """
    if is_carried_by_the_viewer:
        device.let_viewer_carry_state()
    trial_page = device.new_tab().load_unfolded()
    device.database.write_refusal = Refusal.UNAVAILABLE
    trial_page.button(name=ButtonName.DONE).click()

    kept, lost = "Your text is kept here.", "it is lost if you close this page"
    expected, other = (lost, kept) if is_carried_by_the_viewer else (kept, lost)
    expect(trial_page.unsaved_bar()).to_contain_text(expected)
    expect(trial_page.unsaved_bar()).not_to_contain_text(other)


@pytest.mark.parametrize("is_carried_by_the_viewer", [False, True])
def test_unsent_text_survives_a_reload(device: Device, is_carried_by_the_viewer: bool):
    """
    Typed text and picked answers come back, from the browser or from the viewer.
    """
    if is_carried_by_the_viewer:
        device.let_viewer_carry_state()
    trial_page = device.new_tab().load_unfolded()
    form = trial_page.page.locator("#need-form")
    form.locator("#need-problem").fill("no timer")
    form.get_by_role("button", name="Hours").click()

    trial_page.reload_unfolded()

    expect(form.locator("#need-problem")).to_have_value("no timer")
    expect(form.get_by_role("button", name="Hours")).to_have_attribute(
        "aria-pressed", "true"
    )


# %% no database


def test_opening_the_page_writes_nothing(trial_page: TrialPage):
    """
    Reading the list leaves the database as it was.
    """
    trial_page.load_unfolded()
    expect(trial_page.titles()).to_have_count(3)

    assert trial_page.database.write_count == 0


def test_a_silent_database_is_named_after_a_while(trial_page: TrialPage):
    """
    A database that never answers is not left looking like one still loading.
    """
    trial_page.database.availability = Availability.SILENT
    trial_page.load_unfolded()
    late = trial_page.page.get_by_text("has not answered yet")
    expect(trial_page.page.get_by_text("Loading the list.")).to_be_visible()
    expect(late).to_have_count(0)

    trial_page.pass_time(milliseconds=SILENCE_MILLISECONDS)

    expect(late).to_be_visible()


def test_a_database_that_cannot_be_read_is_named(trial_page: TrialPage):
    """
    A list that cannot be read must not look like a day without one.
    """
    trial_page.database.unreadable_collections = dict.fromkeys(
        Collection, Refusal.REVOKED
    )
    trial_page.load_unfolded()

    expect(trial_page.page.get_by_text("cannot be read. Reload")).to_be_visible()


def test_a_database_that_turns_out_missing_late_is_named(trial_page: TrialPage):
    """
    The page can wait a minute before it is told that there is none.
    """
    trial_page.database.availability = Availability.SILENT
    trial_page.load_unfolded()

    trial_page.database.availability = Availability.MISSING
    trial_page.pass_time(milliseconds=SILENCE_MILLISECONDS)

    expect(trial_page.page.get_by_text("is not available here")).to_be_visible()


def test_a_copy_of_an_earlier_visit_says_so(trial_page: TrialPage):
    """
    An old list is not passed off as the newest, and the comparisons tell why they wait.
    """
    trial_page.database.cached_collections = FakeDatabase.with_samples().collections
    trial_page.load_unfolded()
    expect(trial_page.titles()).to_have_count(3)
    notice = trial_page.page.get_by_text("No connection. This is the list from 4 March")

    trial_page.pass_time(milliseconds=SILENCE_MILLISECONDS)
    expect(notice).to_be_visible()
    expect(trial_page.page.locator("#pair-empty")).to_contain_text("No connection.")

    trial_page.database.cached_collections = {}
    trial_page.deliver_changes()
    expect(notice).to_have_count(0)
    expect(trial_page.comparison_progress()).to_have_text("1 of 2")


def test_a_connection_lost_after_the_first_answer_is_named(trial_page: TrialPage):
    """
    A copy the database has not confirmed may be old, whatever came before it.
    """
    trial_page.load_unfolded()
    trial_page.pass_time(milliseconds=SILENCE_MILLISECONDS)
    notice = trial_page.page.get_by_text("No connection. This is the list from 4 March")
    expect(trial_page.comparison_progress()).to_have_text("1 of 2")
    expect(notice).to_have_count(0)

    trial_page.database.cached_collections = FakeDatabase.with_samples().collections
    trial_page.deliver_changes()

    expect(notice).to_be_visible()
    expect(trial_page.page.locator("#pair-empty")).to_contain_text("No connection.")
