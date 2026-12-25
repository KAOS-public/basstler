"""
Tests for what the reader writes on the trial page: the things that were missing and the
preferences.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from playwright.sync_api import Locator, expect

from .fake_database import Collection, Document, Refusal
from .trial_page import ButtonName, PagePart, TrialPage

WRITTEN_AT = "2031-03-04T03:00:0{second}Z"
"""
When the prepared entries were written, a second apart.
"""

# %% what was missing


@pytest.fixture
def need() -> Document:
    """
    :return: Everything the box for a missing thing can hold.
    """
    return {
        "problem": "The oven has no timer",
        "doing": "baking",
        "strength": "would_have_helped",
        "instead": "watched the clock",
        "cost": "minutes",
        "hasSolution": True,
        "solution": "kitchen timer",
        "readyBy": "2031-05-04",
    }


def write_need(trial_page: TrialPage, need: Document) -> Locator:
    """
    Fill in and save the whole box.

    :return: The rows of today's entries.
    """
    form = trial_page.page.locator("#need-form")
    form.locator("#need-problem").fill(need["problem"])
    form.locator("#need-doing").fill(need["doing"])
    form.get_by_role("button", name=ButtonName.WOULD_HAVE_HELPED).click()
    form.locator("#need-instead").fill(need["instead"])
    form.get_by_role("button", name="Minutes").click()
    form.locator("#need-has-solution").check()
    form.locator("#need-solution").fill(need["solution"])
    form.get_by_label("Does it have to be ready by a day? (optional)").fill(
        need["readyBy"]
    )
    form.locator("#need-save").click()
    entries = trial_page.page.locator("#need-entries li")
    expect(entries).to_contain_text([need["problem"]])
    return entries


def test_a_need_takes_only_the_problem_and_a_double_tap(
    trial_page: TrialPage, need: Document
):
    """
    Everything else may stay empty, and the second tap is no empty entry.
    """
    trial_page.load_unfolded()
    trial_page.page.locator("#to-need").click()
    expect(trial_page.page.locator("#need-problem")).to_be_focused()
    trial_page.page.keyboard.type(need["problem"])
    trial_page.page.locator("#need-save").dblclick()
    expect(trial_page.page.locator("#need-problem")).to_have_value("")
    expect(trial_page.unsaved_bar()).to_be_hidden()

    expect(trial_page.page.locator("#need-hint")).to_be_hidden()
    trial_page.wait_for_writes(count=1)
    assert trial_page.database.only_document(collection=Collection.NEEDS) == {
        "problem": need["problem"],
        "doing": "",
        "strength": None,
        "cost": None,
        "hasSolution": False,
    }


def test_a_full_need_is_listed_and_taken_back_into_the_form(
    trial_page: TrialPage, need: Document
):
    """
    Today's entries stay listed over a reload, and taking one back returns its text.
    """
    trial_page.load_unfolded()
    entries = write_need(trial_page, need)
    trial_page.wait_for_writes(count=1)
    assert trial_page.database.only_document(collection=Collection.NEEDS) == need

    trial_page.reload_unfolded()
    entries.get_by_role("button").click()

    expect(entries).to_have_count(0)
    expect(trial_page.page.locator("#need-instead")).to_have_value(need["instead"])
    trial_page.wait_for_writes(count=2)
    stored = trial_page.database.only_document(collection=Collection.NEEDS)
    assert stored == need | {"undone": True}


def test_a_need_taken_back_while_another_is_written_can_be_brought_back(
    trial_page: TrialPage, need: Document
):
    """
    The form keeps what is being written, so the taken back text needs its own undo.
    """
    trial_page.load_unfolded()
    entries = write_need(trial_page, need)
    trial_page.wait_out_second_tap()
    trial_page.page.locator("#need-doing").fill("frying")

    entries.get_by_role("button").click()
    expect(entries).to_have_count(0)
    expect(trial_page.page.locator("#need-doing")).to_have_value("frying")
    trial_page.wait_out_second_tap()
    trial_page.page.get_by_role("button", name="Bring it back").click()

    expect(entries).to_have_count(1)
    trial_page.wait_for_writes(count=3)
    assert trial_page.database.only_document(collection=Collection.NEEDS) == need


def test_a_failed_need_keeps_its_text(trial_page: TrialPage, need: Document):
    """
    What was written is still there to be saved or taken back into the form.
    """
    trial_page.load_unfolded()
    trial_page.database.write_refusal = Refusal.UNAVAILABLE
    entries = write_need(trial_page, need)
    expect(entries).to_contain_text(["Not saved: "])
    trial_page.wait_out_second_tap()

    entries.get_by_role("button").click()

    expect(entries).to_have_count(0)
    expect(trial_page.page.locator("#need-problem")).to_have_value(need["problem"])
    expect(trial_page.unsaved_bar()).to_be_hidden()


def test_a_need_whose_reply_was_lost_stays_one_document(
    trial_page: TrialPage, need: Document
):
    """
    Taken back and saved again, it replaces what had arrived after all.
    """
    trial_page.load_unfolded()
    trial_page.database.loses_replies = True
    entries = write_need(trial_page, need)
    expect(entries).to_contain_text(["Not saved: "])
    trial_page.database.loses_replies = False
    trial_page.wait_out_second_tap()

    entries.get_by_role("button").click()
    expect(trial_page.unsaved_bar()).to_be_hidden()
    trial_page.wait_out_second_tap()
    trial_page.page.locator("#need-problem").fill("The oven is slow")
    trial_page.page.locator("#need-save").click()
    trial_page.wait_for_writes(count=3)

    stored = trial_page.database.only_document(collection=Collection.NEEDS)
    assert stored == need | {"problem": "The oven is slow"}


def test_a_refused_need_goes_back_into_the_form(trial_page: TrialPage, need: Document):
    """
    Giving up the change does not give up the words.
    """
    trial_page.load_unfolded()
    trial_page.database.write_refusal = Refusal.INVALID_ARGUMENT
    entries = write_need(trial_page, need)
    expect(trial_page.unsaved_bar()).to_contain_text("it may not be saved here")

    trial_page.tap(name=ButtonName.DISCARD)

    expect(entries).to_have_count(0)
    expect(trial_page.unsaved_bar()).to_be_hidden()
    expect(trial_page.page.locator("#need-problem")).to_have_value(need["problem"])


def test_yesterdays_need_stays_in_sight(trial_page: TrialPage, need: Document):
    """
    One written just before midnight can still be taken back.
    """
    yesterday = datetime.now().astimezone() - timedelta(days=1)
    trial_page.database.documents(collection=Collection.NEEDS)["late"] = need | {
        "at": yesterday.isoformat()
    }
    trial_page.load_unfolded()

    trial_page.page.get_by_text("What you said earlier (1)").click()

    expect(trial_page.page.locator("#earlier-needs")).to_contain_text(need["problem"])


# %% preferences


def test_a_preference_is_added_ended_and_deleted_each_with_an_undo(
    trial_page: TrialPage,
):
    """
    Each step can be taken back, the last one first.
    """
    trial_page.load_unfolded()
    trial_page.open_part(part=PagePart.YOU)
    trial_page.page.locator("#preference-text").fill("quiet kitchens")
    trial_page.page.locator("#preference-area").select_option("side")
    trial_page.page.get_by_role("button", name="Less of this").click()
    trial_page.page.locator("#preference-save").click()
    active = trial_page.page.locator("#preference-entries li")
    undo = trial_page.page.locator("#preference-undo")
    expect(active).to_contain_text(["quiet kitchens"])
    trial_page.wait_for_writes(count=1)
    preference = {
        "text": "quiet kitchens",
        "area": "side",
        "direction": "less",
    }
    stored = trial_page.database.only_document
    assert stored(collection=Collection.PREFERENCES) == preference

    trial_page.reload_unfolded()
    trial_page.open_part(part=PagePart.YOU)
    active.get_by_role("button", name="End").click()
    expect(trial_page.page.get_by_text("Ended (1)")).to_be_visible()
    trial_page.wait_for_writes(count=2)
    assert stored(collection=Collection.PREFERENCES) == preference | {"ended": True}
    trial_page.wait_out_second_tap()
    undo.click()
    expect(active).to_have_count(1)
    trial_page.wait_out_second_tap()

    active.get_by_role("button", name="Delete").click()
    expect(active).to_have_count(0)
    trial_page.wait_for_writes(count=4)
    assert trial_page.database.documents(collection=Collection.PREFERENCES) == {}
    trial_page.wait_out_second_tap()
    undo.click()
    expect(active).to_have_count(1)
    trial_page.wait_for_writes(count=5)
    assert stored(collection=Collection.PREFERENCES) == preference


def test_a_preference_can_be_about_research_software(trial_page: TrialPage):
    """
    The choice names the area as the list does.
    """
    trial_page.load_unfolded()
    trial_page.open_part(part=PagePart.YOU)
    trial_page.page.locator("#preference-text").fill("fewer spoons")
    trial_page.page.locator("#preference-area").select_option(label="Research software")
    trial_page.page.locator("#preference-save").click()
    trial_page.wait_for_writes(count=1)

    expect(trial_page.page.locator("#preference-entries li")).to_contain_text(
        ["Research software"]
    )
    preference = trial_page.database.only_document(collection=Collection.PREFERENCES)
    assert preference["area"] == "research software"


def test_a_double_tap_deletes_one_preference_and_every_deletion_can_be_undone(
    trial_page: TrialPage,
):
    """
    The row that moves up under the finger stays, and deletions come back one by one.
    """
    stored = trial_page.database.documents(collection=Collection.PREFERENCES)
    names = ["first", "second", "third"]
    for second, name in enumerate(names):
        written_at = WRITTEN_AT.format(second=second)
        stored[name] = {"text": name, "direction": "more", "at": written_at}
    trial_page.load_unfolded()
    trial_page.open_part(part=PagePart.YOU)
    active = trial_page.page.locator("#preference-entries li")
    expect(active).to_have_count(3)

    active.first.get_by_role("button", name="Delete").dblclick()
    expect(active).to_have_count(2)
    trial_page.wait_for_writes(count=1)
    assert list(stored) == ["first", "second"]
    trial_page.wait_out_second_tap()
    active.first.get_by_role("button", name="Delete").click()
    expect(active).to_have_count(1)

    for count in (2, 3):
        trial_page.wait_out_second_tap()
        trial_page.page.locator("#preference-undo").click()
        expect(active).to_have_count(count)
    trial_page.wait_for_writes(count=4)
    assert sorted(stored) == names
