"""
Tests for the links to the work the daily page names: where they stand, what they say of
its state and when that was read.
"""

from __future__ import annotations

from typing import Any

import pytest
from playwright.sync_api import Locator, expect

from .fake_database import Collection, Document
from .trial_page import ButtonName, PagePart, TrialPage

DRAFT = {
    "kind": "pull_request",
    "title": "Print labels that survive steam",
    "url": "https://example.org/pull/7",
    "state": "open, a draft",
    "read_at": "2031-03-04T12:00:00Z",
}
"""
A link whose state was read.
"""


def entry(page: TrialPage, *, number: int = 0) -> Locator:
    """
    :return: One of the list's entries.
    """
    return page.page.locator("#recommendations > li").nth(number)


def content_of(page: TrialPage, *, identifier: str) -> Document:
    """
    :return: The stored content of an entry.
    """
    return page.database.documents(collection=Collection.RECOMMENDATIONS)[identifier]


def expect_links(holder: Locator, links: list[dict[str, Any]]) -> None:
    """
    Expect each of *links* in *holder*, leading to its address and beside its state.
    """
    for link in links:
        shown = holder.get_by_role("link", name=link["title"], exact=True)
        expect(shown).to_be_visible()
        expect(shown).to_have_attribute("href", link["url"])
        row = holder.locator(".links > li").filter(has_text=link["title"])
        expect(row).to_contain_text(link.get("state", ""))


# %% in an entry


def test_an_entry_links_its_work_with_its_state_and_no_tap(linked_page: TrialPage):
    """
    No fold hides the links, and one line tells when all their states were read.
    """
    linked_page.load()
    links = content_of(linked_page, identifier="rec-a")["links"]

    expect(entry(linked_page).locator("details[open]")).to_have_count(0)
    expect_links(entry(linked_page), links)
    expect(entry(linked_page)).to_contain_text("Pull request · open, a draft")
    expect(entry(linked_page).get_by_text("Read 4 March at")).to_have_count(1)


def test_an_entry_without_links_says_nothing_of_them(trial_page: TrialPage):
    """
    An entry of an older list stays as it was.
    """
    trial_page.load()

    expect(entry(trial_page)).to_contain_text("Label the jars on the top shelf")
    expect(entry(trial_page).locator(".links")).to_have_count(0)


@pytest.mark.parametrize(
    ("links", "words"),
    [
        ([DRAFT, DRAFT | {"read_at": "2031-03-01T12:00:00Z"}], "Read 1 March at"),
        ([DRAFT, DRAFT | {"read_at": "2031-03-01T12:00:00Z"}], "or later."),
        ([DRAFT | {"read_at": None}], "Nothing says when this was read."),
        (
            [DRAFT, DRAFT | {"read_at": "soon"}],
            "Nothing says when some of it was read.",
        ),
    ],
    ids=["oldest", "or later", "never said", "partly said"],
)
def test_the_line_under_links_never_makes_a_state_newer_than_it_is(
    trial_page: TrialPage, links: list[Document], words: str
):
    """
    States of different age are only as new as the oldest of them.
    """
    content_of(trial_page, identifier="rec-a")["links"] = links
    trial_page.load()

    expect(entry(trial_page).locator(".read-at")).to_contain_text(words)


def test_a_link_without_a_state_claims_no_reading(trial_page: TrialPage):
    """
    Nothing was read, so no line tells when.
    """
    link = {name: DRAFT[name] for name in ("kind", "title", "url", "read_at")}
    content_of(trial_page, identifier="rec-a")["links"] = [link]
    trial_page.load()

    expect_links(entry(trial_page), [link])
    expect(entry(trial_page).locator(".read-at")).to_have_count(0)


def test_work_without_a_safe_address_is_named_without_a_link(trial_page: TrialPage):
    """
    Its name and state are still worth reading.
    """
    unsafe = DRAFT | {"url": "javascript:throw new Error()"}
    content_of(trial_page, identifier="rec-a")["links"] = [unsafe]
    trial_page.load()

    expect(entry(trial_page).locator(".links")).to_contain_text(DRAFT["title"])
    expect(entry(trial_page).locator(".links a")).to_have_count(0)


def test_what_an_entry_is_needed_first_for_is_linked(linked_page: TrialPage):
    """
    Work given only by its name stands beside it as text.
    """
    linked_page.load_unfolded()
    linked, _ = content_of(linked_page, identifier="rec-c")["needed_first_for"]
    line = entry(linked_page, number=2).locator(".later")

    expect(line).to_contain_text(
        "Needed first for “Print the soup book” and “Plan the summer menu”"
    )
    link = line.get_by_role("link", name=linked["title"])
    expect(link).to_have_attribute("href", linked["url"])


# %% the kind of task


@pytest.mark.parametrize(
    ("task_kind", "word"),
    [
        ("build", "Build"),
        ("review", "Review"),
        ("read", "Read"),
        ("write", "Write"),
        ("experiment", "Experiment"),
        ("decide", "Decide"),
        ("answer", "Answer"),
    ],
)
def test_the_kind_of_task_comes_first_in_the_facts(
    trial_page: TrialPage, task_kind: str, word: str
):
    """
    It stands before the area and the effort.
    """
    content_of(trial_page, identifier="rec-a")["task_kind"] = task_kind
    trial_page.load()

    expect(entry(trial_page).locator(".facts")).to_have_text(
        f"1. {word} · Your own tools · about an hour"
    )


def test_an_entry_of_an_older_list_keeps_its_kind(trial_page: TrialPage):
    """
    Its field had another name.
    """
    content_of(trial_page, identifier="rec-a")["kind"] = "write"
    trial_page.load()

    expect(entry(trial_page).locator(".facts")).to_contain_text("1. Write ·")


# %% everywhere else


def test_a_question_links_the_work_it_is_about(linked_page: TrialPage):
    """
    The links stand in the question, before its answers.
    """
    linked_page.load()
    questions = linked_page.database.documents(collection=Collection.QUESTIONS)

    expect_links(
        linked_page.page.locator("#question-entries > li").first,
        questions["question-finished"]["links"],
    )


def test_work_left_out_or_half_finished_is_linked_where_it_is_listed(
    linked_page: TrialPage,
):
    """
    A group that is only counted stays a number.
    """
    linked_page.load()
    linked_page.page.locator("#left-out-title").click()
    groups = linked_page.page.locator("#left-out-reasons > li")
    listed = linked_page.database.the_list()

    expect(groups.filter(has_text="5 handed over").locator("a")).to_have_count(0)
    expect_links(
        groups.filter(has_text="2 put off by you"), listed["hidden"][1]["links"]
    )
    expect_links(groups.filter(has_text="Half finished"), listed["half_finished"])


def test_what_was_said_earlier_links_the_work(linked_page: TrialPage):
    """
    An answer to an entry has the entry's links, one to a question the question's.
    """
    linked_page.load()
    linked_page.page.locator("#earlier-title").click()
    questions = linked_page.database.documents(collection=Collection.QUESTIONS)

    expect_links(
        linked_page.page.locator("#earlier-entries > li"),
        content_of(linked_page, identifier="rec-a")["links"],
    )
    expect_links(
        linked_page.page.locator("#earlier-questions > li"),
        questions["question-old"]["links"],
    )


def test_an_earlier_answer_is_named_once_its_entry_arrives(linked_page: TrialPage):
    """
    An entry read after the answer replaces the words that it is gone.
    """
    entries = linked_page.database.documents(collection=Collection.RECOMMENDATIONS)
    feedback = linked_page.database.documents(collection=Collection.FEEDBACK)
    feedback["2031-03-03:rec-late:needed"] = {
        "item": "rec-late",
        "day": "2031-03-03",
        "action": "needed",
        "at": "2031-03-03T09:00:00Z",
    }
    linked_page.load()
    linked_page.page.locator("#earlier-title").click()
    rows = linked_page.page.locator("#earlier-entries > li")
    expect(rows.last).to_contain_text("An entry that is gone")

    entries["rec-late"] = {"day": "2031-03-03", "order": 2, "title": "Dust the lamp"}
    linked_page.deliver_changes()

    expect(rows.last).to_contain_text("Dust the lamp")


def test_the_coming_weeks_link_their_work_and_goals(linked_page: TrialPage):
    """
    A week's work stands with the week in words, a goal's with the goal.
    """
    linked_page.load()
    linked_page.open_part(part=PagePart.WEEKS)
    linked_page.page.get_by_text("The same weeks in words").click()
    plan = linked_page.database.the_week_plan()

    expect_links(
        linked_page.page.locator("#week-words > li").first, plan["weeks"][0]["links"]
    )
    expect_links(
        linked_page.page.locator("#goal-entries > li"), plan["goals"][0]["links"]
    )


def test_the_open_work_on_a_need_tells_its_state(linked_page: TrialPage):
    """
    It stands beside the link, with when it was read.
    """
    linked_page.load()
    linked_page.open_part(part=PagePart.YOU)
    counts = linked_page.database.documents(collection=Collection.NEED_COUNTS)
    need = linked_page.page.locator("#need-count-entries > li").first

    expect_links(need, counts["need-salt"]["openWork"])
    expect(need).to_contain_text("Read 4 March at")


# %% what put-off work waits for

WAIT = "question-wanted"
"""
The sample question asking which work the reader waits for.
"""


def wait_card(page: TrialPage) -> Locator:
    """
    :return: The question asking which work the reader waits for.
    """
    return page.page.locator("#question-entries > li").nth(1)


def stored_answer(page: TrialPage) -> Document:
    """
    :return: What the reader answered to it.
    """
    return page.database.documents(collection=Collection.QUESTION_ANSWERS)[WAIT]


def test_the_work_waited_for_is_asked_about_as_a_link(linked_page: TrialPage):
    """
    The question names the work and what has to happen to it.
    """
    linked_page.load()
    question = linked_page.database.documents(collection=Collection.QUESTIONS)[WAIT]

    expect(wait_card(linked_page).get_by_role("heading")).to_have_text(
        "You wait for “Oil the hinges”. Right?"
    )
    expect(wait_card(linked_page)).to_contain_text("It comes back once that is merged.")
    expect_links(wait_card(linked_page), question["links"])


def test_a_pull_request_waited_for_is_named_by_its_number_without_links(
    linked_page: TrialPage,
):
    """
    The question still says which one is meant.
    """
    question = linked_page.database.documents(collection=Collection.QUESTIONS)[WAIT]
    del question["links"]
    linked_page.load()

    expect(wait_card(linked_page).get_by_role("heading")).to_have_text(
        "You wait for #8. Right?"
    )


def test_one_tap_confirms_the_work_waited_for(linked_page: TrialPage):
    """
    It is asked once: the answer is still there after a reload.
    """
    linked_page.load()

    wait_card(linked_page).get_by_role("button", name="Yes", exact=True).click()
    linked_page.wait_for_writes(count=1)
    linked_page.reload()

    assert stored_answer(linked_page)["option"] == "yes"
    expect(wait_card(linked_page)).to_contain_text("Saved: Yes")
    expect(linked_page.page.locator("#to-questions")).to_have_text("1 question")


@pytest.mark.parametrize(
    ("button", "option", "label", "field", "value"),
    [
        ("Another one", "another", "Which work do you mean?", "note", "the gate"),
        ("A day", "day", "Until which day?", "day", "2099-03-20"),
    ],
)
def test_another_work_or_a_day_is_saved_only_once_it_is_named(
    linked_page: TrialPage,
    button: str,
    option: str,
    label: str,
    field: str,
    value: str,
):
    """
    Without it the answer would tell nothing.
    """
    linked_page.load()

    wait_card(linked_page).get_by_role("button", name=button, exact=True).click()
    expect(wait_card(linked_page)).to_contain_text(f"Not saved yet: {button}")
    assert linked_page.database.write_count == 0
    written = wait_card(linked_page).get_by_label(label, exact=True)
    written.fill(value)
    written.blur()
    linked_page.wait_for_writes(count=1)

    answer = stored_answer(linked_page)
    assert (answer["option"], answer[field]) == (option, value)


# %% beside the answers


def test_the_links_of_an_entry_follow_what_an_answer_asks(
    linked_page: TrialPage,
):
    """
    What a tap opens stands right below the button that was tapped.
    """
    linked_page.load()
    linked_page.tap(name=ButtonName.NEEDED)

    links = entry(linked_page).locator(".links")
    status = entry(linked_page).get_by_text("Saved: you needed it")
    assert (
        linked_page.spot_of(control=status).top < linked_page.spot_of(control=links).top
    )
