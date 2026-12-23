import pytest

from test_bulk import OK
from test_items import change, refused
from test_sprints import assert_full, sprint, summary  # noqa: F401 (fixture)
from tracker import Tracker


@pytest.fixture
def two(sprint):
    """Like `sprint`, with an empty sprint june that holds 10 hours."""
    sprint("add_sprint", sprint="june", capacity=10)
    return sprint


def close(send, name="may", into="june"):
    return send("close_sprint", sprint=name, into=into)


def sprint_of(send, number):
    return send("show", item=number)["sprint"]


@pytest.mark.parametrize("into", ["june", None])
def test_unfinished_items_move_and_done_items_stay(two, into):
    two("plan", item=3, sprint="may")
    two("close", item=3)
    assert close(two, " may ", into) == OK
    assert sprint_of(two, 1) == into
    assert sprint_of(two, 3) == "may"
    assert two("journal", item=1)["entries"][0] == change("sprint", "may", into)
    assert summary(two) == ([3], 0, 100)


def test_archived_items_keep_the_sprint(two):
    two("close", item=1)
    two("archive", item=1)
    assert close(two) == OK
    assert sprint_of(two, 1) == "may"


@pytest.mark.parametrize(
    "fields, error",
    [
        ({"into": "june"}, "bad_value"),
        ({"sprint": "may"}, "bad_value"),
        ({"sprint": None, "into": "june"}, "bad_value"),
        ({"sprint": "may", "into": " "}, "bad_value"),
        ({"sprint": "may", "into": " may "}, "bad_value"),
        ({"sprint": "july", "into": "july"}, "bad_value"),
        ({"sprint": "july", "into": "june"}, "unknown_sprint"),
        ({"sprint": "may", "into": "july"}, "unknown_sprint"),
    ],
)
def test_close_sprint_refuses(two, fields, error):
    assert two("close_sprint", **fields) == refused(error)


@pytest.mark.parametrize(
    "do, fields, error",
    [
        ("plan", {"item": 2, "sprint": "may"}, "unknown_sprint"),
        ("plan", {"item": 1, "sprint": "may"}, "unknown_sprint"),
        ("close_sprint", {"sprint": "may", "into": None}, "unknown_sprint"),
        ("close_sprint", {"sprint": "june", "into": "may"}, "unknown_sprint"),
        ("add_sprint", {"sprint": "may", "capacity": 1}, "exists"),
    ],
)
def test_a_closed_sprint(two, do, fields, error):
    close(two)
    assert two(do, **fields) == refused(error)


def test_a_full_sprint_takes_nothing_and_stays_open(two):
    two("plan", item=2, sprint="june")
    assert_full(two, "close_sprint", sprint="may", into="june")
    assert summary(two, "june") == ([2], 6, 0)
    assert two("plan", item=3, sprint="may") == OK


def test_the_capacity_of_a_closed_sprint_still_holds(two):
    two("close", item=1)
    two("plan", item=2, sprint="may")
    two("close", item=2)
    close(two)
    assert two("reopen", item=1) == OK
    assert two("reopen", item=2) == refused("sprint_full")


def test_closing_is_for_members_only():
    tracker = Tracker()
    for command in [
        {"do": "add_sprint", "sprint": "may", "capacity": 1},
        {"do": "add_user", "user": "gus"},
        {"do": "set_role", "user": "gus", "role": "guest"},
        {"do": "protect", "on": True, "by": "gus"},
    ]:
        tracker.execute(command)
    command = {"do": "close_sprint", "sprint": "may", "into": None, "by": "gus"}
    assert tracker.execute(command) == refused("not_allowed")


def test_bulk_does_not_close_sprints(two):
    change_ = {"do": "close_sprint", "sprint": "may", "into": None}
    assert two("bulk", items=[1], change=change_) == refused("bad_value")
