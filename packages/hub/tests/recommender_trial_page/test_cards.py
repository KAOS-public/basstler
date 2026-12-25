"""
Tests for the answers to questions, findings and settings: what a closed page, another
device or news that arrives meanwhile must not take from them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest
from playwright.sync_api import Locator, expect

from .fake_database import Collection, Document, FakeDatabase, Refusal
from .trial_page import ButtonName, Device, PagePart, PageScript, TrialPage

NOTE_LABEL = "Note (optional)"
"""
The label of the note to an answer.
"""

HALF_A_THOUGHT = "half a thought"
"""
A note whose writer was interrupted.
"""

NEXT_WEEK = "2031-03-10"
"""
The week after the newest sample finding's.
"""

MOMENT_MILLISECONDS = 300
"""
Long enough for a page to do all it can with what it was given.
"""

TYPING_PAUSE_MILLISECONDS = 900
"""
A little more than the page waits before it saves what was typed.
"""

MINUTE_MILLISECONDS = 60_000
"""
By how much one device answers later than the other.
"""

FAR_FUTURE = "2099-01-01T00:00:00.000Z"
"""
When a prepared answer was given that is later than any of the page's.
"""

# %% the cards


@dataclass(frozen=True, kw_only=True)
class Card:
    """
    One sample question, finding or setting and two of its answers.
    """

    part: PagePart
    """
    The page's part it is in.
    """

    holder: str
    """
    The selector of the element showing it.
    """

    collection: Collection
    """
    Where its answer is stored.
    """

    identifier: str
    """
    The identifier it shares with its answer.
    """

    field_name: str
    """
    The field of the answer holding what was picked.
    """

    first: str
    """
    The button of one answer.
    """

    first_value: Any
    """
    What that button stores.
    """

    second: str
    """
    The button of another answer.
    """

    second_value: Any
    """
    What the other button stores.
    """

    def element(self, *, page: TrialPage) -> Locator:
        """
        :return: The card on *page*.
        """
        return page.page.locator(self.holder).first

    def button(self, *, page: TrialPage, name: str) -> Locator:
        """
        :return: The card's button called *name*.
        """
        return self.element(page=page).get_by_role("button", name=name, exact=True)

    def note(self, *, page: TrialPage) -> Locator:
        """
        :return: The field for the note to its answer.
        """
        return self.element(page=page).get_by_label(NOTE_LABEL)

    def tap(self, *, page: TrialPage, name: str) -> None:
        """
        Tap one of the card's buttons and wait until the database has answered.
        """
        page.wait_out_second_tap()
        count = page.database.finished_write_count + 1
        self.button(page=page, name=name).click()
        page.wait_for_writes(count=count)

    def documents(self, *, page: TrialPage) -> dict[str, Document]:
        """
        :return: The stored answers of its kind.
        """
        return page.database.documents(collection=self.collection)

    def answer(self, *, page: TrialPage) -> Document:
        """
        :return: The one stored answer of its kind, without its times.
        """
        return page.database.only_document(collection=self.collection)


QUESTION = Card(
    part=PagePart.TODAY,
    holder="#question-entries > li",
    collection=Collection.QUESTION_ANSWERS,
    identifier="question-finished",
    field_name="option",
    first="Yes, it is finished (recommended)",
    first_value="yes",
    second="No",
    second_value="no",
)
"""
The sample question about a lamp.
"""

FINDING = Card(
    part=PagePart.YOU,
    holder="#finding-holder",
    collection=Collection.FINDING_ANSWERS,
    identifier="finding-new",
    field_name="answer",
    first="That is right",
    first_value="right",
    second="That is wrong",
    second_value="wrong",
)
"""
The newest sample finding.
"""

SETTING = Card(
    part=PagePart.YOU,
    holder="#setting-entries > li",
    collection=Collection.SETTING_ANSWERS,
    identifier="tools_most_share",
    field_name="value",
    first="20%",
    first_value=0.2,
    second="40%",
    second_value=0.4,
)
"""
The sample setting nobody has confirmed.
"""

CARDS = {"question": QUESTION, "finding": FINDING, "setting": SETTING}
"""
A sample of each kind of card, by the kind's name.
"""

every_card = pytest.mark.parametrize("card", CARDS.values(), ids=CARDS.keys())
"""
Runs a test once for each kind of card.
"""

every_card_with_a_note = pytest.mark.parametrize(
    "card", [QUESTION, FINDING], ids=["question", "finding"]
)
"""
Runs a test once for each kind of card that takes a note.
"""


def add_next(*, database: FakeDatabase, card: Card) -> str:
    """
    Store the question or finding that takes the place of *card*.

    :return: Its title.
    """
    title = "Water the fern by the door"
    if card is FINDING:
        findings = database.documents(collection=Collection.FINDINGS)
        findings["finding-next"] = findings[card.identifier] | {
            "week": NEXT_WEEK,
            "title": title,
        }
        return title
    questions = database.documents(collection=Collection.QUESTIONS)
    questions["question-next"] = questions.pop(card.identifier) | {"title": title}
    return title


@pytest.fixture
def phone(device: Device) -> TrialPage:
    """
    :return: The daily page, loaded on the reader's phone.
    """
    device.database.answer_everything_from(other=FakeDatabase.with_daily_samples())
    return device.new_tab().load()


@pytest.fixture
def computer(phone: TrialPage, other_device: Device) -> TrialPage:
    """
    :return: The same page, loaded on the reader's computer.
    """
    return other_device.new_tab().load()


# %% a page that goes away


@every_card_with_a_note
def test_a_note_cut_off_by_a_crash_neither_stops_the_page_nor_is_lost(
    phone: TrialPage, card: Card
):
    """
    The page is killed before it could save, so only the browser still has the text.
    """
    phone.open_part(part=card.part)
    card.tap(page=phone, name=card.first)
    card.note(page=phone).fill(HALF_A_THOUGHT)
    kept = phone.run(script=PageScript.KEPT_TEXT)
    phone.page.close()
    card.documents(page=phone)[card.identifier].pop("note", None)
    reopened = phone.device.new_tab().load()
    reopened.page.evaluate(PageScript.KEEP_TEXT.source, kept)
    write_count = reopened.database.write_count
    reopened.reload()

    reopened.open_part(part=card.part)
    expect(card.note(page=reopened)).to_have_value(HALF_A_THOUGHT)
    expect(SETTING.element(page=reopened)).to_be_attached()
    assert reopened.database.write_count == write_count

    card.tap(page=reopened, name="Save it")
    assert card.answer(page=reopened) == {
        card.field_name: card.first_value,
        "note": HALF_A_THOUGHT,
    }


@pytest.mark.parametrize("leaves_the_field", [True, False])
@every_card_with_a_note
def test_news_does_not_take_the_place_of_a_card_that_is_typed_into(
    phone: TrialPage, card: Card, leaves_the_field: bool
):
    """
    The next one comes once the reader has left the field, and nothing typed is lost.
    """
    phone.open_part(part=card.part)
    title = card.element(page=phone).get_by_role("heading").first.inner_text()
    card.tap(page=phone, name=card.second)
    note = card.note(page=phone)
    note.fill(HALF_A_THOUGHT[:-3])
    next_title = add_next(database=phone.database, card=card)

    phone.deliver_changes()
    expect(note).to_be_focused()
    expect(card.element(page=phone)).to_contain_text(title)
    note.fill(HALF_A_THOUGHT)
    count = phone.database.finished_write_count + 1
    if not leaves_the_field:
        phone.pass_time(milliseconds=TYPING_PAUSE_MILLISECONDS)
        phone.wait_for_writes(count=count)
    note.blur()
    phone.wait_for_writes(count=count)
    phone.deliver_changes()

    expect(card.element(page=phone)).to_contain_text(next_title)
    assert card.answer(page=phone) == {
        card.field_name: card.second_value,
        "note": HALF_A_THOUGHT,
    }
    phone.open_part(part=SETTING.part)
    SETTING.tap(page=phone, name=SETTING.first)
    assert SETTING.answer(page=phone) == {SETTING.field_name: SETTING.first_value}


def test_an_earlier_finding_can_still_be_answered(phone: TrialPage):
    """
    The next one takes its place, not its buttons.
    """
    phone.open_part(part=FINDING.part)
    FINDING.tap(page=phone, name=FINDING.first)
    FINDING.button(page=phone, name=FINDING.first).blur()
    add_next(database=phone.database, card=FINDING)
    phone.deliver_changes()
    phone.wait_out_second_tap()
    phone.page.get_by_text("Earlier (2)").click()
    earlier = phone.page.locator("#finding-earlier > li").first
    expect(earlier).to_contain_text(f"Saved: {FINDING.first}")

    phone.wait_out_second_tap()
    earlier.get_by_role("button", name=FINDING.second).click()
    phone.wait_for_writes(count=2)

    assert FINDING.answer(page=phone) == {FINDING.field_name: FINDING.second_value}


def test_news_does_not_move_an_earlier_finding_that_is_typed_into(phone: TrialPage):
    """
    The next one comes once the reader has left the field.
    """
    phone.open_part(part=FINDING.part)
    phone.page.get_by_text("Earlier (1)").click()
    earlier = phone.page.locator("#finding-earlier > li")
    earlier.get_by_role("button", name=FINDING.first).click()
    note = earlier.get_by_label(NOTE_LABEL)
    note.fill(HALF_A_THOUGHT)
    add_next(database=phone.database, card=FINDING)

    phone.deliver_changes()
    expect(note).to_be_focused()
    expect(earlier).to_have_count(1)

    note.blur()
    phone.deliver_changes()
    expect(earlier).to_have_count(2)


@every_card_with_a_note
def test_giving_up_a_failed_answer_keeps_its_note_to_be_saved_again(
    phone: TrialPage, card: Card
):
    """
    The bar said that the text is kept.
    """
    phone.database.write_refusal = Refusal.UNAVAILABLE
    phone.open_part(part=card.part)
    card.button(page=phone, name=card.first).click()
    card.note(page=phone).fill(HALF_A_THOUGHT)
    card.note(page=phone).blur()
    phone.page.wait_for_timeout(MOMENT_MILLISECONDS)
    phone.tap(name=ButtonName.DISCARD)
    expect(phone.unsaved_bar()).to_be_hidden()
    phone.database.write_refusal = None

    card.tap(page=phone, name=card.second)
    phone.page.wait_for_timeout(MOMENT_MILLISECONDS)

    assert card.answer(page=phone) == {
        card.field_name: card.second_value,
        "note": HALF_A_THOUGHT,
    }


@every_card_with_a_note
def test_undoing_an_answer_that_never_arrived_keeps_its_note(
    phone: TrialPage, card: Card
):
    """
    The next answer takes it along, though the database never saw it.
    """
    phone.database.write_refusal = Refusal.UNAVAILABLE
    phone.open_part(part=card.part)
    card.button(page=phone, name=card.first).click()
    card.note(page=phone).fill(HALF_A_THOUGHT)
    card.note(page=phone).blur()
    phone.wait_out_second_tap()
    card.button(page=phone, name=ButtonName.UNDO).click()
    expect(card.note(page=phone)).to_be_hidden()
    phone.database.write_refusal = None

    phone.wait_out_second_tap()
    card.button(page=phone, name=card.second).click()
    expect(card.element(page=phone)).to_contain_text(f"Saved: {card.second}")
    expect(phone.unsaved_bar()).to_be_hidden()

    assert card.answer(page=phone) == {
        card.field_name: card.second_value,
        "note": HALF_A_THOUGHT,
    }


# %% two devices


@every_card
def test_an_answer_after_an_undo_elsewhere_counts(
    phone: TrialPage, computer: TrialPage, card: Card
):
    """
    The phone still shows the answer the computer took back, and picks another one.
    """
    phone.open_part(part=card.part)
    computer.open_part(part=card.part)
    card.tap(page=phone, name=card.first)
    computer.deliver_changes()
    card.tap(page=computer, name=ButtonName.UNDO)

    card.button(page=phone, name=card.second).click()
    phone.page.wait_for_timeout(MOMENT_MILLISECONDS)

    expect(phone.unsaved_bar()).to_be_hidden()
    assert card.answer(page=phone) == {card.field_name: card.second_value}
    expect(card.element(page=phone)).to_contain_text("Saved: ")


@every_card
def test_an_answer_whose_document_is_gone_is_stored_whole(phone: TrialPage, card: Card):
    """
    Whoever tidied it away does not keep the reader from answering.
    """
    phone.open_part(part=card.part)
    card.tap(page=phone, name=card.first)
    documents = card.documents(page=phone)
    del documents[card.identifier]

    card.button(page=phone, name=card.second).click()
    phone.page.wait_for_timeout(MOMENT_MILLISECONDS)

    expect(phone.unsaved_bar()).to_be_hidden()
    assert card.answer(page=phone) == {card.field_name: card.second_value}
    assert set(documents[card.identifier]) == {card.field_name, "at", "changedAt"}


@every_card
def test_an_older_answer_gives_way_to_a_newer_one_and_says_so(
    phone: TrialPage, computer: TrialPage, card: Card
):
    """
    The phone took its answer back and gave it again without a connection.
    """
    phone.open_part(part=card.part)
    computer.open_part(part=card.part)
    card.tap(page=phone, name=card.first)
    computer.deliver_changes()
    phone.database.write_refusal = Refusal.UNAVAILABLE
    card.tap(page=phone, name=ButtonName.UNDO)
    phone.wait_out_second_tap()
    card.button(page=phone, name=card.first).click()
    phone.page.wait_for_timeout(MOMENT_MILLISECONDS)
    phone.database.write_refusal = None
    computer.pass_time(milliseconds=MINUTE_MILLISECONDS)
    card.tap(page=computer, name=card.second)

    phone.tap(name=ButtonName.TRY_AGAIN)
    expect(phone.unsaved_bar()).to_be_hidden()

    assert card.answer(page=phone) == {card.field_name: card.second_value}
    words = "Another device answered later, so"
    expect(card.element(page=phone)).to_contain_text(words)
    card.tap(page=phone, name=card.first)
    expect(card.element(page=phone)).not_to_contain_text(words)


@every_card
def test_an_answer_read_too_slowly_is_not_taken_for_a_new_one(
    phone: TrialPage, card: Card
):
    """
    A phone that hears nothing for a minute has no connection, whether it is told so or
    not.
    """
    phone.open_part(part=card.part)
    phone.database.holds_reads = True
    card.button(page=phone, name=card.first).click()
    phone.page.wait_for_timeout(MOMENT_MILLISECONDS)
    later = {
        card.field_name: card.second_value,
        "at": FAR_FUTURE,
        "changedAt": FAR_FUTURE,
    }
    card.documents(page=phone)[card.identifier] = dict(later)
    phone.pass_time(milliseconds=MINUTE_MILLISECONDS)
    phone.database.holds_reads = False
    phone.page.wait_for_timeout(MOMENT_MILLISECONDS)
    phone.pass_time(milliseconds=MINUTE_MILLISECONDS)

    expect(card.element(page=phone)).to_contain_text("Another device answered later")
    assert card.documents(page=phone)[card.identifier] == later


@every_card
def test_an_undo_older_than_an_answer_elsewhere_does_not_take_it_back(
    phone: TrialPage, computer: TrialPage, card: Card
):
    """
    The phone says that the newer answer stands.
    """
    phone.open_part(part=card.part)
    computer.open_part(part=card.part)
    card.tap(page=phone, name=card.first)
    computer.deliver_changes()
    phone.database.write_refusal = Refusal.UNAVAILABLE
    card.tap(page=phone, name=ButtonName.UNDO)
    phone.database.write_refusal = None
    computer.pass_time(milliseconds=MINUTE_MILLISECONDS)
    card.tap(page=computer, name=card.second)

    phone.tap(name=ButtonName.TRY_AGAIN)
    expect(phone.unsaved_bar()).to_be_hidden()

    assert card.answer(page=phone) == {card.field_name: card.second_value}
    expect(card.element(page=phone)).to_contain_text(
        "Another device answered again later, so that answer counts, not your undo."
    )


@every_card_with_a_note
def test_an_undo_keeps_the_note_an_unheard_device_wrote(
    phone: TrialPage, computer: TrialPage, card: Card
):
    """
    It comes back with the next answer, also after the page was opened again.
    """
    phone.open_part(part=card.part)
    computer.open_part(part=card.part)
    card.tap(page=phone, name=card.first)
    computer.deliver_changes()
    card.note(page=computer).fill(HALF_A_THOUGHT)
    card.note(page=computer).blur()
    computer.wait_for_writes(count=2)
    card.tap(page=phone, name=ButtonName.UNDO)
    phone.reload()
    phone.open_part(part=card.part)

    card.tap(page=phone, name=card.second)

    assert card.answer(page=phone) == {
        card.field_name: card.second_value,
        "note": HALF_A_THOUGHT,
    }


@every_card
def test_a_new_answer_is_claimed_before_it_is_stored(phone: TrialPage, card: Card):
    """
    Two devices answering at once then change one document in turn.
    """
    phone.open_part(part=card.part)

    card.tap(page=phone, name=card.first)

    assert phone.database.leases.keys() == {f"{card.collection}/{card.identifier}"}


@pytest.mark.parametrize(
    ("is_undo_older", "words"),
    [
        (
            False,
            "Another device took this back later, so \u201cyou did it\u201d does not count.",
        ),
        (
            True,
            "Another device answered again later, so that answer counts, not your undo.",
        ),
    ],
)
def test_an_older_answer_to_an_entry_says_that_another_device_was_later(
    phone: TrialPage, is_undo_older: bool, words: str
):
    """
    The answers to the list follow the same rule as the cards.
    """
    phone.button(name=ButtonName.DONE).click()
    phone.wait_for_writes(count=1)
    if not is_undo_older:
        phone.tap(name=ButtonName.UNDO)
        phone.wait_for_writes(count=2)
    phone.database.write_refusal = Refusal.UNAVAILABLE
    count = phone.database.finished_write_count + 1
    phone.tap(name=ButtonName.UNDO if is_undo_older else ButtonName.DONE)
    phone.wait_for_writes(count=count)
    phone.database.write_refusal = None
    (stored,) = phone.database.documents(collection=Collection.FEEDBACK).values()
    stored["changedAt"] = FAR_FUTURE

    phone.tap(name=ButtonName.TRY_AGAIN)

    expect(phone.page.locator("#recommendations > li").first).to_contain_text(words)
    assert stored.get("undone", False) is not is_undo_older


# %% parts that cannot be read


@pytest.mark.parametrize(
    ("unreadable", "part", "line"),
    [
        (Collection.SETTINGS, PagePart.YOU, "#settings-empty"),
        (Collection.SETTING_ANSWERS, PagePart.YOU, "#settings-empty"),
        (Collection.FINDINGS, PagePart.YOU, "#finding-empty"),
        (Collection.FINDING_ANSWERS, PagePart.YOU, "#finding-empty"),
        (Collection.QUESTION_ANSWERS, PagePart.TODAY, "#questions-empty"),
    ],
)
def test_a_part_that_cannot_be_read_says_so(
    daily_page: TrialPage, unreadable: Collection, part: PagePart, line: str
):
    """
    Without its answers the page would show the reader's own as never given.
    """
    daily_page.database.unreadable_collections = {unreadable: Refusal.REVOKED}
    daily_page.load()
    daily_page.open_part(part=part)

    expect(daily_page.page.locator(line)).to_have_text(
        "This part cannot be read right now, so something may be missing here."
    )
    expect(daily_page.page.locator(line)).to_be_visible()


@pytest.mark.parametrize("confirmed", [None, "false", "no", 1, {}])
def test_only_a_clear_yes_confirms_a_setting(daily_page: TrialPage, confirmed: Any):
    """
    Anything else in its place is no confirmation.
    """
    settings = daily_page.database.documents(collection=Collection.SETTINGS)
    settings[SETTING.identifier]["confirmed"] = confirmed
    daily_page.load()
    daily_page.open_part(part=SETTING.part)

    expect(SETTING.element(page=daily_page)).to_contain_text(
        "In use: 30%, recommended value, not confirmed"
    )


@pytest.mark.parametrize("refusal", [Refusal.UNAVAILABLE, Refusal.RESOURCE_EXHAUSTED])
def test_a_part_whose_listener_ended_comes_back_by_itself(
    daily_page: TrialPage, refusal: Refusal
):
    """
    Nobody has to open the page again for it.
    """
    daily_page.database.unreadable_collections = {Collection.SETTINGS: refusal}
    daily_page.load()
    daily_page.open_part(part=SETTING.part)
    expect(daily_page.page.locator("#settings-empty")).to_be_visible()

    daily_page.database.unreadable_collections = {}
    daily_page.pass_time(milliseconds=MINUTE_MILLISECONDS)

    expect(SETTING.button(page=daily_page, name=SETTING.first)).to_be_visible()
    expect(daily_page.page.locator("#settings-empty")).to_be_hidden()


# %% taps while something else moves


def test_a_tap_on_a_button_that_did_not_move_counts(phone: TrialPage):
    """
    A bar that goes away below it makes nobody tap twice.
    """
    phone.open_part(part=SETTING.part)
    phone.database.write_refusal = Refusal.UNAVAILABLE
    card = SETTING.element(page=phone)
    card.get_by_role("button", name=SETTING.first).click()
    expect(phone.unsaved_bar()).to_be_visible()
    phone.wait_out_second_tap()
    phone.database.write_refusal = None
    other = SETTING.button(page=phone, name=SETTING.second)
    spot = phone.spot_of(control=other)

    phone.pass_time(milliseconds=MINUTE_MILLISECONDS)
    expect(phone.unsaved_bar()).to_be_hidden()
    assert phone.spot_of(control=other) == spot
    phone.tap_spot(spot=spot)

    expect(other).to_have_attribute("aria-pressed", "true")
