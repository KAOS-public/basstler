import pytest

from test_tracker import journal, refused, run
from tracker import Tracker


OK = {"ok": True}
CYCLE = refused("cycle")


@pytest.fixture
def items():
    """Five open items."""
    tracker = Tracker()
    for _ in range(5):
        run(tracker, "create", title="t")
    return tracker


def merge(tracker, item=1, into=2, **fields):
    return run(tracker, "merge", item=item, into=into, **fields)


def show(tracker, number):
    return run(tracker, "show", item=number)


def snapshot(tracker):
    return [(show(tracker, n), journal(tracker, n)) for n in range(1, 6)]


def test_merge_moves_labels_parts_and_waiting_items(items):
    for number, label in ((1, "b"), (1, "c"), (2, "a"), (2, "c")):
        run(items, "add_label", item=number, label=label)
    run(items, "set_parent", item=3, parent=1)
    run(items, "block", item=4, blocker=1)
    run(items, "block", item=5, blocker=1)
    run(items, "block", item=5, blocker=2)
    assert merge(items) == OK
    assert show(items, 1)["state"] == "done"
    assert show(items, 1)["labels"] == ["b", "c"]
    assert show(items, 2)["labels"] == ["a", "b", "c"]
    assert show(items, 2)["state"] == "open"
    assert show(items, 3)["parent"] == 2
    assert show(items, 4)["blocked_by"] == [2]
    assert show(items, 5)["blocked_by"] == [2]


def test_item_stops_waiting_and_into_does_not_take_its_blockers(items):
    run(items, "block", item=1, blocker=3)
    run(items, "start", item=2)
    assert merge(items) == OK
    assert show(items, 1)["blocked_by"] == []
    assert show(items, 1)["state"] == "done"
    assert show(items, 2)["blocked_by"] == []
    assert show(items, 2)["state"] == "doing"


def test_merge_is_accepted_while_item_is_blocked(items):
    run(items, "block", item=1, blocker=3)
    assert run(items, "close", item=1) == refused("blocked")
    assert merge(items) == OK


def test_item_may_wait_for_or_be_a_part_of_into(items):
    run(items, "block", item=1, blocker=2)
    run(items, "set_parent", item=1, parent=2)
    assert merge(items) == OK
    assert show(items, 1)["parent"] == 2


def test_done_waiting_items_and_parts_move_too(items):
    run(items, "block", item=3, blocker=1)
    run(items, "set_parent", item=4, parent=1)
    run(items, "close", item=4)
    run(items, "close", item=5)
    run(items, "block", item=3, blocker=5)
    assert merge(items) == OK
    assert show(items, 3)["blocked_by"] == [2, 5]
    assert show(items, 4)["parent"] == 2
    assert show(items, 4)["state"] == "done"


def test_merge_is_journaled(items):
    run(items, "add_label", item=1, label="x")
    run(items, "block", item=1, blocker=3)
    run(items, "block", item=4, blocker=1)
    run(items, "add_user", user="ann")
    merge(items, by="ann")
    assert journal(items, 1)[:2] == [
        {"field": "blocked_by", "from": [3], "to": [], "by": "ann"},
        {"field": "state", "from": "open", "to": "done", "by": "ann"}]
    assert journal(items, 2) == [
        {"field": "labels", "from": [], "to": ["x"], "by": "ann"}]
    assert journal(items, 4)[0] == {
        "field": "blocked_by", "from": [1], "to": [2], "by": "ann"}


@pytest.mark.parametrize("links", [
    [("block", {"item": 2, "blocker": 1})],
    [("block", {"item": 2, "blocker": 3}),
     ("block", {"item": 3, "blocker": 1})],
    [("set_parent", {"item": 2, "parent": 1})],
    [("set_parent", {"item": 3, "parent": 1}),
     ("set_parent", {"item": 2, "parent": 3})],
])
def test_merge_refuses_cycles_and_changes_nothing(items, links):
    run(items, "add_label", item=1, label="x")
    for do, fields in links:
        assert run(items, do, **fields)["ok"]
    before = snapshot(items)
    assert merge(items) == CYCLE
    assert snapshot(items) == before


@pytest.mark.parametrize("closed, item, into, code", [
    ((), 1, 1, "bad_value"), ((), 9, 9, "bad_value"),
    ((1,), 1, 1, "bad_value"), ((), 9, 1, "unknown_item"),
    ((1,), 1, 9, "unknown_item"), ((1,), 1, 2, "wrong_state"),
    ((2,), 1, 2, "wrong_state"),
])
def test_merge_refusals(items, closed, item, into, code):
    for number in closed:
        run(items, "close", item=number)
    assert merge(items, item, into) == refused(code)


@pytest.mark.parametrize("number", [1, 2])
def test_merge_of_an_archived_item_is_refused(items, number):
    run(items, "close", item=number)
    run(items, "archive", item=number)
    assert merge(items) == refused("archived")


def test_an_archived_part_stops_the_merge(items):
    run(items, "set_parent", item=3, parent=1)
    run(items, "close", item=3)
    run(items, "archive", item=3)
    before = snapshot(items)
    assert merge(items) == refused("archived")
    assert snapshot(items) == before


def test_an_archived_waiting_item_stops_the_merge(items):
    run(items, "close", item=1)
    run(items, "block", item=3, blocker=1)  # 3 is open, so it may wait
    run(items, "close", item=3)
    run(items, "archive", item=3)
    run(items, "reopen", item=1)
    before = snapshot(items)
    assert merge(items) == refused("archived")
    assert snapshot(items) == before


@pytest.mark.parametrize("link", [
    ("set_parent", {"item": 3, "parent": 1}),
    ("block", {"item": 3, "blocker": 1}),
])
@pytest.mark.parametrize("done", [1, 2])
def test_archived_comes_before_wrong_state(items, link, done):
    run(items, link[0], **link[1])
    if link[0] == "block":
        run(items, "close", item=1)
        run(items, "close", item=3)
    else:
        run(items, "close", item=3)
    run(items, "archive", item=3)
    run(items, "close", item=done)
    assert show(items, done)["state"] == "done"
    assert merge(items) == refused("archived")
