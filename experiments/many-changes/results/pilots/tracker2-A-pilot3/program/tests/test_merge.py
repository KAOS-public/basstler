import pytest
from test_items import entry, refused

from tracker import Tracker


def give(tracker, do, **fields):
    return tracker.answer({"do": do, **fields})


def merge(tracker, item=1, into=2):
    return give(tracker, "merge", item=item, into=into)


def show(tracker, number):
    return give(tracker, "show", item=number)


def journal(tracker, number):
    return give(tracker, "journal", item=number)["entries"]


def everything(tracker):
    """All that can be seen of the items, to tell that nothing changed."""
    return [(show(tracker, number), journal(tracker, number))
            for number in range(1, 6)]


@pytest.fixture
def tracker():
    """Five open items without any connection."""
    tracker = Tracker()
    for title in "ABCDE":
        assert give(tracker, "create", title=title)["ok"]
    return tracker


def test_labels_are_added(tracker):
    for number, label in [(1, "z"), (1, "both"), (2, "both"), (2, "m")]:
        give(tracker, "add_label", item=number, label=label)
    assert merge(tracker) == {"ok": True}
    assert show(tracker, 2)["labels"] == ["both", "m", "z"]
    assert show(tracker, 1)["labels"] == ["both", "z"]


@pytest.mark.parametrize("state", ["open", "doing"])
def test_item_becomes_done(tracker, state):
    if state == "doing":
        give(tracker, "start", item=1)
    assert merge(tracker) == {"ok": True}
    assert show(tracker, 1)["state"] == "done"
    assert show(tracker, 2)["state"] == "open"
    assert journal(tracker, 1)[0] == entry("state", state, "done")


def test_parts_move(tracker):
    give(tracker, "set_parent", item=3, parent=1)
    give(tracker, "set_parent", item=4, parent=1)
    give(tracker, "close", item=4)
    assert merge(tracker) == {"ok": True}
    assert [show(tracker, number)["parent"] for number in (3, 4)] == [2, 2]
    assert journal(tracker, 3)[0] == entry("parent", 1, 2)


def test_waiting_items_wait_for_the_other(tracker):
    for number, blocker in [(3, 1), (4, 1), (4, 2), (4, 5)]:
        give(tracker, "block", item=number, blocker=blocker)
    assert merge(tracker) == {"ok": True}
    assert show(tracker, 3)["blocked_by"] == [2]
    assert show(tracker, 4)["blocked_by"] == [2, 5]
    assert journal(tracker, 3)[0] == entry("blocked_by", [1], [2])


def test_done_waiting_item_is_moved_too(tracker):
    give(tracker, "block", item=3, blocker=1)
    give(tracker, "close", item=1)
    give(tracker, "close", item=3)
    give(tracker, "reopen", item=1)
    assert merge(tracker) == {"ok": True}
    assert show(tracker, 3)["blocked_by"] == [2]
    assert show(tracker, 3)["state"] == "done"


@pytest.mark.parametrize("blocker", [2, 3])
def test_merged_item_waits_for_nothing(tracker, blocker):
    give(tracker, "block", item=1, blocker=blocker)
    assert merge(tracker) == {"ok": True}
    assert show(tracker, 1)["blocked_by"] == []
    assert show(tracker, 1)["state"] == "done"


def test_part_may_be_merged_into_its_whole(tracker):
    give(tracker, "set_parent", item=1, parent=2)
    give(tracker, "set_parent", item=3, parent=1)
    assert merge(tracker) == {"ok": True}
    assert show(tracker, 3)["parent"] == 2
    assert show(tracker, 1)["parent"] == 2


@pytest.mark.parametrize("do, links", [
    ("block", [(2, 1)]),
    ("block", [(2, 3), (3, 1)]),
    ("set_parent", [(2, 1)]),
    ("set_parent", [(3, 1), (2, 3)]),
])
def test_cycle_is_refused_and_changes_nothing(tracker, do, links):
    key = {"block": "blocker", "set_parent": "parent"}[do]
    for number, other in links:
        assert give(tracker, do, item=number, **{key: other})["ok"]
    give(tracker, "add_label", item=1, label="x")
    before = everything(tracker)
    assert merge(tracker) == refused("cycle")
    assert everything(tracker) == before


@pytest.mark.parametrize("done", [1, 2])
def test_done_item_is_wrong_state(tracker, done):
    give(tracker, "block", item=2, blocker=1)
    give(tracker, "close", item=1)
    if done == 2:
        give(tracker, "close", item=2)
        give(tracker, "reopen", item=1)
    assert merge(tracker) == refused("wrong_state")


@pytest.mark.parametrize("item, into, code", [
    (1, 1, "bad_value"), (9, 9, "bad_value"),
    (9, 1, "unknown_item"), (1, 9, "unknown_item")])
def test_refusals(tracker, item, into, code):
    assert merge(tracker, item, into) == refused(code)


@pytest.mark.parametrize("command", [
    {"do": "block", "item": 3, "blocker": 1},
    {"do": "set_parent", "item": 3, "parent": 1},
])
def test_archived_item_is_not_changed(tracker, command):
    assert tracker.answer(command)["ok"]
    give(tracker, "close", item=1)
    give(tracker, "close", item=3)
    give(tracker, "archive", item=3)
    give(tracker, "reopen", item=1)
    before = everything(tracker)
    assert merge(tracker) == refused("archived")
    assert everything(tracker) == before
