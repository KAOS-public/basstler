"""Requirement 8: parts."""
import pytest

import commands


@pytest.fixture
def chain(run):
    """Item 3 is a part of item 2, which is a part of item 1."""
    run("create", title="a")
    run("create", title="b", parent=1)
    run("create", title="c", parent=2)
    return run


def refused(code):
    return {"ok": False, "error": code}


def states(run):
    return [run("show", item=number)["state"] for number in (1, 2, 3)]


def close_all(run):
    for number in (3, 2, 1):
        assert run("close", item=number) == {"ok": True}


def test_set_parent_answers_with_before(run):
    run("create", title="a")
    run("create", title="b")
    assert run("set_parent", item=2, parent=1.0) == {
        "ok": True, "before": None}
    assert run("show", item=2)["parent"] == 1
    assert run("set_parent", item=2, parent=None) == {
        "ok": True, "before": 1}
    assert run("show", item=2)["parent"] is None
    assert run("journal", item=2)["entries"] == [
        {"field": "parent", "from": 1, "to": None, "by": None},
        {"field": "parent", "from": None, "to": 1, "by": None}]


@pytest.mark.parametrize("item, parent", [(9, 1), (1, 9), (9, None)])
def test_set_parent_unknown_item(chain, item, parent):
    assert chain("set_parent", item=item, parent=parent) == refused(
        "unknown_item")


@pytest.mark.parametrize("item, parent", [(1, 1), (1, 2), (1, 3)])
def test_cycle(chain, item, parent):
    assert chain("set_parent", item=item, parent=parent) == refused("cycle")
    assert chain("show", item=item)["parent"] is None


@pytest.mark.parametrize("title, parent, code", [
    (" ", 9, "bad_value"), ("a", 9, "unknown_item"),
    ("a", 1, "unknown_item")])
def test_refused_create_adds_nothing(run, title, parent, code):
    assert run("create", title=title, parent=parent) == refused(code)
    assert run("list")["items"] == []


@pytest.mark.parametrize("part_state", ["open", "doing"])
def test_item_with_open_part_cannot_be_closed(chain, part_state):
    if part_state == "doing":
        chain("start", item=2)
    assert chain("close", item=1) == refused("open_parts")
    assert states(chain) == ["open", part_state, "open"]
    assert chain("start", item=1) == {"ok": True}


def test_blocked_comes_before_open_parts(chain):
    chain("create", title="d")
    chain("block", item=1, blocker=4)
    assert chain("close", item=1) == refused("blocked")


@pytest.mark.parametrize("do, fields", [
    ("reopen", {"item": 3}),
    ("create", {"title": "d", "parent": 3})])
def test_open_part_reopens_all_the_way_up(chain, do, fields):
    close_all(chain)
    assert chain(do, **fields)["ok"]
    assert states(chain) == ["open", "open", "open"]
    assert chain("journal", item=1)["entries"][0] == {
        "field": "state", "from": "done", "to": "open", "by": None}


def test_moving_an_open_part_under_a_done_item(chain):
    close_all(chain)
    chain("create", title="d")
    assert chain("set_parent", item=4, parent=2) == {
        "ok": True, "before": None}
    assert states(chain) == ["open", "open", "done"]


def test_done_part_reopens_nothing(chain):
    close_all(chain)
    chain("create", title="d")
    chain("close", item=4)
    chain("set_parent", item=4, parent=3)
    assert states(chain) == ["done", "done", "done"]


def test_reopening_keeps_a_doing_item_above(chain):
    chain("close", item=3)
    chain("close", item=2)
    chain("start", item=1)
    chain("reopen", item=3)
    assert states(chain) == ["doing", "open", "open"]


def test_item_cannot_move_on_when_its_blocker_reopens(chain, monkeypatch):
    def reopen_part_and_finish(items, command):
        items.get(3).state = "open"
        items.get(4).state = "done"
        return {}

    monkeypatch.setitem(commands.HANDLERS, "later", reopen_part_and_finish)
    close_all(chain)
    chain("create", title="d")
    chain("block", item=4, blocker=1)
    assert chain("later") == refused("blocked")
    assert states(chain) == ["done", "done", "done"]


@pytest.mark.parametrize("numbers, answer, after", [
    ((1, 2, 3), {"ok": True}, "done"),
    ((1, 2), refused("open_parts"), "open")])
def test_later_commands_that_close(chain, monkeypatch, numbers, answer, after):
    def close_some(items, command):
        for number in numbers:
            items.get(number).state = "done"
        return {}

    monkeypatch.setitem(commands.HANDLERS, "close_some", close_some)
    assert chain("close_some") == answer
    assert states(chain) == [after] * 3
