"""Archived items: hidden from lists and protected from changes."""

import pytest

from test_blocking import OK
from test_items import entry, journal, refused, send  # noqa: F401

ARCHIVED = refused("archived")


@pytest.fixture
def chain(send):
    """All done: 3 is a part of 2, which is a part of 1; 4 stands alone."""
    send("add_user", user="Ann")
    send("create", title="a")
    send("create", title="b", parent=1)
    send("create", title="c", parent=2)
    send("create", title="d")
    for item in (3, 2, 1, 4):
        assert send("close", item=item) == OK
    return send


def listed(answer):
    return [found["item"] for found in answer["items"]]


def test_archive_and_unarchive_are_shown_and_journaled(chain):
    assert chain("show", item=4)["archived"] is False
    assert chain("archive", item=4) == OK
    assert chain("show", item=4)["archived"] is True
    assert chain("unarchive", item=4) == OK
    assert chain("journal", item=4) == journal(
        entry("archived", True, False),
        entry("archived", False, True),
        entry("state", "open", "done"))


@pytest.mark.parametrize("state_command", [None, "start"])
def test_only_done_items_can_be_archived(send, state_command):
    send("create", title="a")
    if state_command:
        send(state_command, item=1)
    assert send("archive", item=1) == refused("wrong_state")
    assert send("unarchive", item=1) == refused("wrong_state")


@pytest.mark.parametrize("do", ["archive", "unarchive"])
def test_unknown_item(send, do):
    assert send(do, item=1) == refused("unknown_item")


@pytest.mark.parametrize("condition", [
    {}, {"state": "done"}, {"text": "d"}, {"assignee": None}])
def test_archived_item_is_in_no_list(chain, condition):
    chain("archive", item=4)
    do = "list" if set(condition) <= {"state"} else "search"
    assert 4 not in listed(chain(do, **condition))
    chain("unarchive", item=4)
    assert 4 in listed(chain(do, **condition))


@pytest.mark.parametrize("do, fields", [
    ("archive", {}),
    ("start", {}),
    ("close", {}),
    ("reopen", {}),
    ("set_priority", {"priority": 3}),
    ("edit", {"title": "x"}),
    ("add_label", {"label": "x"}),
    ("remove_label", {"label": "x"}),
    ("assign", {"user": "Ann"}),
    ("block", {"blocker": 1}),
    ("unblock", {"blocker": 1}),
    ("set_parent", {"parent": None}),
])
def test_commands_on_an_archived_item_are_refused(chain, do, fields):
    chain("archive", item=4)
    before = chain("show", item=4)
    assert chain(do, item=4, **fields) == ARCHIVED
    assert chain("show", item=4) == before


@pytest.mark.parametrize("do, fields", [
    ("block", {"item": 1, "blocker": 4}),
    ("unblock", {"item": 1, "blocker": 4}),
    ("set_parent", {"item": 1, "parent": 4}),
    ("create", {"title": "e", "parent": 4}),
])
def test_naming_an_archived_item_is_refused(chain, do, fields):
    chain("archive", item=4)
    assert chain(do, **fields) == ARCHIVED


def test_earlier_errors_come_before_archived(chain):
    chain("archive", item=4)
    assert chain("edit", item=4, title=" ") == refused("bad_value")
    assert chain("block", item=4, blocker=9) == refused("unknown_item")
    assert chain("assign", item=4, user="Bo") == refused("unknown_user")


@pytest.mark.parametrize("do, fields", [
    ("reopen", {"item": 3}),
    ("reopen", {"item": 2}),
    ("create", {"title": "e", "parent": 3}),
])
def test_nothing_reopens_an_archived_whole(chain, do, fields):
    chain("archive", item=1)
    assert chain(do, **fields) == ARCHIVED
    assert listed(chain("list", state="done")) == [2, 3, 4]
    assert chain("create", title="next")["item"] == 5


def test_open_item_cannot_move_below_an_archived_one(chain):
    chain("reopen", item=4)
    chain("archive", item=1)
    assert chain("set_parent", item=4, parent=3) == ARCHIVED
    assert chain("show", item=4)["parent"] is None


def test_changes_that_leave_the_archived_item_alone_are_accepted(chain):
    chain("archive", item=1)
    assert chain("set_parent", item=4, parent=3)["ok"]
    assert chain("edit", item=3, title="x") == OK
    assert chain("set_parent", item=2, parent=None) == {
        "ok": True, "before": 1}
    assert chain("reopen", item=3) == OK


def test_archived_blocker_counts_as_done(chain):
    chain("create", title="e")
    chain("block", item=5, blocker=4)
    chain("archive", item=4)
    assert chain("show", item=5)["blocked_by"] == [4]
    assert chain("start", item=5) == OK
    assert chain("close", item=5) == OK


def test_archived_part_counts_as_done(chain):
    chain("reopen", item=1)
    chain("archive", item=2)
    assert chain("close", item=1) == OK
