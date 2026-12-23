import sys
from pathlib import Path

import pytest

from test_items import OK, entry, journal, refused, send  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from errors import Refused  # noqa: E402
from items import DONE, OPEN, Items  # noqa: E402


def show(send, number):
    return send("show", item=number)


def states(send):
    items = sorted(send("list")["items"], key=lambda item: item["item"])
    return [item["state"] for item in items]


def chain(send, length):
    """Creates items 1 to `length`, each a part of the one before."""
    send("create", title="Task 1")
    for number in range(2, length + 1):
        send("create", title=f"Task {number}", parent=number - 1)


def close_all(send, *numbers):
    for number in numbers:
        assert send("close", item=number) == OK


def test_set_parent_answers_with_the_value_before(send):
    chain(send, 1)
    send("create", title="Task 2")
    assert show(send, 2)["parent"] is None
    assert send("set_parent", item=2, parent=1) == {**OK, "before": None}
    assert show(send, 2)["parent"] == 1
    assert send("set_parent", item=2, parent=None) == {**OK, "before": 1}
    assert show(send, 2)["parent"] is None
    assert journal(send, 2) == [
        entry("parent", 1, None), entry("parent", None, 1)]


def test_create_with_parent(send):
    chain(send, 2)
    assert show(send, 2)["parent"] == 1
    assert send("create", title="Loose", parent=None) == {**OK, "item": 3}
    assert show(send, 3)["parent"] is None


@pytest.mark.parametrize("title, code", [
    ("Door", "unknown_item"), (" ", "bad_value")])
def test_refused_create_uses_no_number(send, title, code):
    assert send("create", title=title, parent=1) == refused(code)
    assert send("create", title="Next") == {**OK, "item": 1}


@pytest.mark.parametrize("item, parent", [(1, 9), (9, 1), (9, None)])
def test_unknown_items(send, item, parent):
    chain(send, 1)
    assert send("set_parent", item=item, parent=parent) == refused(
        "unknown_item")


@pytest.mark.parametrize("item, parent", [(1, 1), (1, 2), (1, 3)])
def test_no_item_is_a_part_of_itself(send, item, parent):
    chain(send, 3)
    before = send("list")
    assert send("set_parent", item=item, parent=parent) == refused("cycle")
    assert send("list") == before


def test_item_with_open_parts_cannot_be_closed(send):
    chain(send, 2)
    assert send("close", item=1) == refused("open_parts")
    send("start", item=2)
    assert send("close", item=1) == refused("open_parts")
    close_all(send, 2, 1)


def test_item_with_open_parts_can_be_started(send):
    chain(send, 2)
    assert send("start", item=1) == OK


def test_blocked_comes_before_open_parts(send):
    chain(send, 2)
    send("create", title="Blocker")
    send("block", item=1, blocker=3)
    assert send("close", item=1) == refused("blocked")


def test_reopening_a_part_reopens_all_the_way_up(send):
    chain(send, 3)
    close_all(send, 3, 2, 1)
    assert send("reopen", item=3) == OK
    assert states(send) == ["open", "open", "open"]
    assert journal(send, 1)[0] == entry("state", "done", "open")


@pytest.mark.parametrize("do, fields", [
    ("create", {"title": "New", "parent": 2}),
    ("set_parent", {"item": 3, "parent": 2}),
])
def test_adding_an_open_part_reopens_all_the_way_up(send, do, fields):
    chain(send, 2)
    send("create", title="Loose")
    close_all(send, 2, 1)
    assert send(do, **fields)["ok"]
    assert states(send)[:2] == ["open", "open"]


def test_started_items_further_up_become_open(send):
    chain(send, 2)
    send("create", title="Loose")
    send("start", item=1)
    close_all(send, 2)
    send("set_parent", item=3, parent=2)
    assert states(send) == ["open", "open", "open"]


def test_adding_a_done_part_changes_no_state(send):
    chain(send, 1)
    send("create", title="Task 2")
    close_all(send, 1, 2)
    send("set_parent", item=2, parent=1)
    assert states(send) == ["done", "done"]


def test_no_way_of_closing_gets_around_open_parts():
    items = Items()
    whole, part = items.add("House"), items.add("Roof")
    part.move_under(whole)
    with pytest.raises(Refused, match="open_parts"):
        whole.state = DONE
    assert whole.state == OPEN


def test_any_change_that_leaves_a_part_open_is_repaired():
    items = Items()
    whole, part = items.add("House"), items.add("Roof")
    whole.state = DONE
    part.parent = whole.item
    items.reopen_unfinished()
    assert whole.state == OPEN
