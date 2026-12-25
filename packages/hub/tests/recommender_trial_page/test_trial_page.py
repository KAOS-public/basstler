"""
Tests for the work recommender's trial page in the browser: what it shows, that every
answer is saved, undone and kept, and that it holds up without its database.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest
from playwright.sync_api import expect

from basstler.text_file import TextFile

from .trial_page import (
    TEST_FILES,
    Availability,
    Collection,
    FakeDatabase,
    TrialPage,
    Viewport,
)

FITS_ITS_WIDTH = TextFile(
    path=TEST_FILES.parent / "plan_site" / "page_fits_its_width.js"
).read()
"""
The script telling whether the page needs no sideways scrolling.
"""

HOSTILE_TEXT = '<img src=x onerror="throw new Error()"><b>bold</b>'
"""
A text that would run a script and turn bold if the page read it as markup.
"""

LONG_TITLE = "Sort every spoon by length " * 12 + "a-word-without-a-break" * 12
"""
A title of many words and one word wider than a phone.
"""

SAMPLES = FakeDatabase.with_samples()
"""
The sample documents, to compare with what the page shows and saves.
"""

DAY = SAMPLES.documents(collection=Collection.TODAY)["list"]["day"]
"""
The day of the sample list.
"""

NEED = {
    "problem": "The oven has no timer",
    "doing": "baking",
    "strength": "would_have_helped",
    "instead": "watched the clock",
    "cost": "minutes",
    "hasSolution": True,
    "solution": "kitchen timer",
}
"""
What the tests write into the box for a missing thing.
"""

# %% every screen and theme


def changed_everywhere(*, text: str) -> FakeDatabase:
    """
    :return: The sample documents with *text* in place of every text shown.
    """
    database = FakeDatabase.with_samples()
    listed = database.documents(collection=Collection.TODAY)["list"]
    listed["note"] = text
    listed["hidden"][0]["reason"] = text
    for entry in database.documents(collection=Collection.RECOMMENDATIONS).values():
        reason = {"text": text, "url": f"javascript:{text}", "basis": text}
        entry |= {"title": text, "area": text, "effort": text, "details": text}
        entry["reasons"] = [reason, reason]
        entry["start"] = {"command": text, "url": f"javascript:{text}", "text": text}
        entry["helps"] = {"work": text}
    for pair in database.documents(collection=Collection.PAIRS).values():
        side = {"title": text, "text": text}
        pair |= {"question": text, "left": side, "right": side}
    at = database.documents(collection=Collection.TODAY)["list"]["madeAt"]
    needs = database.documents(collection=Collection.NEEDS)
    needs["need"] = NEED | {"problem": text, "doing": text, "solution": text, "at": at}
    preferences = database.documents(collection=Collection.PREFERENCES)
    preferences["preference"] = {"text": text, "area": text, "at": at}
    return database


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
@pytest.mark.parametrize("viewport", list(Viewport))
@pytest.mark.parametrize(
    "database",
    [
        pytest.param(FakeDatabase(), id="empty"),
        pytest.param(FakeDatabase(availability=Availability.MISSING), id="missing"),
        pytest.param(FakeDatabase.with_samples(), id="full"),
        pytest.param(changed_everywhere(text=LONG_TITLE), id="long"),
        pytest.param(changed_everywhere(text=HOSTILE_TEXT), id="hostile"),
    ],
)
def test_the_page_fits_the_screen(
    trial_page: TrialPage, database: FakeDatabase, viewport: Viewport, color_scheme: str
):
    """
    A page wider than the screen has to be pushed sideways to be read, whatever it holds
    and however much of it is unfolded.
    """
    trial_page.database = database
    trial_page.load(viewport=viewport, color_scheme=color_scheme)
    expect(trial_page.page.get_by_text("Loading")).to_have_count(0)

    for entry in trial_page.entries():
        entry.locator("details").evaluate("details => { details.open = true; }")
        entry.get_by_role("button", name="I needed this", exact=True).click()
        entry.get_by_role("button", name="Wrong rank", exact=True).click()

    assert trial_page.page.evaluate(FITS_ITS_WIDTH)


def test_a_phone_shows_what_an_entry_asks_without_unfolding(trial_page: TrialPage):
    """
    The first screen holds the first entry's title, its first reason and all buttons.
    """
    trial_page.load(viewport=Viewport.PHONE)
    first_entry = trial_page.page.locator("#recommendations > li").first
    content = SAMPLES.documents(collection=Collection.RECOMMENDATIONS)["rec-a"]

    expect(first_entry.locator("details")).not_to_have_attribute("open", "")
    expect(first_entry.get_by_role("heading")).to_be_in_viewport(ratio=1)
    expect(first_entry.get_by_text(content["reasons"][0]["text"])).to_be_in_viewport()
    for name in ["I needed this", "Not now", "Wrong rank", "Done"]:
        button = first_entry.get_by_role("button", name=name, exact=True)
        expect(button).to_be_in_viewport(ratio=1)


# %% the list


def test_only_the_entries_of_the_lists_day_are_shown_in_order(trial_page: TrialPage):
    """
    An entry of an earlier list stays in the database and off the page.
    """
    trial_page.load()
    entries = SAMPLES.documents(collection=Collection.RECOMMENDATIONS)

    expect(trial_page.page.locator("#recommendations h2")).to_have_text(
        [entries[name]["title"] for name in ["rec-a", "rec-b", "rec-c"]]
    )


def test_a_help_that_is_not_known_looks_like_a_gap(trial_page: TrialPage):
    """
    Not knowing whether something helps must not read as it helping little.
    """
    trial_page.load(viewport=Viewport.DESKTOP)
    helps = trial_page.page.locator("#recommendations > li").first.locator(".helps div")

    expect(helps).to_contain_text(["a lot", "some", "little", "not known"])
    assert helps.evaluate_all(
        "rows => rows.map(row => row.querySelectorAll('.full').length)"
    ) == [3, 2, 1, 0]
    expect(helps.nth(3).locator(".gap")).to_have_count(1)


@pytest.mark.parametrize(
    ("age", "is_old"),
    [(timedelta(hours=35), False), (timedelta(hours=37), True)],
)
def test_an_old_list_says_so(trial_page: TrialPage, age: timedelta, is_old: bool):
    """
    A list older than a day and a half says how old it is.
    """
    trial_page.database = FakeDatabase.with_samples(age=age)
    trial_page.load()
    expect(trial_page.page.locator("#recommendations > li")).to_have_count(3)

    expect(trial_page.page.get_by_text("This list is 37 hours old")).to_have_count(
        int(is_old)
    )


def test_text_from_the_data_is_never_markup(trial_page: TrialPage):
    """
    A text is shown as written, and an address that is no secure web address is no link.
    """
    trial_page.database = changed_everywhere(text=HOSTILE_TEXT)
    trial_page.load()

    expect(trial_page.page.locator("#recommendations h2").first).to_have_text(
        HOSTILE_TEXT
    )
    expect(trial_page.page.locator("img")).to_have_count(0)
    expect(trial_page.page.locator("main a")).to_have_count(0)


# %% answers to an entry


@pytest.mark.parametrize(
    ("button", "action"),
    [
        ("I needed this", "needed"),
        ("Not now", "not_now"),
        ("Wrong rank", "wrong_rank"),
        ("Done", "done"),
    ],
)
def test_one_tap_saves_an_answer_that_survives_a_reload_and_can_be_undone(
    trial_page: TrialPage, button: str, action: str
):
    """
    One tap is enough: the follow-up question stays optional.
    """
    trial_page.load()

    trial_page.button(name=button).click()
    expect(trial_page.page.get_by_text("Saved: ")).to_be_visible()
    answer = {"item": "rec-a", "day": DAY, "action": action, "detail": {}}
    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback == answer

    trial_page.page.reload()
    expect(trial_page.button(name=button)).to_have_attribute("aria-pressed", "true")

    trial_page.button(name="Undo").click()
    expect(trial_page.button(name=button)).to_have_attribute("aria-pressed", "false")
    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback == answer | {"undone": True}

    trial_page.page.reload()
    expect(trial_page.button(name=button)).to_have_attribute("aria-pressed", "false")


@pytest.mark.parametrize(
    ("button", "choices", "label", "text", "detail"),
    [
        pytest.param(
            "I needed this",
            ["It would have helped", "Hours"],
            "What did you do instead? (optional)",
            "guessed",
            {"strength": "would_have_helped", "instead": "guessed", "cost": "hours"},
            id="needed-would-have-helped",
        ),
        pytest.param(
            "I needed this",
            ["I used it because it was there"],
            "What were you doing? (optional)",
            "cooking",
            {"strength": "was_there", "instead": None, "doing": "cooking"},
            id="needed-was-there",
        ),
        pytest.param(
            "Not now",
            ["When something is done"],
            "What has to be done first?",
            "the shelf",
            {"until": "after", "untilDay": None, "after": "the shelf"},
            id="not-now",
        ),
        pytest.param(
            "Wrong rank",
            ["Should be lower"],
            "Note (optional)",
            "after the lamp",
            {"should": "lower", "note": "after the lamp"},
            id="wrong-rank",
        ),
    ],
)
def test_the_optional_follow_up_is_saved_and_shown_after_a_reload(
    trial_page: TrialPage,
    button: str,
    choices: list[str],
    label: str,
    text: str,
    detail: dict[str, Any],
):
    """
    Each pick is saved at once, and the text once its own button is pressed.
    """
    trial_page.load()
    trial_page.button(name=button).click()

    for choice in choices:
        trial_page.button(name=choice).click()
    trial_page.page.get_by_label(label).first.fill(text)
    trial_page.page.get_by_role("button", name="Save", exact=True).locator(
        "visible=true"
    ).and_(trial_page.page.locator("button:enabled")).first.click()
    expect(trial_page.button(name="Saved")).to_be_visible()
    expect(trial_page.page.get_by_text("Saved: ")).to_be_visible()

    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback["detail"] == detail

    trial_page.page.reload()
    for choice in choices:
        expect(trial_page.button(name=choice)).to_have_attribute("aria-pressed", "true")
    expect(trial_page.page.get_by_label(label).first).to_have_value(text)


def test_putting_off_until_tomorrow_saves_the_day_it_ends(trial_page: TrialPage):
    """
    The reader's own calendar day decides what tomorrow is.
    """
    trial_page.load()
    trial_page.button(name="Not now").click()
    trial_page.button(name="Until tomorrow").click()
    expect(trial_page.page.get_by_text("Saved: ")).to_be_visible()

    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback["detail"] == {
        "until": "tomorrow",
        "untilDay": (date.today() + timedelta(days=1)).isoformat(),
        "after": None,
    }


def test_new_data_leaves_the_field_being_typed_in_alone(trial_page: TrialPage):
    """
    A list that changes order meanwhile neither takes the focus nor the text.
    """
    trial_page.load()
    trial_page.button(name="Wrong rank").click()
    note = trial_page.page.get_by_label("Note (optional)").first
    note.click()
    note.press_sequentially("half a sen")

    entries = trial_page.database.documents(collection=Collection.RECOMMENDATIONS)
    entries["rec-a"] |= {"order": 9, "title": "Label every jar"}
    trial_page.deliver_changes()
    expect(trial_page.page.get_by_text("Label every jar")).to_be_visible()
    trial_page.page.keyboard.type("tence")

    expect(note).to_be_focused()
    expect(note).to_have_value("half a sentence")


# %% saves that fail


def test_a_failed_answer_is_shown_and_saved_on_the_next_try(trial_page: TrialPage):
    """
    An answer the database refused stays on the page, over a reload too, and the page
    sends it again only when told to.
    """
    trial_page.load()
    trial_page.database.refuses_writes = True
    trial_page.button(name="Done").click()
    expect(trial_page.page.get_by_text("Not saved: ")).to_be_visible()
    expect(trial_page.page.get_by_text("1 change is not saved")).to_be_visible()
    assert trial_page.database.documents(collection=Collection.FEEDBACK) == {}

    trial_page.database.refuses_writes = False
    write_count = trial_page.database.write_count
    trial_page.page.reload()
    expect(trial_page.page.get_by_text("1 change is not saved")).to_be_visible()
    assert trial_page.database.write_count == write_count

    trial_page.button(name="Try again").click()
    expect(trial_page.page.get_by_text("1 change is not saved")).to_be_hidden()
    feedback = trial_page.database.only_document(collection=Collection.FEEDBACK)
    assert feedback["action"] == "done"


def test_a_failed_need_keeps_its_text(trial_page: TrialPage):
    """
    What was written is still there to be saved or taken back into the form.
    """
    trial_page.load()
    trial_page.database.refuses_writes = True
    problem = trial_page.page.locator("#need-problem")
    problem.fill(NEED["problem"])
    trial_page.page.locator("#need-save").click()
    entry = trial_page.page.locator("#need-entries li")
    expect(entry).to_contain_text(NEED["problem"])
    expect(entry).to_contain_text("Not saved: ")

    entry.get_by_role("button").click()

    expect(entry).to_have_count(0)
    expect(problem).to_have_value(NEED["problem"])
    expect(trial_page.page.locator("#unsaved")).to_be_hidden()


# %% without a database


def test_opening_the_page_writes_nothing(trial_page: TrialPage):
    """
    Reading the list leaves the database as it was.
    """
    trial_page.load()
    expect(trial_page.page.locator("#recommendations > li")).to_have_count(3)

    assert trial_page.database.write_count == 0


def test_a_silent_database_is_named_after_a_while(trial_page: TrialPage):
    """
    A database that never answers is not left looking like one still loading.
    """
    trial_page.database.availability = Availability.SILENT
    trial_page.page.clock.install()
    trial_page.load()
    late = trial_page.page.get_by_text("has not answered yet")
    expect(trial_page.page.get_by_text("Loading the list.")).to_be_visible()
    expect(late).to_have_count(0)

    trial_page.page.clock.fast_forward("00:11")

    expect(late).to_be_visible()


# %% what was missing during other work


def test_a_need_takes_only_the_problem(trial_page: TrialPage):
    """
    Everything but the problem may stay empty.
    """
    trial_page.load()
    trial_page.page.locator("#to-need").click()
    expect(trial_page.page.locator("#need-problem")).to_be_focused()
    trial_page.page.keyboard.type(NEED["problem"])
    trial_page.page.locator("#need-save").click()
    expect(trial_page.page.locator("#need-problem")).to_have_value("")

    need = trial_page.database.only_document(collection=Collection.NEEDS)
    assert need == {
        "problem": NEED["problem"],
        "doing": "",
        "strength": None,
        "cost": None,
        "hasSolution": False,
    }


def test_a_full_need_is_listed_and_undone(trial_page: TrialPage):
    """
    Today's entries stay listed over a reload, and taking one back returns its text.
    """
    trial_page.load()
    form = trial_page.page.locator("#need-form")
    form.locator("#need-problem").fill(NEED["problem"])
    form.locator("#need-doing").fill(NEED["doing"])
    form.get_by_role("button", name="It would have helped").click()
    form.locator("#need-instead").fill(NEED["instead"])
    form.get_by_role("button", name="Minutes").click()
    form.locator("#need-has-solution").check()
    form.locator("#need-solution").fill(NEED["solution"])
    form.locator("#need-save").click()
    entry = trial_page.page.locator("#need-entries li")
    expect(entry).to_contain_text(NEED["problem"])
    assert trial_page.database.only_document(collection=Collection.NEEDS) == NEED

    trial_page.page.reload()
    entry.get_by_role("button").click()

    expect(entry).to_have_count(0)
    expect(form.locator("#need-instead")).to_have_value(NEED["instead"])
    expect(trial_page.page.locator("#unsaved")).to_be_hidden()
    need = trial_page.database.only_document(collection=Collection.NEEDS)
    assert need == NEED | {"undone": True}


@pytest.mark.parametrize("is_carried_by_the_viewer", [False, True])
def test_unsent_text_survives_a_reload(
    trial_page: TrialPage, is_carried_by_the_viewer: bool
):
    """
    Typed text and picked answers come back, from the browser or from the viewer.
    """
    trial_page.load()
    if is_carried_by_the_viewer:
        trial_page.page.add_init_script(path=TEST_FILES / "fake_hot_reload.js")
        trial_page.page.reload()
    form = trial_page.page.locator("#need-form")
    form.locator("#need-problem").fill(NEED["problem"])
    form.get_by_role("button", name="Hours").click()
    trial_page.page.locator("#preference-text").fill("fewer lamps")

    trial_page.page.reload()

    expect(form.locator("#need-problem")).to_have_value(NEED["problem"])
    expect(form.get_by_role("button", name="Hours")).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(trial_page.page.locator("#preference-text")).to_have_value("fewer lamps")


# %% comparisons


def test_comparisons_are_answered_one_by_one_and_undone(trial_page: TrialPage):
    """
    An answer brings the next comparison, and undoing it brings the last one back.
    """
    trial_page.load()
    progress = trial_page.page.locator("#pair-progress")
    expect(progress).to_have_text("1 of 2")
    trial_page.button(name="This one").click()
    expect(progress).to_have_text("2 of 2")
    trial_page.button(name="I cannot tell").click()
    expect(progress).to_have_text("All 2 are answered.")
    answers = trial_page.database.documents(collection=Collection.PAIR_ANSWERS)
    assert {name: answer["answer"] for name, answer in answers.items()} == {
        "pair-secret-1": "left",
        "pair-secret-2": "cannot_tell",
    }

    trial_page.page.reload()
    trial_page.button(name="Undo the last answer").click()

    expect(progress).to_have_text("2 of 2")
    assert list(answers) == ["pair-secret-1"]


def test_the_answer_time_counts_only_while_the_comparison_is_in_view(
    trial_page: TrialPage,
):
    """
    The time a comparison waits below the screen is not time spent on it.
    """
    trial_page.load()
    expect(trial_page.page.locator("#pair-progress")).to_have_text("1 of 2")
    trial_page.page.wait_for_timeout(1_500)

    trial_page.page.locator("#pair").scroll_into_view_if_needed()
    trial_page.page.wait_for_timeout(300)
    trial_page.button(name="That one").click()
    expect(trial_page.page.locator("#pair-progress")).to_have_text("2 of 2")

    answer = trial_page.database.only_document(collection=Collection.PAIR_ANSWERS)
    assert answer["answer"] == "right"
    assert 200 <= answer["ms"] < 1_500


def test_nothing_on_the_page_names_a_comparisons_set_or_identifier(
    trial_page: TrialPage,
):
    """
    Either could tell the reader which rule proposed which side.
    """
    trial_page.load()
    expect(trial_page.page.locator("#pair-progress")).to_have_text("1 of 2")

    assert "secret" not in trial_page.page.content()


# %% preferences


def test_a_preference_is_added_ended_and_deleted_each_with_an_undo(
    trial_page: TrialPage,
):
    """
    A preference ends four weeks from today unless told otherwise.
    """
    trial_page.load()
    trial_page.page.locator("#preference-text").fill("quiet kitchens")
    trial_page.page.locator("#preference-area").select_option("side")
    trial_page.button(name="Less of this").click()
    trial_page.page.locator("#preference-save").click()
    active = trial_page.page.locator("#preference-entries li")
    expect(active).to_contain_text("quiet kitchens")
    preference = {
        "text": "quiet kitchens",
        "area": "side",
        "direction": "less",
        "until": (date.today() + timedelta(weeks=4)).isoformat(),
    }
    stored = trial_page.database.only_document
    unsaved = trial_page.page.locator("#unsaved")
    assert stored(collection=Collection.PREFERENCES) == preference

    trial_page.page.reload()
    active.get_by_role("button", name="End").click()
    expect(trial_page.page.get_by_text("Ended (1)")).to_be_visible()
    expect(unsaved).to_be_hidden()
    assert stored(collection=Collection.PREFERENCES) == preference | {"ended": True}

    trial_page.page.locator("#preference-undo").click()
    active.get_by_role("button", name="Delete").click()
    expect(active).to_have_count(0)
    assert trial_page.database.documents(collection=Collection.PREFERENCES) == {}

    trial_page.page.locator("#preference-undo").click()
    expect(active).to_have_count(1)
    assert stored(collection=Collection.PREFERENCES) == preference
