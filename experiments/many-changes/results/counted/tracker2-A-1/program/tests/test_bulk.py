import pytest

from test_items import change, refused
from tracker import Tracker

OK = {"ok": True}
URGENT = {"do": "set_priority", "priority": 5}


@pytest.fixture
def items(send):
    """A program with three open items."""
    for title in "ABC":
        send("create", title=title)
    return send


def bulk(send, numbers, do, by=None, **fields):
    giver = {} if by is None else {"by": by}
    return send("bulk", items=numbers, change={"do": do, **fields}, **giver)


def everything(send):
    return [(send("show", item=n), send("journal", item=n)) for n in (1, 2, 3)]


def test_the_command_is_given_for_each_of_the_items(items):
    assert items("bulk", items=[3, 1], change=URGENT) == OK
    priorities = [items("show", item=n)["priority"] for n in (1, 2, 3)]
    assert priorities == [5, 3, 5]


def test_the_items_are_taken_in_their_order(items):
    items("block", item=1, blocker=2)
    assert bulk(items, [1, 2], "close") == {**refused("blocked"), "item": 1}
    assert bulk(items, [2, 1], "close") == OK


def test_an_item_named_twice_gets_the_command_twice(items):
    assert bulk(items, [1, 1], "start") == {**refused("wrong_state"), "item": 1}


def test_no_items_change_nothing(items):
    before = everything(items)
    assert bulk(items, [], "start") == OK
    assert everything(items) == before


@pytest.mark.parametrize(
    "numbers, do, fields, error, number",
    [
        ([1, 9], "start", {}, "unknown_item", 9),
        ([2, 1], "set_priority", {"priority": 9}, "bad_value", 2),
        ([1, 2], "assign", {"user": "eve"}, "unknown_user", 1),
        ([1, 2, 3], "set_parent", {"parent": 3}, "cycle", 3),
        ([1, 2], "archive", {}, "wrong_state", 1),
    ],
)
def test_a_refusal_for_one_item_changes_nothing(
    items, numbers, do, fields, error, number
):
    before = everything(items)
    assert bulk(items, numbers, do, **fields) == {**refused(error), "item": number}
    assert everything(items) == before


def test_what_is_refused_after_the_handler_is_taken_back_too(items):
    items("add_user", user="ann")
    items("set_limit", user="ann", limit=1)
    bulk(items, [1, 2], "assign", user="ann")
    before = everything(items)
    answer = bulk(items, [1, 2], "start")
    assert answer == {**refused("too_much_work"), "item": 2}
    assert everything(items) == before


def test_an_archived_item_refuses_all_but_unarchive(items):
    bulk(items, [1, 2], "close")
    bulk(items, [2], "archive")
    answer = bulk(items, [1, 2], "reopen")
    assert answer == {**refused("archived"), "item": 2}
    assert items("show", item=1)["state"] == "done"
    assert bulk(items, [2], "unarchive") == OK


def test_the_journal_has_each_change_with_the_giver_of_the_bulk(items):
    items("set_parent", item=2, parent=1)
    items("close", item=2)
    items("close", item=1)
    command = {"do": "reopen", "by": "eve", "item": 3}
    assert items("bulk", items=[2], change=command, by=" ann ") == OK
    for number in (1, 2):
        latest = items("journal", item=number)["entries"][0]
        assert latest == change("state", "done", "open", "ann")
    assert items("show", item=3)["state"] == "open"


@pytest.mark.parametrize(
    "do",
    [
        "create", "add_user", "set_role", "protect", "set_limit", "bulk",
        "add_sprint", "sprint",
        "show", "list", "search", "journal", "load", "dance", None, 7, [],
    ],
)
def test_only_commands_that_change_an_item_can_be_given(items, do):
    assert bulk(items, [1], do) == refused("bad_value")
    assert bulk(items, [], do) == refused("bad_value")


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"items": [1]},
        {"change": URGENT},
        {"items": 1, "change": URGENT},
        {"items": [1, "2"], "change": URGENT},
        {"items": [True], "change": URGENT},
        {"items": [[1]], "change": URGENT},
        {"items": [1], "change": "start"},
        {"items": [1], "change": {}},
    ],
)
def test_bulk_refuses_values_of_the_wrong_kind(items, fields):
    before = everything(items)
    assert items("bulk", **fields) == refused("bad_value")
    assert everything(items) == before


def test_under_protection_the_by_of_the_bulk_counts(items):
    items("add_user", user="ann")
    items("protect", on=True)
    command = {**URGENT, "by": "ann"}
    assert items("bulk", items=[1], change=command) == refused("not_allowed")
    assert items("bulk", items=[1, 2], change=URGENT, by="ann") == OK


def test_commands_added_later_can_be_given_and_are_taken_back_whole():
    tracker = Tracker()
    tracker._seen = []

    def later(command):
        if command["item"] == 2:  # Refused, as there is no such item.
            tracker._find(command)
        tracker._seen.append(command["item"])
        return {}

    tracker._commands["later"] = later
    bulk_later = {"do": "bulk", "change": {"do": "later"}}
    assert tracker.execute({**bulk_later, "items": [1]}) == OK
    answer = tracker.execute({**bulk_later, "items": [3, 2]})
    assert answer == {**refused("unknown_item"), "item": 2}
    assert tracker._seen == [1]
