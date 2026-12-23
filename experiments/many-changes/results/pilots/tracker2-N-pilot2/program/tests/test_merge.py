import pytest

from helpers import refused, run


@pytest.fixture
def items(tracker):
    """Items 1 to 5, all open and unrelated."""
    for title in ["Two", "Three", "Four", "Five"]:
        tracker.handle({"do": "create", "title": title})
    return tracker


def merge(tracker, item=1, into=2, **fields):
    return run(tracker, "merge", item, into=into, **fields)


def field(tracker, item, name):
    return run(tracker, "show", item)[name]


def snapshot(tracker):
    return [(run(tracker, "show", item), run(tracker, "journal", item))
            for item in range(1, 6)]


def assert_refused(tracker, code, item=1, into=2):
    before = snapshot(tracker)
    assert merge(tracker, item, into) == refused(code)
    assert snapshot(tracker) == before


@pytest.mark.parametrize("state_command", ["show", "start"])
def test_merged_item_is_done_and_keeps_no_blockers(items, state_command):
    run(items, state_command, 1)
    run(items, "block", 1, blocker=3)
    assert merge(items) == {"ok": True}
    assert field(items, 1, "state") == "done"
    assert field(items, 1, "blocked_by") == []
    assert field(items, 2, "state") == "open"
    assert field(items, 2, "blocked_by") == []


def test_labels_are_added(items):
    for item, label in [(1, "b"), (1, "a"), (2, "c"), (2, "b")]:
        run(items, "add_label", item, label=label)
    merge(items)
    assert field(items, 2, "labels") == ["a", "b", "c"]
    assert field(items, 1, "labels") == ["a", "b"]


def test_parts_move(items):
    run(items, "set_parent", 3, parent=1)
    run(items, "set_parent", 4, parent=1)
    run(items, "close", 4)
    assert merge(items) == {"ok": True}
    assert [field(items, item, "parent") for item in (3, 4)] == [2, 2]
    assert run(items, "close", 2) == refused("open_parts")


def test_waiting_items_wait_for_the_other_one(items):
    run(items, "block", 3, blocker=1)
    run(items, "block", 4, blocker=1)
    run(items, "block", 4, blocker=2)
    run(items, "block", 4, blocker=5)
    assert merge(items) == {"ok": True}
    assert field(items, 3, "blocked_by") == [2]
    assert field(items, 4, "blocked_by") == [2, 5]
    assert run(items, "close", 3) == refused("blocked")


def test_done_item_that_waits_moves_too_and_stays_done(items):
    run(items, "close", 1)
    run(items, "block", 3, blocker=1)
    run(items, "close", 3)
    run(items, "reopen", 1)
    assert merge(items) == {"ok": True}
    assert field(items, 3, "blocked_by") == [2]
    assert field(items, 3, "state") == "done"


def test_changes_are_journalled(items):
    run(items, "block", 3, blocker=1)
    merge(items)
    assert run(items, "journal", 3)["entries"][0] == {
        "field": "blocked_by", "from": [1], "to": [2], "by": None}
    assert run(items, "journal", 1)["entries"][0] == {
        "field": "state", "from": "open", "to": "done", "by": None}


@pytest.mark.parametrize("item", [1, 9])
def test_same_item_twice(items, item):
    assert_refused(items, "bad_value", item, item)


@pytest.mark.parametrize("item, into", [(9, 1), (1, 9)])
def test_unknown_item(items, item, into):
    assert_refused(items, "unknown_item", item, into)


@pytest.mark.parametrize("done", [1, 2])
def test_done_item_is_not_merged(items, done):
    run(items, "close", done)
    assert_refused(items, "wrong_state")


@pytest.mark.parametrize("command", ["block", "set_parent"])
@pytest.mark.parametrize("chain", [[2, 1], [2, 3, 1]])
def test_cycle(items, command, chain):
    """Item 2 waits for, or is a part of, item 1, directly or over item 3."""
    other = {"block": "blocker", "set_parent": "parent"}[command]
    for lower, upper in zip(chain, chain[1:]):
        run(items, command, lower, **{other: upper})
    assert_refused(items, "cycle")


def test_the_other_direction_is_no_cycle(items):
    run(items, "block", 1, blocker=2)
    run(items, "set_parent", 1, parent=2)
    assert merge(items) == {"ok": True}


@pytest.mark.parametrize("archived", [1, 2])
def test_archived_item_named(items, archived):
    run(items, "close", archived)
    run(items, "archive", archived)
    assert_refused(items, "archived")


def test_archived_part_would_change(items):
    run(items, "set_parent", 3, parent=1)
    run(items, "close", 3)
    run(items, "archive", 3)
    run(items, "close", 2)
    assert_refused(items, "archived")


def test_archived_waiting_item_comes_before_cycle(items):
    run(items, "close", 1)
    run(items, "block", 3, blocker=1)
    run(items, "close", 3)
    run(items, "archive", 3)
    run(items, "reopen", 1)
    run(items, "block", 2, blocker=1)
    assert_refused(items, "archived")


def test_merge_is_protected(items):
    items.handle({"do": "protect", "on": True})
    assert merge(items) == refused("not_allowed")
