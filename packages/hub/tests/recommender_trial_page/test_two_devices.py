"""
Tests for two devices of one reader that write before either has heard of the other.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from playwright.sync_api import expect

from .fake_database import Collection, Document
from .trial_page import ButtonName, Device, PagePart, TrialPage

NOTE_LABEL = "Note (optional)"
"""
The label of the text about an entry's place.
"""

MOMENT_MILLISECONDS = 300
"""
Long enough for a page to do all it can without another one.
"""

WRITTEN_AT = "2031-03-04T03:00:00Z"
"""
When the prepared documents were written.
"""

# %% devices


@dataclass(frozen=True, kw_only=True)
class TwoDevices:
    """
    The trial page open on two devices, neither of which is told what the other does.
    """

    phone: TrialPage
    """
    The page that acts without having heard of the other.
    """

    computer: TrialPage
    """
    The page that acts first.
    """


@pytest.fixture
def two_devices(device: Device, other_device: Device) -> TwoDevices:
    """
    :return: Both pages, loaded before either writes.
    """
    return TwoDevices(
        phone=device.new_tab().load_unfolded(),
        computer=other_device.new_tab().load_unfolded(),
    )


def answer_wrong_place(page: TrialPage) -> Document:
    """
    Say that the first entry should be lower, with a note.

    :return: The answer as it is stored.
    """
    page.button(name=ButtonName.WRONG_PLACE).click()
    page.page.get_by_role("button", name="Should be lower").first.click()
    page.button(name=ButtonName.ADD_MORE).click()
    page.field(label=NOTE_LABEL).fill("after the lamp")
    page.field(label=NOTE_LABEL).blur()
    detail = {"should": "lower", "note": "after the lamp"}
    feedback = page.database.documents(collection=Collection.FEEDBACK)
    page.wait_until(
        condition=lambda: detail in [each.get("detail") for each in feedback.values()]
    )
    return page.database.only_document(collection=Collection.FEEDBACK)


# %% answers


@pytest.mark.parametrize("is_given_a_copy", [False, True])
def test_the_same_answer_keeps_what_an_unheard_device_said(
    two_devices: TwoDevices, is_given_a_copy: bool
):
    """
    The phone's tap adds to the answer it does not know of, also when an old copy came
    after its first answer from the database.
    """
    phone, computer = two_devices.phone, two_devices.computer
    if is_given_a_copy:
        phone.database.cached_collections = {Collection.FEEDBACK: {}}
        phone.deliver_changes()
        phone.database.cached_collections = {}
    answer = answer_wrong_place(computer)

    phone.button(name=ButtonName.WRONG_PLACE).click()

    expect(phone.field(label=NOTE_LABEL)).to_have_value("after the lamp")
    assert phone.database.only_document(collection=Collection.FEEDBACK) == answer


def test_an_answer_given_again_keeps_the_note_of_an_unheard_undo(
    two_devices: TwoDevices,
):
    """
    The computer's note stays although its answer was taken back there.
    """
    phone, computer = two_devices.phone, two_devices.computer
    answer = answer_wrong_place(computer)
    write_count = computer.database.finished_write_count
    computer.tap(name=ButtonName.UNDO)
    computer.wait_for_writes(count=write_count + 1)

    phone.button(name=ButtonName.WRONG_PLACE).click()
    phone.wait_for_writes(count=write_count + 2)

    assert phone.database.only_document(collection=Collection.FEEDBACK) == answer


def test_a_comparison_keeps_the_answer_of_an_unheard_device(two_devices: TwoDevices):
    """
    The first answer to a comparison stands.
    """
    phone, computer = two_devices.phone, two_devices.computer
    computer.tap(name=ButtonName.LEFT)
    computer.wait_for_writes(count=1)

    phone.tap(name=ButtonName.RIGHT)
    expect(phone.comparison_progress()).to_have_text("2 of 2")
    phone.page.wait_for_timeout(MOMENT_MILLISECONDS)

    answer = phone.database.only_document(collection=Collection.PAIR_ANSWERS)
    assert answer["answer"] == "left"


def test_two_answers_at_the_same_moment_do_not_replace_each_other(
    two_devices: TwoDevices,
):
    """
    While the computer's answer is on its way, the phone's waits instead of being sent.
    """
    phone, computer = two_devices.phone, two_devices.computer
    phone.database.holds_writes = True
    computer.tap(name=ButtonName.LEFT)
    computer.wait_until(condition=lambda: computer.database.write_count == 1)

    phone.tap(name=ButtonName.RIGHT)
    phone.page.wait_for_timeout(MOMENT_MILLISECONDS)
    assert phone.database.write_count == 1
    phone.database.holds_writes = False
    phone.wait_until(condition=lambda: len(phone.database.documents_read) == 2)
    phone.page.wait_for_timeout(MOMENT_MILLISECONDS)

    answer = phone.database.only_document(collection=Collection.PAIR_ANSWERS)
    assert answer["answer"] == "left"


def test_a_comparison_only_claimed_elsewhere_is_still_asked(trial_page: TrialPage):
    """
    A device that went away between claiming and answering leaves an empty document.
    """
    claimed = trial_page.database.documents(collection=Collection.PAIR_ANSWERS)
    claimed["pair-secret-1"] = {}
    trial_page.load_unfolded()
    expect(trial_page.comparison_progress()).to_have_text("1 of 2")

    trial_page.button(name=ButtonName.LEFT).click()
    trial_page.wait_for_writes(count=1)

    answer = trial_page.database.only_document(collection=Collection.PAIR_ANSWERS)
    assert answer["answer"] == "left"


# %% needs and preferences


@pytest.mark.parametrize(
    ("collection", "part", "holder", "button", "change"),
    [
        (Collection.NEEDS, PagePart.TODAY, "#need-entries", "Undo", {"undone": True}),
        (
            Collection.PREFERENCES,
            PagePart.YOU,
            "#preference-entries",
            "End",
            {"ended": True},
        ),
    ],
)
def test_a_change_is_merged_into_what_an_unheard_device_stored(
    two_devices: TwoDevices,
    collection: Collection,
    part: PagePart,
    holder: str,
    button: str,
    change: Document,
):
    """
    The phone reads the document again before it changes it.
    """
    phone = two_devices.phone
    documents = phone.database.documents(collection=collection)
    entry = {"problem": "no timer", "text": "fewer lamps", "at": WRITTEN_AT}
    phone.page.clock.set_system_time(WRITTEN_AT)
    documents["one"] = dict(entry)
    phone.deliver_changes()
    documents["one"]["doing"] = "baking"

    phone.open_part(part=part)
    phone.page.locator(holder).get_by_role("button", name=button).click()
    phone.wait_for_writes(count=1)

    assert phone.database.documents_read == [f"{collection}/one"]
    stored = phone.database.only_document(collection=collection)
    expected = {name: value for name, value in entry.items() if name != "at"}
    assert stored == expected | {"doing": "baking"} | change


def test_a_new_entry_reads_its_document_before_it_is_stored(trial_page: TrialPage):
    """
    A reply lost on the way may have left it there already.

    No other device can create it, so it is not claimed, which would leave an empty
    document behind.
    """
    trial_page.load_unfolded()
    trial_page.page.locator("#need-problem").fill("no timer")
    trial_page.page.locator("#need-save").click()
    trial_page.open_part(part=PagePart.YOU)
    trial_page.page.locator("#preference-text").fill("fewer lamps")
    trial_page.page.locator("#preference-save").click()
    trial_page.wait_for_writes(count=2)

    stored = [
        f"{collection}/{identifier}"
        for collection in (Collection.NEEDS, Collection.PREFERENCES)
        for identifier in trial_page.database.documents(collection=collection)
    ]
    assert sorted(trial_page.database.documents_read) == sorted(stored)
    assert trial_page.database.leases == {}
