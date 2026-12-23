import pytest

from test_items import refused
from tracker import CHANGES_WITHOUT_ITEM, Tracker


def give(tracker, do, **values):
    return tracker.handle({"do": do, **values})


def bulk(tracker, items, do, by=None, **values):
    return give(tracker, "bulk", items=items, change={"do": do, **values},
                by=by)


@pytest.fixture
def tracker():
    """Items 1, 2 and 3; ann is a member, gus is a guest."""
    tracker = Tracker()
    for title in "abc":
        give(tracker, "create", title=title)
    give(tracker, "add_user", user="ann")
    give(tracker, "add_user", user="gus")
    give(tracker, "set_role", user="gus", role="guest")
    return tracker


def everything(tracker):
    return [(give(tracker, "show", item=number),
             give(tracker, "journal", item=number))
            for number in (1, 2, 3)]


def field(tracker, item, name):
    return give(tracker, "show", item=item)[name]


def test_changes_each_named_item(tracker):
    assert bulk(tracker, [3, 1], "set_priority", priority=1) == {"ok": True}
    assert [field(tracker, n, "priority") for n in (1, 2, 3)] == [1, 3, 1]


def test_items_are_changed_in_the_given_order(tracker):
    give(tracker, "block", item=1, blocker=3)
    assert bulk(tracker, [3, 1], "close") == {"ok": True}
    give(tracker, "reopen", item=1)
    give(tracker, "reopen", item=3)
    assert bulk(tracker, [1, 3], "close") == {**refused("blocked"), "item": 1}


@pytest.mark.parametrize("items, do, values, code, item", [
    ([1, 9, 2], "start", {}, "unknown_item", 9),
    ([1, 1], "start", {}, "wrong_state", 1),
    ([2, 1], "set_priority", {"priority": 9}, "bad_value", 2),
    ([1, 2], "assign", {"user": "eve"}, "unknown_user", 1),
    ([1, 2], "block", {"blocker": 2}, "cycle", 2),
    ([1, 2], "merge", {"into": 2}, "bad_value", 2),
])
def test_refused_for_one_item_changes_nothing(tracker, items, do, values,
                                              code, item):
    before = everything(tracker)
    answer = bulk(tracker, items, do, **values)
    assert answer == {**refused(code), "item": item}
    assert everything(tracker) == before


@pytest.mark.parametrize("setup, do, code", [
    ([{"do": "close", "item": 2}, {"do": "archive", "item": 2}],
     "add_label", "archived"),
    ([{"do": "assign", "item": 1, "user": "ann"},
      {"do": "assign", "item": 2, "user": "ann"},
      {"do": "set_limit", "user": "ann", "limit": 1}],
     "start", "too_much_work"),
])
def test_guards_count_for_each_item(tracker, setup, do, code):
    for command in setup:
        assert tracker.handle(command)["ok"]
    before = everything(tracker)
    answer = bulk(tracker, [1, 2], do, label="x")
    assert answer == {**refused(code), "item": 2}
    assert everything(tracker) == before


def test_unarchive_many(tracker):
    bulk(tracker, [1, 2], "close")
    bulk(tracker, [1, 2], "archive")
    assert bulk(tracker, [1, 2], "unarchive") == {"ok": True}


@pytest.mark.parametrize("change", [
    None, 7, "start", {}, {"do": None}, {"do": ["start"]}, {"do": "nope"},
    {"do": "show"}, {"do": "journal"}, {"do": "list"}, {"do": "bulk"},
    *({"do": name} for name in CHANGES_WITHOUT_ITEM),
])
@pytest.mark.parametrize("items", [[], [1]])
def test_bad_change(tracker, change, items):
    answer = give(tracker, "bulk", items=items, change=change)
    assert answer == refused("bad_value")


@pytest.mark.parametrize("items", [None, 1, "1", [1, "2"], [True], [[1]]])
def test_bad_items(tracker, items):
    before = everything(tracker)
    assert bulk(tracker, items, "start") == refused("bad_value")
    assert everything(tracker) == before


def test_no_items_is_ok(tracker):
    assert bulk(tracker, [], "start") == {"ok": True}


def test_later_command_can_be_given(tracker):
    def shout(command):
        item = tracker._find(command)
        item.title = item.title.upper()
        return {}

    tracker._commands["shout"] = shout
    assert bulk(tracker, [1, 2], "shout") == {"ok": True}
    assert field(tracker, 2, "title") == "B"


def test_by_of_the_bulk_counts_for_all(tracker):
    give(tracker, "protect", on=True, by="ann")
    assert bulk(tracker, [1, 2], "start", by=" ann ") == {"ok": True}
    for number in (1, 2):
        entries = give(tracker, "journal", item=number)["entries"]
        assert entries[0]["by"] == "ann"


@pytest.mark.parametrize("by", [None, "gus", "eve"])
def test_protection_wants_a_member_in_the_bulk_itself(tracker, by):
    give(tracker, "protect", on=True, by="ann")
    assert bulk(tracker, [1], "start", by=by) == refused("not_allowed")
    assert field(tracker, 1, "state") == "open"


def test_by_in_the_change_does_not_count(tracker):
    change = {"do": "start", "by": "ann"}
    assert give(tracker, "bulk", items=[1], change=change) == {"ok": True}
    assert give(tracker, "journal", item=1)["entries"][0]["by"] is None


def test_bad_by(tracker):
    assert bulk(tracker, [1], "start", by=7) == refused("bad_value")
