import pytest
from test_items import entry, refused
from test_protection import give

from tracker import Tracker


def bulk(tracker, items, do, by=None, **fields):
    giver = {} if by is None else {"by": by}
    return give(tracker, "bulk", items=items, change={"do": do, **fields},
                **giver)


def refused_for(code, item):
    return {**refused(code), "item": item}


def show(tracker, number):
    return give(tracker, "show", item=number)


def everything(tracker):
    """All that can be seen of the items, to tell that nothing changed."""
    return [(show(tracker, number), give(tracker, "journal", item=number))
            for number in range(1, 4)]


@pytest.fixture
def tracker():
    """Member ann, guest gus and three open items."""
    tracker = Tracker()
    for command in [
            {"do": "add_user", "user": "ann"},
            {"do": "add_user", "user": "gus"},
            {"do": "set_role", "user": "gus", "role": "guest"},
            *({"do": "create", "title": title} for title in "ABC")]:
        assert tracker.answer(command)["ok"]
    return tracker


def test_changes_the_named_items(tracker):
    assert bulk(tracker, [3, 1], "set_priority", priority=1) == {"ok": True}
    assert [show(tracker, n)["priority"] for n in (1, 2, 3)] == [1, 3, 1]


def test_one_after_the_other_in_the_order_of_items(tracker):
    give(tracker, "block", item=1, blocker=2)
    before = everything(tracker)
    assert bulk(tracker, [1, 2], "close") == refused_for("blocked", 1)
    assert everything(tracker) == before
    assert bulk(tracker, [2, 1], "close") == {"ok": True}


@pytest.mark.parametrize("items, do, fields, code, item", [
    ([1, 9], "close", {}, "unknown_item", 9),
    ([1, 2, 1], "close", {}, "wrong_state", 1),
    ([2, 1], "set_priority", {"priority": 9}, "bad_value", 2),
    ([1, 2], "assign", {"user": "eve"}, "unknown_user", 1),
    ([1, 2], "merge", {"into": 2}, "bad_value", 2),
])
def test_refusal_for_one_item_changes_nothing(tracker, items, do, fields,
                                              code, item):
    before = everything(tracker)
    assert bulk(tracker, items, do, **fields) == refused_for(code, item)
    assert everything(tracker) == before


def test_too_much_work_takes_all_back(tracker):
    for number in (1, 2):
        give(tracker, "assign", item=number, user="ann")
    give(tracker, "set_limit", user="ann", limit=1)
    before = everything(tracker)
    assert bulk(tracker, [1, 2], "start") == refused_for("too_much_work", 2)
    assert everything(tracker) == before


def test_archived_item(tracker):
    give(tracker, "close", item=2)
    give(tracker, "archive", item=2)
    before = everything(tracker)
    assert bulk(tracker, [1, 2], "close") == refused_for("archived", 2)
    assert everything(tracker) == before


def test_by_of_the_bulk_counts_for_all(tracker):
    give(tracker, "protect", on=True, by="ann")
    assert bulk(tracker, [1, 2], "close", by="ann") == {"ok": True}
    for number in (1, 2):
        entries = give(tracker, "journal", item=number)["entries"]
        assert entries == [entry("state", "open", "done", by="ann")]


@pytest.mark.parametrize("by", [None, "ann"])
def test_by_in_the_change_does_not_count(tracker, by):
    assert give(tracker, "bulk", items=[1], change={"do": "close", "by": "gus"},
                **({"by": by} if by else {})) == {"ok": True}
    entries = give(tracker, "journal", item=1)["entries"]
    assert entries == [entry("state", "open", "done", by=by)]


@pytest.mark.parametrize("giver", [None, "gus"])
def test_protection(tracker, giver):
    give(tracker, "protect", on=True, by="ann")
    assert bulk(tracker, [1], "close", by=giver) == refused("not_allowed")
    change = {"do": "close", "by": "ann"}
    answer = give(tracker, "bulk", items=[1], change=change)
    assert answer == refused("not_allowed")


@pytest.mark.parametrize("change", [
    {"do": "show"}, {"do": "journal"}, {"do": "list"}, {"do": "search"},
    {"do": "load", "user": "ann"}, {"do": "create", "title": "D"},
    {"do": "add_user", "user": "bob"},
    {"do": "set_role", "user": "gus", "role": "member"},
    {"do": "protect", "on": True},
    {"do": "set_limit", "user": "ann", "limit": 1},
    {"do": "bulk", "items": [1], "change": {"do": "close"}},
    {"do": "nothing"}, {"do": []}, {}, "close", None])
@pytest.mark.parametrize("items", [[], [1]])
def test_change_that_cannot_be_given(tracker, change, items):
    answer = give(tracker, "bulk", items=items, change=change)
    assert answer == refused("bad_value")


@pytest.mark.parametrize("items", [1, "12", None, {}])
def test_items_must_be_a_list(tracker, items):
    assert bulk(tracker, items, "close") == refused("bad_value")


def test_no_items(tracker):
    assert bulk(tracker, [], "close") == {"ok": True}


def test_command_added_later(tracker):
    seen = []
    tracker._commands["later"] = lambda command: seen.append(
        command["item"]) or {}
    assert bulk(tracker, [3, 1], "later") == {"ok": True}
    assert seen == [3, 1]
