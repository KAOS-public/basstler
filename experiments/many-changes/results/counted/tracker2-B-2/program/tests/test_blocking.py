"""Items that wait for other items."""

import pytest

from test_items import entry, journal, refused, send  # noqa: F401

OK = {"ok": True}


@pytest.fixture
def three(send):
    """A program with the items 1, 2 and 3."""
    for title in "abc":
        send("create", title=title)
    return send


def blockers(send, item=1, **fields):
    return send("show", item=item, **fields)["blocked_by"]


def test_block_and_unblock_keep_the_numbers_sorted(three):
    assert blockers(three) == []
    assert three("block", item=1, blocker=3) == OK
    assert three("block", item=1, blocker=2) == OK
    assert blockers(three) == [2, 3]
    assert three("unblock", item=1, blocker=2) == OK
    assert blockers(three) == [3]


def test_repeating_changes_nothing_and_writes_nothing(three):
    three("block", item=1, blocker=2)
    assert three("block", item=1, blocker=2) == OK
    assert three("unblock", item=1, blocker=3) == OK
    three("unblock", item=1, blocker=2)
    assert three("unblock", item=1, blocker=2) == OK
    assert three("journal", item=1) == journal(
        entry("blocked_by", [2], []), entry("blocked_by", [], [2]))
    assert three("journal", item=2) == journal()


@pytest.mark.parametrize("do", ["block", "unblock"])
@pytest.mark.parametrize("item, by", [(9, 1), (1, 9), (9, 9)])
def test_unknown_item(three, do, item, by):
    assert three(do, item=item, blocker=by) == refused("unknown_item")


def test_done_item_gets_no_new_blocker(three):
    three("block", item=1, blocker=2)
    three("close", item=2)
    three("close", item=1)
    assert three("block", item=1, blocker=3) == refused("wrong_state")
    assert three("block", item=1, blocker=1) == refused("wrong_state")
    assert three("block", item=1, blocker=2) == OK
    assert three("unblock", item=1, blocker=2) == OK
    assert blockers(three) == []


@pytest.mark.parametrize("item, by", [(1, 1), (3, 1), (2, 1)])
def test_cycle(three, item, by):
    three("block", item=1, blocker=2)
    three("block", item=2, blocker=3)
    before = blockers(three, item)
    assert three("block", item=item, blocker=by) == refused("cycle")
    assert blockers(three, item) == before


def test_cycle_counts_done_items(three):
    three("close", item=2)
    three("block", item=1, blocker=2)
    three("reopen", item=2)
    three("close", item=2)
    three("reopen", item=2)
    assert three("block", item=2, blocker=1) == refused("cycle")


def test_waiting_item_cannot_be_closed_until_the_blocker_is_done(three):
    three("block", item=1, blocker=2)
    assert three("close", item=1) == refused("blocked")
    assert three("show", item=1)["state"] == "open"
    three("close", item=2)
    assert three("close", item=1) == OK


def test_waiting_item_can_be_started_but_not_closed(three):
    three("block", item=1, blocker=2)
    assert three("start", item=1) == OK
    assert three("show", item=1)["state"] == "doing"
    assert three("close", item=1) == refused("blocked")


def test_bulk_starts_waiting_items_but_does_not_close_them(three):
    three("block", item=1, blocker=3)
    assert three("bulk", items=[1, 2], change={"do": "start"}) == OK
    assert three("bulk", items=[2, 1], change={"do": "close"}) == {
        **refused("blocked"), "item": 1}


def test_only_direct_blockers_count(three):
    three("block", item=2, blocker=3)
    three("close", item=3)
    three("close", item=2)
    three("reopen", item=3)
    three("block", item=1, blocker=2)
    assert three("close", item=1) == OK


def test_doing_item_keeps_its_state_but_cannot_be_closed(three):
    three("start", item=1)
    assert three("block", item=1, blocker=2) == OK
    assert three("show", item=1)["state"] == "doing"
    assert three("close", item=1) == refused("blocked")
    assert three("start", item=1) == refused("wrong_state")


def test_reopening_a_blocker_leaves_a_done_item_alone(three):
    three("block", item=1, blocker=2)
    three("close", item=2)
    three("close", item=1)
    three("reopen", item=2)
    assert three("show", item=1)["state"] == "done"
    assert three("close", item=1) == refused("wrong_state")
    assert three("reopen", item=1) == OK


def test_first_shortens_blocked_by_and_labels_only_in_show(three):
    for label in "yx":
        three("add_label", item=1, label=label)
    three("block", item=1, blocker=3)
    three("block", item=1, blocker=2)
    shown = three("show", item=1, first=1)
    assert (shown["labels"], shown["blocked_by"]) == (["x"], [2])
    assert three("journal", item=1, first=1) == journal(
        entry("blocked_by", [3], [2, 3]))
