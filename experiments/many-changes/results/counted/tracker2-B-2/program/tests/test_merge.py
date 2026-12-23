"""Merging two items that turned out to be the same."""

import pytest

from test_blocking import OK
from test_items import entry, journal, refused, send  # noqa: F401


@pytest.fixture
def four(send):
    """A program with the items 1 to 4."""
    for title in "abcd":
        send("create", title=title)
    return send


def merge(send, item=1, into=2, **fields):
    return send("merge", item=item, into=into, **fields)


def field(send, name, *items):
    return [send("show", item=item)[name] for item in items]


def test_labels_are_added_and_item_becomes_done(four):
    for item, label in ((1, "x"), (1, "y"), (2, "y"), (2, "a")):
        four("add_label", item=item, label=label)
    assert merge(four) == OK
    assert field(four, "labels", 1, 2) == [["x", "y"], ["a", "x", "y"]]
    assert field(four, "state", 1, 2) == ["done", "open"]
    assert four("journal", item=1) == journal(
        entry("state", "open", "done"),
        entry("labels", ["x"], ["x", "y"]),
        entry("labels", [], ["x"]))
    assert four("journal", item=2)["entries"][0] == entry(
        "labels", ["a", "y"], ["a", "x", "y"])


def test_parts_move_and_item_keeps_its_parent(four):
    four("set_parent", item=3, parent=1)
    four("set_parent", item=4, parent=3)
    four("set_parent", item=1, parent=2)
    assert merge(four) == OK
    assert field(four, "parent", 1, 3, 4) == [2, 2, 3]
    assert four("journal", item=3)["entries"][0] == entry("parent", 1, 2)


def test_waiters_wait_for_into_and_item_waits_for_nothing(four):
    four("block", item=3, blocker=1)
    four("block", item=4, blocker=1)
    four("block", item=4, blocker=2)
    assert merge(four) == OK
    assert field(four, "blocked_by", 3, 4) == [[2], [2]]
    assert four("journal", item=3)["entries"][0] == entry(
        "blocked_by", [1], [2])


def test_own_blockers_are_dropped_not_moved(four):
    four("block", item=1, blocker=2)
    four("block", item=1, blocker=3)
    four("start", item=2)
    assert merge(four) == OK
    assert field(four, "blocked_by", 1, 2) == [[], []]
    assert field(four, "state", 1, 2) == ["done", "doing"]
    assert four("journal", item=1)["entries"][:2] == [
        entry("blocked_by", [2, 3], []), entry("state", "open", "done")]


def test_done_waiter_changes_and_stays_done(four):
    four("block", item=3, blocker=1)
    four("close", item=1)
    four("close", item=3)
    four("reopen", item=1)
    assert merge(four) == OK
    assert field(four, "blocked_by", 3) == [[2]]
    assert field(four, "state", 3) == ["done"]


@pytest.mark.parametrize("item, into", [(1, 1), (9, 9)])
def test_same_item_twice(four, item, into):
    assert merge(four, item, into) == refused("bad_value")


@pytest.mark.parametrize("item, into", [(9, 1), (1, 9)])
def test_unknown_item(four, item, into):
    assert merge(four, item, into) == refused("unknown_item")


@pytest.mark.parametrize("done", [1, 2])
def test_done_is_wrong_state(four, done):
    four("close", item=done)
    assert merge(four) == refused("wrong_state")


@pytest.mark.parametrize("command, chain", [
    ("block", [(2, 1)]),
    ("block", [(2, 3), (3, 1)]),
    ("set_parent", [(2, 1)]),
    ("set_parent", [(2, 3), (3, 1)]),
])
def test_cycle_changes_nothing(four, command, chain):
    key = "blocker" if command == "block" else "parent"
    for item, other in chain:
        four(command, item=item, **{key: other})
    four("add_label", item=1, label="x")
    before = [four("show", item=item) for item in (1, 2, 3)]
    assert merge(four) == refused("cycle")
    assert [four("show", item=item) for item in (1, 2, 3)] == before


def test_archived_part_refuses(four):
    four("set_parent", item=3, parent=1)
    four("close", item=3)
    four("archive", item=3)
    assert merge(four) == refused("archived")
    assert field(four, "state", 1) == ["open"]


def test_archived_waiter_refuses(four):
    four("block", item=3, blocker=1)
    # The waiter can only be closed while its blocker is done.
    four("close", item=1)
    four("close", item=3)
    four("archive", item=3)
    four("reopen", item=1)
    assert merge(four) == refused("archived")
    assert field(four, "state", 1) == ["open"]


@pytest.mark.parametrize("archived", [1, 2])
def test_archived_named_item(four, archived):
    four("close", item=archived)
    four("archive", item=archived)
    assert merge(four) == refused("archived")


def test_users_and_protection(four):
    assert merge(four, by="ann") == refused("unknown_user")
    assert merge(four, 1, 1, by="ann") == refused("bad_value")
    four("add_user", user="ann")
    four("protect", on=True, by="ann")
    assert merge(four) == refused("not_allowed")
    assert merge(four, by="ann") == OK
    assert four("journal", item=1)["entries"][0]["by"] == "ann"


def test_part_of_into_can_be_merged_into_it(four):
    four("set_parent", item=1, parent=2)
    four("set_parent", item=3, parent=1)
    assert merge(four) == OK
    assert field(four, "parent", 1, 3) == [2, 2]


def test_archived_blocker_of_item_does_not_refuse(four):
    four("block", item=1, blocker=3)
    four("close", item=3)
    four("archive", item=3)
    assert merge(four) == OK
    assert field(four, "blocked_by", 1) == [[]]
