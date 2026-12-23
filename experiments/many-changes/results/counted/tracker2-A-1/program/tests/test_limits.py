import pytest

from test_items import refused
from tracker import Tracker

OK = {"ok": True}


@pytest.fixture
def limited(send):
    """A program where ann, limited to 1, is doing item 1 and has item 2."""
    send("add_user", user="ann")
    send("add_user", user="bob")
    for number, title in enumerate(["A", "B"], start=1):
        send("create", title=title)
        send("assign", item=number, user="ann")
    send("set_limit", user="ann", limit=1)
    send("start", item=1)
    return send


def test_set_limit_answers_with_the_limit_before(send):
    send("add_user", user="ann")
    assert send("set_limit", user=" ann ", limit=2) == {"ok": True, "before": None}
    assert send("set_limit", user="ann", limit=0) == {"ok": True, "before": 2}
    assert send("set_limit", user="ann", limit=None) == {"ok": True, "before": 0}
    assert send("set_limit", user="ann", limit=1) == {"ok": True, "before": None}


@pytest.mark.parametrize(
    "fields, error",
    [
        ({"user": "ann"}, "bad_value"),
        ({"user": "ann", "limit": -1}, "bad_value"),
        ({"user": "ann", "limit": 1.0}, "bad_value"),
        ({"user": "ann", "limit": True}, "bad_value"),
        ({"user": "ann", "limit": "1"}, "bad_value"),
        ({"limit": 1}, "bad_value"),
        ({"user": "eve", "limit": -1}, "bad_value"),
        ({"user": "eve", "limit": 1}, "unknown_user"),
    ],
)
def test_set_limit_refuses(send, fields, error):
    send("add_user", user="ann")
    assert send("set_limit", **fields) == refused(error)


def test_start_over_the_limit_is_refused_and_changes_nothing(limited):
    journal = limited("journal", item=2)
    assert limited("start", item=2) == refused("too_much_work")
    assert limited("show", item=2)["state"] == "open"
    assert limited("journal", item=2) == journal


def test_a_limit_of_0_allows_nothing(send):
    send("add_user", user="ann")
    send("create", title="A")
    send("assign", item=1, user="ann")
    send("set_limit", user="ann", limit=0)
    assert send("start", item=1) == refused("too_much_work")


def test_assigning_a_doing_item_counts(limited):
    limited("create", title="C")
    limited("start", item=3)
    assert limited("assign", item=3, user="ann") == refused("too_much_work")
    assert limited("show", item=3)["assignee"] is None
    assert limited("assign", item=3, user="bob") == OK


def test_what_does_not_raise_the_number_is_allowed_over_the_limit(limited):
    limited("set_limit", user="ann", limit=2)
    limited("start", item=2)
    assert limited("set_limit", user="ann", limit=0)["ok"]
    assert limited("show", item=1)["state"] == "doing"
    assert limited("show", item=2)["state"] == "doing"
    assert limited("edit", item=1, title="New") == OK
    assert limited("assign", item=1, user="ann") == OK
    assert limited("close", item=1) == OK
    assert limited("reopen", item=1) == OK
    assert limited("start", item=1) == refused("too_much_work")


@pytest.mark.parametrize("command", [("close", {}), ("assign", {"user": None})])
def test_room_is_free_again(limited, command):
    do, fields = command
    limited(do, item=1, **fields)
    assert limited("start", item=2) == OK


def test_no_limit_again_with_null(limited):
    limited("set_limit", user="ann", limit=None)
    assert limited("start", item=2) == OK


def test_wrong_state_comes_before_too_much_work(limited):
    assert limited("start", item=1) == refused("wrong_state")


def test_starting_a_blocked_item_counts_against_the_limit(limited):
    limited("create", title="C")
    limited("block", item=2, blocker=3)
    assert limited("start", item=2) == refused("too_much_work")


def test_blocked_comes_before_too_much_work():
    tracker = Tracker()

    def close_one_and_start_one(command):
        tracker._items[1]["state"] = "done"
        tracker._items[2]["state"] = "doing"
        return {}

    tracker._commands["later"] = close_one_and_start_one
    for command in [
        {"do": "add_user", "user": "ann"},
        {"do": "set_limit", "user": "ann", "limit": 0},
        {"do": "create", "title": "A"},
        {"do": "create", "title": "B"},
        {"do": "assign", "item": 2, "user": "ann"},
        {"do": "block", "item": 1, "blocker": 2},
    ]:
        tracker.execute(command)
    assert tracker.execute({"do": "later"}) == refused("blocked")


def test_commands_added_later_are_limited():
    tracker = Tracker()

    def start_all(command):
        for item in tracker._items.values():
            item["state"] = "doing"
        return {}

    tracker._commands["later"] = start_all
    tracker.execute({"do": "add_user", "user": "ann"})
    tracker.execute({"do": "create", "title": "A"})
    tracker.execute({"do": "assign", "item": 1, "user": "ann"})
    tracker.execute({"do": "set_limit", "user": "ann", "limit": 0})
    assert tracker.execute({"do": "later"}) == refused("too_much_work")
    assert tracker.execute({"do": "show", "item": 1})["state"] == "open"
