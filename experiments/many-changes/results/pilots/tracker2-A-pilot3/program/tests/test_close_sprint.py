import pytest
from test_bulk import show
from test_items import entry, refused
from test_protection import give
from test_sprints import add, numbers, plan, sprint

from tracker import Tracker


def close(tracker, name="may", into="june"):
    return give(tracker, "close_sprint", sprint=name, into=into)


@pytest.fixture
def tracker():
    """Sprints may and june with room for 10; in may items 1 (done) and 2."""
    tracker = Tracker()
    add(tracker, "may")
    add(tracker, "june")
    for number in (1, 2):
        give(tracker, "create", title="A")
        give(tracker, "set_estimate", item=number, hours=4)
        plan(tracker, number)
    give(tracker, "close", item=1)
    return tracker


@pytest.mark.parametrize("into", ["june", None])
def test_open_items_move_and_done_items_stay(tracker, into):
    assert close(tracker, into=into) == {"ok": True}
    assert show(tracker, 1)["sprint"] == "may"
    assert show(tracker, 2)["sprint"] == into
    newest = give(tracker, "journal", item=2)["entries"][0]
    assert newest == entry("sprint", "may", into)


def test_doing_items_move_and_archived_items_stay(tracker):
    give(tracker, "start", item=2)
    give(tracker, "archive", item=1)
    assert close(tracker) == {"ok": True}
    assert show(tracker, 1)["sprint"] == "may"
    assert show(tracker, 2)["sprint"] == "june"


@pytest.mark.parametrize("name, into, code", [
    ("may", "may", "bad_value"), ("july", "july", "bad_value"),
    (None, "june", "bad_value"), (7, "june", "bad_value"),
    ("july", 7, "bad_value"), ("july", "june", "unknown_sprint"),
    ("may", "july", "unknown_sprint")])
def test_refusals(tracker, name, into, code):
    assert close(tracker, name, into) == refused(code)
    assert show(tracker, 2)["sprint"] == "may"
    assert plan(tracker, 2) == {"ok": True}


def test_closed_sprint_answers_sprint(tracker):
    close(tracker)
    answer = sprint(tracker)
    assert (numbers(answer), answer["hours"], answer["progress"]) == (
        [1], 0, 100)


def test_closed_sprint_keeps_its_name(tracker):
    close(tracker)
    assert add(tracker, "may") == refused("exists")


@pytest.mark.parametrize("command", [
    {"do": "plan", "item": 2, "sprint": "may"},
    {"do": "close_sprint", "sprint": "may", "into": None},
    {"do": "close_sprint", "sprint": "june", "into": "may"}])
def test_closed_sprint_is_unknown_to_others(tracker, command):
    close(tracker)
    assert tracker.answer(command) == refused("unknown_sprint")


def test_full_target_takes_everything_back(tracker):
    give(tracker, "create", title="B")
    give(tracker, "set_estimate", item=3, hours=7)
    plan(tracker, 3, "june")
    assert close(tracker) == refused("sprint_full")
    assert show(tracker, 2)["sprint"] == "may"
    assert plan(tracker, 2) == {"ok": True}


def test_reopened_item_keeps_the_closed_sprint(tracker):
    close(tracker)
    assert give(tracker, "reopen", item=1) == {"ok": True}
    assert show(tracker, 1)["sprint"] == "may"


def test_not_given_by_bulk(tracker):
    answer = give(tracker, "bulk", items=[1],
                  change={"do": "close_sprint", "sprint": "may",
                          "into": None})
    assert answer == refused("bad_value")


def test_protection(tracker):
    give(tracker, "add_user", user="ann")
    give(tracker, "protect", on=True, by="ann")
    assert close(tracker) == refused("not_allowed")
