"""Estimated hours and the load of a user."""

import pytest

from test_blocking import OK
from test_items import entry, journal, refused, send  # noqa: F401


def was(hours):
    return {"ok": True, "before": hours}


def load(hours, count, share):
    return {"ok": True, "hours": hours, "count": count, "share": share}


@pytest.fixture
def work(send):
    """Ann has items 1 (2 hours) and 2 (0 hours); item 3 (1 hour) is free."""
    send("add_user", user="Ann")
    for title in "abc":
        send("create", title=title)
    send("assign", item=1, user="Ann")
    send("assign", item=2, user="Ann")
    send("set_estimate", item=1, hours=2)
    send("set_estimate", item=3, hours=1)
    return send


def test_set_estimate_answers_before_and_is_shown_and_journaled(send):
    send("create", title="a")
    assert send("show", item=1)["estimate"] == 0
    assert send("set_estimate", item=1, hours=5) == was(0)
    assert send("set_estimate", item=1, hours=5.0) == was(5)
    assert send("set_estimate", item=1, hours=0) == was(5)
    assert send("journal", item=1) == journal(
        entry("estimate", 5, 0), entry("estimate", 0, 5))


@pytest.mark.parametrize("hours", [-1, 1.5, "1", True, None])
def test_bad_hours_come_before_unknown_item(send, hours):
    assert send("set_estimate", item=9, hours=hours) == refused("bad_value")


def test_set_estimate_unknown_and_archived_item(send):
    assert send("set_estimate", item=1, hours=1) == refused("unknown_item")
    send("create", title="a")
    send("close", item=1)
    assert send("set_estimate", item=1, hours=3) == was(0)
    send("archive", item=1)
    assert send("set_estimate", item=1, hours=3) == refused("archived")
    assert send("show", item=1)["estimate"] == 3


def test_load_sums_counts_and_rounds_the_share_down(work):
    assert work("load", user=" Ann ") == load(2, 2, 66)
    assert work("load", user=None) == load(1, 1, 33)


def test_done_and_archived_items_count_nowhere(work):
    work("close", item=1)
    assert work("load", user="Ann") == load(0, 1, 0)
    work("archive", item=1)
    assert work("load", user="Ann") == load(0, 1, 0)
    work("unarchive", item=1)
    work("reopen", item=1)
    work("close", item=3)
    assert work("load", user="Ann") == load(2, 2, 100)


def test_share_of_no_hours_is_100(send):
    send("add_user", user="Ann")
    assert send("load", user="Ann") == load(0, 0, 100)


@pytest.mark.parametrize("user", ["ann", " ", "Bo"])
def test_load_of_unknown_user(work, user):
    assert work("load", user=user) == refused("unknown_user")


def test_load_ignores_first(work):
    assert work("load", user="Ann", first=0) == load(2, 2, 66)
