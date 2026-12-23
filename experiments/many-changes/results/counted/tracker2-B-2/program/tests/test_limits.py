"""Limits on how many of a user's items can be doing."""

import pytest

from test_items import entry, journal, refused, send  # noqa: F401

OK = {"ok": True}
FULL = refused("too_much_work")


@pytest.fixture
def busy(send):
    """ann has items 1 (doing) and 2 (open) and the limit 1."""
    send("add_user", user="ann")
    for item in (1, 2):
        send("create", title="a")
        send("assign", item=item, user="ann")
    send("start", item=1)
    send("set_limit", user="ann", limit=1)
    return send


def state(send, item):
    return send("show", item=item)["state"]


def test_set_limit_answers_the_limit_before(send):
    send("add_user", user="ann")
    for limit, before in [(2, None), (0.0, 2), (None, 0), (None, None)]:
        assert send("set_limit", user=" ann ", limit=limit) == {
            "ok": True, "before": before}


@pytest.mark.parametrize("limit", [-1, 1.5, "1", True])
def test_bad_limit_comes_before_unknown_user(busy, limit):
    assert busy("set_limit", user="bob", limit=limit) == refused("bad_value")
    assert busy("set_limit", user="ann", limit=1, by="bob") == refused(
        "unknown_user")
    assert busy("set_limit", user="ann", limit=limit, by="bob") == refused(
        "bad_value")


def test_set_limit_of_unknown_user(busy):
    assert busy("set_limit", user="bob", limit=1) == refused("unknown_user")


def test_protected_set_limit_needs_a_member(busy):
    busy("protect", on=True)
    assert busy("set_limit", user="ann", limit=5) == refused("not_allowed")
    assert busy("set_limit", user="ann", limit=5, by="ann")["before"] == 1


def test_start_above_the_limit_changes_nothing(busy):
    before = busy("journal", item=2)
    assert busy("start", item=2) == FULL
    assert state(busy, 2) == "open"
    assert busy("journal", item=2) == before


@pytest.mark.parametrize("limit", [2, None])
def test_start_within_the_limit(busy, limit):
    busy("set_limit", user="ann", limit=limit)
    assert busy("start", item=2) == OK


def test_limit_below_the_present_number(busy):
    busy("set_limit", user="ann", limit=0)
    assert state(busy, 1) == "doing"
    assert busy("assign", item=1, user="ann") == OK
    assert busy("edit", item=1, title="b") == OK
    assert busy("close", item=1) == OK


def test_assigning_a_doing_item(busy):
    busy("assign", item=2, user=None)
    assert busy("start", item=2) == OK
    assert busy("assign", item=2, user="ann") == FULL
    assert busy("show", item=2)["assignee"] is None
    assert busy("journal", item=2) == journal(
        entry("state", "open", "doing"),
        entry("assignee", "ann", None),
        entry("assignee", None, "ann"))


def test_assigning_an_open_item_to_a_full_user(busy):
    busy("assign", item=2, user=None)
    assert busy("assign", item=2, user="ann") == OK


@pytest.mark.parametrize("command, code", [
    ({"item": 1}, "wrong_state"),
    ({"item": 9}, "unknown_item"),
])
def test_other_errors_come_first(busy, command, code):
    assert busy("start", **command) == refused(code)


def test_blocked_and_unknown_giver_come_first(busy):
    assert busy("start", item=2, by="bob") == refused("unknown_user")
    busy("block", item=2, blocker=1)
    # A waiting item may be started, so only the limit is in its way.
    assert busy("start", item=2) == refused("too_much_work")
