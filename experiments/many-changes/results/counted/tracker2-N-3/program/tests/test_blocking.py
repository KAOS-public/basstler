"""Requirement 7: blocking."""
import pytest

import commands
from commands import execute
from items import Items


@pytest.fixture
def run():
    """Items 1 to 3, all open."""
    items = Items()
    run = lambda do, **fields: execute(items, {"do": do, **fields})
    for title in "abc":
        run("create", title=title)
    return run


def refused(code):
    return {"ok": False, "error": code}


def shown(run, number, name):
    return run("show", item=number)[name]


def test_block_and_unblock_keep_the_numbers_in_order(run):
    assert run("block", item=1, blocker=3) == {"ok": True}
    assert run("block", item=1, blocker=2.0) == {"ok": True}
    assert shown(run, 1, "blocked_by") == [2, 3]
    assert run("show", item=1, first=1)["blocked_by"] == [2]
    assert run("unblock", item=1, blocker=2) == {"ok": True}
    assert shown(run, 1, "blocked_by") == [3]


@pytest.mark.parametrize("do, blocker", [("block", 2), ("unblock", 3)])
def test_commands_that_change_nothing(run, do, blocker):
    run("block", item=1, blocker=2)
    before = run("journal", item=1)
    assert run(do, item=1, blocker=blocker) == {"ok": True}
    assert shown(run, 1, "blocked_by") == [2]
    assert run("journal", item=1) == before


@pytest.mark.parametrize("do", ["block", "unblock"])
@pytest.mark.parametrize("item, blocker", [(9, 1), (1, 9), (9, 9)])
def test_unknown_item(run, do, item, blocker):
    assert run(do, item=item, blocker=blocker) == refused("unknown_item")


def test_done_item_gets_no_new_blocker(run):
    run("close", item=1)
    assert run("block", item=1, blocker=2) == refused("wrong_state")
    assert run("block", item=1, blocker=1) == refused("wrong_state")
    assert shown(run, 1, "blocked_by") == []


def test_done_item_keeps_and_loses_its_blockers(run):
    run("block", item=1, blocker=2)
    run("close", item=2)
    run("close", item=1)
    assert run("block", item=1, blocker=2) == {"ok": True}
    assert run("unblock", item=1, blocker=2) == {"ok": True}
    assert shown(run, 1, "blocked_by") == []


@pytest.mark.parametrize("item, blocker", [(1, 1), (2, 1), (3, 1)])
def test_cycle(run, item, blocker):
    run("block", item=1, blocker=2)
    run("block", item=2, blocker=3)
    before = shown(run, item, "blocked_by")
    assert run("block", item=item, blocker=blocker) == refused("cycle")
    assert shown(run, item, "blocked_by") == before


def test_cycle_over_done_items(run):
    run("block", item=1, blocker=2)
    run("close", item=2)
    run("close", item=1)
    run("reopen", item=2)
    assert run("block", item=2, blocker=1) == refused("cycle")


def test_waiting_item_can_be_started(run):
    run("block", item=1, blocker=2)
    assert run("start", item=1) == {"ok": True}
    assert shown(run, 1, "state") == "doing"


@pytest.mark.parametrize("before", [[], ["start"]])
def test_waiting_item_cannot_be_closed(run, before):
    run("block", item=1, blocker=2)
    for do in before:
        run(do, item=1)
    state = shown(run, 1, "state")
    journal = run("journal", item=1)
    assert run("close", item=1) == refused("blocked")
    assert shown(run, 1, "state") == state
    assert run("journal", item=1) == journal
    run("close", item=2)
    assert run("close", item=1) == {"ok": True}


def test_reopened_blocker_stops_a_doing_item(run):
    run("block", item=1, blocker=2)
    run("close", item=2)
    run("start", item=1)
    run("reopen", item=2)
    assert run("close", item=1) == refused("blocked")
    assert shown(run, 1, "state") == "doing"


def test_wrong_state_comes_before_blocked(run):
    run("block", item=1, blocker=2)
    run("close", item=2)
    run("close", item=1)
    run("reopen", item=2)
    assert run("close", item=1) == refused("wrong_state")


def test_waiting_item_can_be_reopened(run):
    run("block", item=1, blocker=2)
    run("close", item=2)
    run("close", item=1)
    run("reopen", item=2)
    assert run("reopen", item=1) == {"ok": True}


def test_later_commands_are_held_back_as_a_whole(run, monkeypatch):
    def finish_all(items, command):
        items.add_user("ann")
        items.add("new")
        for item in items.all():
            item.title = "z"
        items.get(2).state = "done"
        return {}

    monkeypatch.setitem(commands.HANDLERS, "finish_all", finish_all)
    run("block", item=2, blocker=3)
    before = [run("show", item=number) for number in (1, 2, 3)]
    journal = run("journal", item=1)
    assert run("finish_all") == refused("blocked")
    assert [run("show", item=number) for number in (1, 2, 3)] == before
    assert run("journal", item=1) == journal
    assert run("show", item=4) == refused("unknown_item")
    assert run("add_user", user="ann") == {"ok": True}


def test_blockers_are_journalled(run):
    run("block", item=1, blocker=2)
    run("unblock", item=1, blocker=2)
    assert run("journal", item=1)["entries"] == [
        {"field": "blocked_by", "from": [2], "to": [], "by": None},
        {"field": "blocked_by", "from": [], "to": [2], "by": None}]
