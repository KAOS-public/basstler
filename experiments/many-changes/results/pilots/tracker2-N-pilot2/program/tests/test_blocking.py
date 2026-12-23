import pytest

from helpers import refused, run


@pytest.fixture
def three(tracker):
    """A tracker that holds the open items 1, 2 and 3."""
    for title in ["Two", "Three"]:
        tracker.handle({"do": "create", "title": title})
    return tracker


def block(tracker, item, by):
    return run(tracker, "block", item, blocker=by)


def unblock(tracker, item, by):
    return run(tracker, "unblock", item, blocker=by)


def blocked_by(tracker, item=1):
    return run(tracker, "show", item)["blocked_by"]


def journal(tracker, item=1):
    return run(tracker, "journal", item)["entries"]


def test_blockers_are_listed_smallest_first_and_journalled(three):
    assert block(three, 1, 3) == {"ok": True}
    assert block(three, 1, 2) == {"ok": True}
    assert blocked_by(three) == [2, 3]
    assert unblock(three, 1, 3) == {"ok": True}
    assert blocked_by(three) == [2]
    assert journal(three) == [
        {"field": "blocked_by", "from": [2, 3], "to": [2], "by": None},
        {"field": "blocked_by", "from": [3], "to": [2, 3], "by": None},
        {"field": "blocked_by", "from": [], "to": [3], "by": None},
    ]
    assert journal(three, 2) == []


def test_numbers_are_stored_as_integers(three):
    block(three, 1, 2.0)
    assert isinstance(blocked_by(three)[0], int)


def test_blocking_twice_and_unblocking_nothing_change_nothing(three):
    block(three, 1, 2)
    assert block(three, 1, 2) == {"ok": True}
    assert unblock(three, 1, 3) == {"ok": True}
    assert blocked_by(three) == [2]
    assert len(journal(three)) == 1


def test_done_item_gets_no_new_blocker(three):
    block(three, 1, 2)
    run(three, "close", 2)
    run(three, "close", 1)
    assert block(three, 1, 3) == refused("wrong_state")
    assert block(three, 1, 2) == {"ok": True}
    assert blocked_by(three) == [2]
    assert unblock(three, 1, 2) == {"ok": True}


@pytest.mark.parametrize("do", ["block", "unblock"])
@pytest.mark.parametrize("item, by", [(9, 1), (1, 9), (9, 9)])
def test_unknown_item(three, do, item, by):
    assert run(three, do, item, blocker=by) == refused("unknown_item")


@pytest.mark.parametrize("item, by", [(1, 1), (2, 1), (3, 1)])
def test_cycle_is_refused(three, item, by):
    block(three, 1, 2)
    block(three, 2, 3)
    before = blocked_by(three, item)
    assert block(three, item, by) == refused("cycle")
    assert blocked_by(three, item) == before


def test_wrong_state_comes_before_cycle(three):
    run(three, "close", 1)
    assert block(three, 1, 1) == refused("wrong_state")


@pytest.mark.parametrize("item_state", [[], ["start"]])
@pytest.mark.parametrize("blocker_state", [[], ["start"]])
def test_waiting_item_is_not_closed(three, item_state, blocker_state):
    for command in item_state:
        run(three, command, 1)
    for command in blocker_state:
        run(three, command, 2)
    block(three, 1, 2)
    before = run(three, "show"), journal(three)
    assert run(three, "close") == refused("blocked")
    assert (run(three, "show"), journal(three)) == before


@pytest.mark.parametrize("blocker_state", [[], ["start"]])
def test_waiting_item_can_be_started(three, blocker_state):
    for command in blocker_state:
        run(three, command, 2)
    block(three, 1, 2)
    assert run(three, "start") == {"ok": True}
    assert run(three, "show")["state"] == "doing"


def test_waiting_items_can_be_started_in_bulk_but_not_closed(three):
    block(three, 1, 2)
    command = {"do": "bulk", "items": [3, 1]}
    assert three.handle({**command, "change": {"do": "start"}}) == {"ok": True}
    answer = three.handle({**command, "change": {"do": "close"}})
    assert answer == {**refused("blocked"), "item": 1}
    assert run(three, "show", 3)["state"] == "doing"


@pytest.mark.parametrize("release", [
    lambda tracker: run(tracker, "close", 2),
    lambda tracker: unblock(tracker, 1, 2),
])
def test_released_item_can_be_closed(three, release):
    block(three, 1, 2)
    release(three)
    assert run(three, "close") == {"ok": True}


def test_every_blocker_must_be_done(three):
    block(three, 1, 2)
    block(three, 1, 3)
    run(three, "close", 2)
    assert run(three, "close") == refused("blocked")


def test_reopened_blocker_blocks_again_but_item_may_be_reopened(three):
    block(three, 1, 2)
    run(three, "close", 2)
    run(three, "start")
    run(three, "reopen", 2)
    assert run(three, "close") == refused("blocked")
    run(three, "close", 2)
    run(three, "close")
    run(three, "reopen", 2)
    assert run(three, "reopen") == {"ok": True}


def test_wrong_state_comes_before_blocked(three):
    run(three, "start")
    block(three, 1, 2)
    assert run(three, "start") == refused("wrong_state")
