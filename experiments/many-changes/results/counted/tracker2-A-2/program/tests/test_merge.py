import pytest

from test_items import refused
from tracker import Tracker


def do(tracker, name, **values):
    return tracker.handle({"do": name, **values})


def done_all(tracker, name, *items):
    for item in items:
        assert do(tracker, name, item=item)["ok"]


def merge(tracker, item=1, into=2, **values):
    return do(tracker, "merge", item=item, into=into, **values)


def field(tracker, name, item):
    return do(tracker, "show", item=item)[name]


def block(tracker, item, blocker):
    assert do(tracker, "block", item=item, blocker=blocker) == {"ok": True}


def part(tracker, item, parent):
    assert do(tracker, "set_parent", item=item, parent=parent)["ok"]


def everything(tracker):
    return [(do(tracker, "show", item=item), do(tracker, "journal", item=item))
            for item in range(1, 6)]


@pytest.fixture
def five():
    tracker = Tracker()
    for title in "abcde":
        do(tracker, "create", title=title)
    return tracker


def test_merge_moves_labels_parts_and_waiting_items(five):
    for item, label in [(1, "x"), (1, "both"), (2, "both"), (2, "y")]:
        do(five, "add_label", item=item, label=label)
    part(five, 3, 1)
    part(five, 1, 5)
    block(five, 4, 1)
    block(five, 4, 2)
    block(five, 3, 1)
    block(five, 1, 5)
    block(five, 2, 5)
    assert merge(five) == {"ok": True}
    assert field(five, "labels", 2) == ["both", "x", "y"]
    assert field(five, "labels", 1) == ["both", "x"]
    assert field(five, "parent", 3) == 2
    assert field(five, "parent", 1) == 5
    assert field(five, "blocked_by", 4) == [2]
    assert field(five, "blocked_by", 3) == [2]
    assert field(five, "blocked_by", 2) == [5]
    assert field(five, "blocked_by", 1) == []
    assert field(five, "state", 1) == "done"
    assert field(five, "state", 2) == "open"


def test_merge_is_journaled(five):
    block(five, 1, 3)
    assert merge(five, by="ann") == {"ok": True}
    assert do(five, "journal", item=1, first=2)["entries"] == [
        {"field": "blocked_by", "from": [3], "to": [], "by": "ann"},
        {"field": "state", "from": "open", "to": "done", "by": "ann"}]


def test_waiting_item_with_open_parts_can_be_merged(five):
    block(five, 1, 3)
    part(five, 4, 1)
    do(five, "start", item=2)
    assert merge(five) == {"ok": True}
    assert field(five, "state", 1) == "done"


@pytest.mark.parametrize("item", [1, 9])
def test_same_item_twice(five, item):
    assert merge(five, item, item) == refused("bad_value")


@pytest.mark.parametrize("item, into", [(9, 1), (1, 9)])
def test_unknown_item(five, item, into):
    assert merge(five, item, into) == refused("unknown_item")


@pytest.mark.parametrize("done", [(1,), (2,), (1, 2)])
def test_done_item_is_not_merged(five, done):
    done_all(five, "close", *done)
    before = everything(five)
    assert merge(five) == refused("wrong_state")
    assert everything(five) == before


@pytest.mark.parametrize("waits, parts", [
    ([(2, 1)], []),
    ([(2, 3), (3, 1)], []),
    ([(3, 1), (2, 4), (4, 3)], []),
    ([], [(2, 1)]),
    ([], [(3, 1), (2, 3)]),
])
def test_merge_that_makes_a_cycle(five, waits, parts):
    for item, blocker in waits:
        block(five, item, blocker)
    for item, parent in parts:
        part(five, item, parent)
    before = everything(five)
    assert merge(five) == refused("cycle")
    assert everything(five) == before


@pytest.mark.parametrize("waits, parts", [
    ([(1, 2)], []),
    ([(1, 3), (3, 2)], []),
    ([], [(1, 2)]),
])
def test_item_that_waits_for_or_is_part_of_into(five, waits, parts):
    for item, blocker in waits:
        block(five, item, blocker)
    for item, parent in parts:
        part(five, item, parent)
    assert merge(five) == {"ok": True}


@pytest.mark.parametrize("item, into", [(3, 2), (2, 3)])
def test_archived_item_is_not_merged(five, item, into):
    done_all(five, "close", 3)
    done_all(five, "archive", 3)
    assert merge(five, item, into) == refused("archived")


def done_part_of_first(tracker):
    done_all(tracker, "close", 3)
    part(tracker, 3, 1)


def done_waiting_for_first(tracker):
    block(tracker, 3, 1)
    done_all(tracker, "close", 1, 3)
    done_all(tracker, "reopen", 1)


@pytest.mark.parametrize("tie", [done_part_of_first, done_waiting_for_first])
@pytest.mark.parametrize("cycle", [False, True])
def test_merge_that_would_change_archived_item(five, tie, cycle):
    tie(five)
    done_all(five, "archive", 3)
    if cycle:
        block(five, 2, 1)
    before = everything(five)
    assert merge(five) == refused("archived")
    assert everything(five) == before


def test_merge_is_protected(five):
    do(five, "add_user", user="gus")
    do(five, "set_role", user="gus", role="guest")
    do(five, "protect", on=True)
    assert merge(five, by="gus") == refused("not_allowed")
