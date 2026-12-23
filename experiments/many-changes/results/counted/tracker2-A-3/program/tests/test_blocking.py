import sys
from pathlib import Path

import pytest

from test_items import OK, entry, journal, refused, send  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from errors import Refused  # noqa: E402
from items import DOING, DONE, OPEN, Items  # noqa: E402


def create(send, count):
    for number in range(1, count + 1):
        send("create", title=f"Task {number}")


def blocked_by(send, number=1):
    return send("show", item=number)["blocked_by"]


def state(send, number=1):
    return send("show", item=number)["state"]


def test_block_and_unblock(send):
    create(send, 3)
    assert send("block", item=1, blocker=3) == OK
    assert send("block", item=1, blocker=2) == OK
    assert blocked_by(send) == [2, 3]
    assert send("list")["items"][0]["blocked_by"] == [2, 3]
    assert send("unblock", item=1, blocker=2) == OK
    assert blocked_by(send) == [3]
    assert blocked_by(send, 3) == []


def test_repeating_changes_nothing(send):
    create(send, 2)
    assert send("unblock", item=1, blocker=2) == OK
    send("block", item=1, blocker=2)
    assert send("block", item=1, blocker=2) == OK
    assert journal(send) == [entry("blocked_by", [], [2])]


def test_done_item_gets_no_new_blocker(send):
    create(send, 3)
    send("block", item=1, blocker=2)
    send("close", item=2)
    send("close", item=1)
    assert send("block", item=1, blocker=3) == refused("wrong_state")
    assert send("block", item=1, blocker=1) == refused("wrong_state")
    assert send("block", item=1, blocker=2) == OK
    assert blocked_by(send) == [2]
    assert send("unblock", item=1, blocker=2) == OK


def test_waiting_item_is_not_done_until_all_blockers_are_done(send):
    create(send, 3)
    send("block", item=1, blocker=2)
    send("block", item=1, blocker=3)
    send("close", item=2)
    assert send("close", item=1) == refused("blocked")
    assert state(send) == "open"
    send("close", item=3)
    assert send("close", item=1) == OK


def test_waiting_item_can_be_started_but_not_closed(send):
    create(send, 2)
    send("block", item=1, blocker=2)
    assert send("start", item=1) == OK
    assert state(send) == "doing"
    assert blocked_by(send) == [2]
    assert send("close", item=1) == refused("blocked")
    assert state(send) == "doing"


def test_unblocking_frees_the_item(send):
    create(send, 2)
    send("block", item=1, blocker=2)
    send("unblock", item=1, blocker=2)
    assert send("close", item=1) == OK


def test_started_item_can_be_blocked_but_not_closed(send):
    create(send, 2)
    send("start", item=1)
    assert send("block", item=1, blocker=2) == OK
    assert send("close", item=1) == refused("blocked")
    assert state(send) == "doing"


def test_reopened_blocker_blocks_again(send):
    create(send, 2)
    send("block", item=1, blocker=2)
    send("close", item=2)
    send("close", item=1)
    send("reopen", item=2)
    assert state(send) == "done"
    assert send("reopen", item=1) == OK
    assert send("start", item=1) == OK
    assert send("close", item=1) == refused("blocked")


def test_wrong_state_comes_before_blocked(send):
    create(send, 2)
    send("start", item=1)
    send("block", item=1, blocker=2)
    assert send("start", item=1) == refused("wrong_state")


@pytest.mark.parametrize("item, blocker", [(1, 1), (2, 1), (3, 1)])
def test_no_item_waits_for_itself(send, item, blocker):
    create(send, 3)
    send("block", item=1, blocker=2)
    send("block", item=2, blocker=3)
    before = send("list")
    assert send("block", item=item, blocker=blocker) == refused("cycle")
    assert send("list") == before


def test_cycle_over_done_items(send):
    create(send, 2)
    send("block", item=1, blocker=2)
    send("close", item=2)
    send("close", item=1)
    send("reopen", item=2)
    assert send("block", item=2, blocker=1) == refused("cycle")


def test_two_ways_to_one_item_are_no_cycle(send):
    create(send, 4)
    for item, blocker in [(1, 2), (1, 3), (2, 4), (3, 4)]:
        assert send("block", item=item, blocker=blocker) == OK


@pytest.mark.parametrize("do", ["block", "unblock"])
@pytest.mark.parametrize("item, blocker", [(1, 9), (9, 1), (9, 9)])
def test_unknown_items(send, do, item, blocker):
    create(send, 1)
    assert send(do, item=item, blocker=blocker) == refused("unknown_item")


def test_no_way_of_changing_the_state_gets_around_blocking():
    items = Items()
    item, blocker = items.add("Door"), items.add("Roof")
    item.add_blocker(blocker)
    with pytest.raises(Refused, match="blocked"):
        item.replace("state", DONE)
    with pytest.raises(Refused, match="blocked"):
        item.state = DONE
    assert item.state == OPEN
    item.state = DOING
    assert item.state == DOING
