import pytest

from test_items import refused
from tracker import DOING, Tracker


def do(tracker, name, **values):
    return tracker.handle({"do": name, **values})


def limit(tracker, number, user="ann"):
    return do(tracker, "set_limit", user=user, limit=number)


def state(tracker, item):
    return do(tracker, "show", item=item)["state"]


@pytest.fixture
def work():
    """Items 1 to 3 belong to ann; item 1 is doing and ann's limit is 1."""
    tracker = Tracker()
    do(tracker, "add_user", user="ann")
    do(tracker, "add_user", user="bob")
    for number in (1, 2, 3):
        do(tracker, "create", title="x")
        do(tracker, "assign", item=number, user="ann")
    do(tracker, "start", item=1)
    assert limit(tracker, 1) == {"ok": True, "before": None}
    return tracker


def test_set_limit_answers_before(work):
    assert limit(work, 0, " ann ") == {"ok": True, "before": 1}
    assert limit(work, None) == {"ok": True, "before": 0}
    assert limit(work, 5) == {"ok": True, "before": None}


@pytest.mark.parametrize("values", [
    {"user": "ann"}, {"user": "ann", "limit": -1},
    {"user": "ann", "limit": True}, {"user": "ann", "limit": 1.0},
    {"user": "ann", "limit": "1"}, {"user": "", "limit": 1},
    {"limit": 1}, {"user": "eve", "limit": -1},
])
def test_set_limit_bad_value(work, values):
    assert do(work, "set_limit", **values) == refused("bad_value")
    assert limit(work, 1)["before"] == 1


def test_set_limit_unknown_user(work):
    assert limit(work, 1, "eve") == refused("unknown_user")


def test_set_limit_is_protected(work):
    do(work, "protect", on=True)
    assert limit(work, 9) == refused("not_allowed")


def test_start_above_limit_changes_nothing(work):
    journal = do(work, "journal", item=2)
    assert do(work, "start", item=2) == refused("too_much_work")
    assert state(work, 2) == "open"
    assert do(work, "journal", item=2) == journal


@pytest.mark.parametrize("number", [2, None])
def test_start_within_limit(work, number):
    limit(work, number)
    assert do(work, "start", item=2) == {"ok": True}


def test_limit_counts_only_the_users_own_items(work):
    do(work, "assign", item=2, user=None)
    do(work, "assign", item=3, user="bob")
    assert do(work, "start", item=2) == {"ok": True}
    assert do(work, "start", item=3) == {"ok": True}


@pytest.mark.parametrize("other", ["bob", None])
def test_doing_item_is_not_assigned_above_limit(work, other):
    do(work, "assign", item=2, user=other)
    do(work, "start", item=2)
    answer = do(work, "assign", item=2, user="ann")
    assert answer == refused("too_much_work")
    assert do(work, "show", item=2)["assignee"] == other


def test_limit_below_present_number_changes_nothing(work):
    limit(work, 0)
    assert state(work, 1) == "doing"
    assert do(work, "assign", item=1, user="ann") == {"ok": True}
    assert do(work, "edit", item=1, title="y") == {"ok": True}
    assert do(work, "close", item=1) == {"ok": True}


def test_wrong_state_and_blocked_come_first(work):
    assert do(work, "start", item=1) == refused("wrong_state")
    do(work, "block", item=2, blocker=3)
    assert do(work, "close", item=2) == refused("blocked")


def test_archived_comes_first(work):
    do(work, "close", item=2)
    do(work, "archive", item=2)
    assert do(work, "start", item=2) == refused("archived")


def test_later_command_cannot_exceed_limit(work):
    def rush(command):
        work._set_limit({"user": "bob", "limit": 7})
        work._find(command).state = DOING
        return {}

    work._commands["rush"] = rush
    assert do(work, "rush", item=2) == refused("too_much_work")
    assert state(work, 2) == "open"
    assert limit(work, None, "bob")["before"] is None


def test_later_command_may_swap_doing_items(work):
    def swap(command):
        work._find(command).state = "open"
        work._find(command, "other").state = DOING
        return {}

    work._commands["swap"] = swap
    assert do(work, "swap", item=1, other=2) == {"ok": True}
