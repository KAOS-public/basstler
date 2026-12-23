import pytest

from test_items import OK, entry, journal, refused, send  # noqa: F401
from tracker import READ_ONLY, WITH_ITEM, Tracker


@pytest.fixture
def three(send):
    for title in ("Door", "Roof", "Wall"):
        send("create", title=title)
    return send


def bulk(send, items, do, by=None, **fields):
    return send("bulk", items=items, change={"do": do, **fields}, by=by)


def refused_for(number, code):
    return {**refused(code), "item": number}


def everything(send):
    return [(send("show", item=number), journal(send, number))
            for number in (1, 2, 3)]


def test_changes_the_named_items_only(three):
    assert bulk(three, [3, 1], "set_priority", priority=1) == OK
    priorities = [three("show", item=n)["priority"] for n in (1, 2, 3)]
    assert priorities == [1, 3, 1]
    assert journal(three, 3) == [entry("priority", 3, 1)]


def test_items_follow_one_after_the_other(three):
    three("block", item=1, blocker=2)
    assert bulk(three, [1, 2], "close") == refused_for(1, "blocked")
    assert bulk(three, [2, 1], "close") == OK


def test_done_wholes_are_reopened_after_each_item(three):
    three("close", item=1)
    three("close", item=2)
    assert bulk(three, [2, 3], "set_parent", parent=1) == OK
    assert three("show", item=1)["state"] == "open"
    assert journal(three, 1)[0] == entry("state", "done", "open")


def test_refusal_changes_nothing(three):
    three("close", item=3)
    before = everything(three)
    assert bulk(three, [1, 2, 3], "start") == refused_for(3, "wrong_state")
    assert everything(three) == before


def test_commands_work_after_a_refusal(three):
    three("add_user", user="ann")
    three("set_limit", user="ann", limit=1)
    for number in (1, 2):
        three("assign", item=number, user="ann")
    assert bulk(three, [1, 2], "start") == refused_for(2, "too_much_work")
    assert three("start", item=2) == OK
    assert three("start", item=1) == refused("too_much_work")
    assert journal(three, 2)[0] == entry("state", "open", "doing")


@pytest.mark.parametrize("items, do, fields, number, code", [
    ([1, 9], "start", {}, 9, "unknown_item"),
    ([2, 1], "set_priority", {"priority": 9}, 2, "bad_value"),
    ([1], "assign", {"user": "eve"}, 1, "unknown_user"),
    ([1, 2], "merge", {"into": 2}, 2, "bad_value"),
])
def test_error_of_an_item(three, items, do, fields, number, code):
    before = everything(three)
    assert bulk(three, items, do, **fields) == refused_for(number, code)
    assert everything(three) == before


def test_item_of_the_change_is_replaced(three):
    assert bulk(three, [2], "start", item=1) == OK
    assert three("show", item=1)["state"] == "open"
    assert three("show", item=2)["state"] == "doing"


@pytest.mark.parametrize("change", [
    None, "start", [], {}, {"do": None}, {"do": ["start"]}, {"do": "dance"},
    {"do": "show"}, {"do": "journal"}, {"do": "list"}, {"do": "create"},
    {"do": "protect", "on": True}, {"do": "bulk", "items": []},
])
@pytest.mark.parametrize("items", [[], [1]])
def test_unfit_change(three, change, items):
    assert three("bulk", items=items, change=change) == refused("bad_value")


@pytest.mark.parametrize("items", [None, 1, "12", {"1": 1}])
def test_items_must_be_a_list(three, items):
    assert bulk(three, items, "start") == refused("bad_value")


def test_no_items(three):
    assert bulk(three, [], "start") == OK


def test_by_of_the_bulk_counts_for_all(three):
    three("add_user", user="ann")
    three("protect", on=True)
    change = {"do": "start", "by": "eve"}
    assert three("bulk", items=[1, 2], change=change, by="ann") == OK
    assert journal(three, 2) == [entry("state", "open", "doing", "ann")]
    assert three("bulk", items=[3], change={**change, "by": "ann"}) == (
        refused("not_allowed"))


def test_every_command_on_one_item_is_known():
    """Guards the list: all other commands are named here."""
    without_item = {"create", "list", "search", "load", "add_user",
                    "set_role", "set_limit", "protect", "bulk",
                    "add_sprint", "sprint", "close_sprint", "inbox",
                    "remove_user", "rename_label"}
    assert set(Tracker()._commands) == without_item | set(WITH_ITEM)
    assert set(READ_ONLY) - without_item == {"show", "journal"}
