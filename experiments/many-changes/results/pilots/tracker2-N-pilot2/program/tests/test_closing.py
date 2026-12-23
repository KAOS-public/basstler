import pytest

from helpers import refused, run


def add_sprint(tracker, sprint, capacity=10):
    return tracker.handle({"do": "add_sprint", "sprint": sprint,
                           "capacity": capacity})


def close_sprint(tracker, sprint="may", into="june", **fields):
    return tracker.handle({"do": "close_sprint", "sprint": sprint,
                           "into": into, **fields})


def sprint_of(tracker, item):
    return run(tracker, "show", item)["sprint"]


def numbers_in(tracker, sprint):
    answer = tracker.handle({"do": "sprint", "sprint": sprint})
    return [item["item"] for item in answer["items"]]


@pytest.fixture
def planned(tracker):
    """Sprint may holds the open item 1, the doing item 2 and the done item 3.

    Each takes 2 hours. Sprint june is empty.
    """
    add_sprint(tracker, "may")
    add_sprint(tracker, "june")
    for title in ("Two", "Three"):
        tracker.handle({"do": "create", "title": title})
    for number in (1, 2, 3):
        run(tracker, "set_estimate", number, hours=2)
        run(tracker, "plan", number, sprint="may")
    run(tracker, "start", 2)
    run(tracker, "close", 3)
    return tracker


@pytest.mark.parametrize("into", ["june", " june ", None])
def test_items_that_are_not_done_move(planned, into):
    target = into and into.strip()
    assert close_sprint(planned, " may ", into) == {"ok": True}
    assert [sprint_of(planned, n) for n in (1, 2, 3)] == [target, target, "may"]
    assert numbers_in(planned, "may") == [3]
    assert run(planned, "journal", 1)["entries"][0] == {
        "field": "sprint", "from": "may", "to": target, "by": None}


def test_done_and_archived_items_stay(planned):
    run(planned, "archive", 3)
    assert close_sprint(planned) == {"ok": True}
    assert sprint_of(planned, 3) == "may"


@pytest.mark.parametrize("sprint, into, error", [
    ("may", " may ", "bad_value"),
    ("none", "none", "bad_value"),
    ("none", "june", "unknown_sprint"),
    ("may", "none", "unknown_sprint"),
    ("none", None, "unknown_sprint"),
])
def test_refused(planned, sprint, into, error):
    assert close_sprint(planned, sprint, into) == refused(error)
    assert numbers_in(planned, "may") == [1, 2, 3]


@pytest.mark.parametrize("command", [
    {"do": "plan", "item": 1, "sprint": "may"},
    {"do": "close_sprint", "sprint": "may", "into": None},
    {"do": "close_sprint", "sprint": "june", "into": "may"},
])
def test_closed_sprint_is_unknown(planned, command):
    close_sprint(planned)
    assert planned.handle(command) == refused("unknown_sprint")


def test_closed_sprint_keeps_its_name(planned):
    close_sprint(planned)
    assert add_sprint(planned, "may") == refused("exists")


def test_full_target_changes_nothing(planned):
    add_sprint(planned, "small", 3)
    assert close_sprint(planned, into="small") == refused("sprint_full")
    assert numbers_in(planned, "may") == [1, 2, 3]
    assert run(planned, "plan", 1, sprint="may") == {"ok": True}


def test_closed_sprint_keeps_its_capacity(planned):
    close_sprint(planned)
    run(planned, "set_estimate", 3, hours=11)
    assert run(planned, "reopen", 3) == refused("sprint_full")


def test_protection_covers_closing(planned):
    planned.handle({"do": "protect", "on": True})
    assert close_sprint(planned) == refused("not_allowed")
