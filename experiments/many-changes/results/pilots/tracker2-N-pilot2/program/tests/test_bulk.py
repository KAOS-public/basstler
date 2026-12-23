import pytest

from helpers import refused, run
from tracker import Tracker


def send(tracker, do, **fields):
    return tracker.handle({"do": do, **fields})


def bulk(tracker, items, do, by=None, **fields):
    return send(tracker, "bulk", items=items, change={"do": do, **fields},
                by=by)


def refused_for(number, code):
    return {**refused(code), "item": number}


@pytest.fixture
def three(tracker):
    """A tracker that holds the items 1, 2 and 3."""
    send(tracker, "create", title="Oil hinge")
    send(tracker, "create", title="Sand frame")
    return tracker


def field(tracker, name, numbers=(1, 2, 3)):
    return [run(tracker, "show", number)[name] for number in numbers]


def test_gives_the_command_for_each_item(three):
    assert bulk(three, [3, 1], "set_priority", priority=1) == {"ok": True}
    assert field(three, "priority") == [1, 3, 1]


def test_item_in_change_is_replaced(three):
    bulk(three, [2], "start", item=1)
    assert field(three, "state") == ["open", "doing", "open"]


def test_each_item_sees_what_the_ones_before_did(three):
    assert bulk(three, [3, 3], "close") == refused_for(3, "wrong_state")
    assert field(three, "state") == ["open"] * 3


def test_no_items_changes_nothing(three):
    assert bulk(three, [], "start") == {"ok": True}
    assert field(three, "state") == ["open"] * 3


@pytest.mark.parametrize("do", ["show", "journal", "create", "list", "search",
                                "add_user", "load", "set_role", "protect",
                                "set_limit", "bulk", "nope"])
@pytest.mark.parametrize("items", [[], [9]])
def test_only_changing_commands_with_an_item(three, do, items):
    assert bulk(three, items, do) == refused("bad_value")


@pytest.mark.parametrize("items, do, fields, number, code", [
    ([1, 9, 8], "start", {}, 9, "unknown_item"),
    ([3, 1], "set_priority", {"priority": 9}, 3, "bad_value"),
    ([1, 2], "assign", {"user": "bob"}, 1, "unknown_user"),
    ([1, 2, 1], "start", {}, 1, "wrong_state"),
])
def test_refusal_names_the_item_and_changes_nothing(three, items, do, fields,
                                                    number, code):
    before = [run(three, "show", item) for item in (1, 2, 3)]
    assert bulk(three, items, do, **fields) == refused_for(number, code)
    assert [run(three, "show", item) for item in (1, 2, 3)] == before
    assert run(three, "journal")["entries"] == []


def test_limit_is_kept_item_by_item(three):
    send(three, "add_user", user="ann")
    bulk(three, [1, 2, 3], "assign", user="ann")
    send(three, "set_limit", user="ann", limit=2)
    assert bulk(three, [1, 2, 3], "start") == refused_for(3, "too_much_work")
    assert field(three, "state") == ["open"] * 3


def test_archive_and_unarchive_many(three):
    bulk(three, [1, 2], "close")
    assert bulk(three, [1, 2], "archive") == {"ok": True}
    assert bulk(three, [3, 1], "set_estimate", hours=2) == refused_for(
        1, "archived")
    assert field(three, "estimate") == [0, 0, 0]
    assert bulk(three, [2, 1], "unarchive") == {"ok": True}
    assert field(three, "archived") == [False] * 3


def test_done_parents_are_opened(three):
    run(three, "set_parent", 2, parent=1)
    bulk(three, [2, 1], "close")
    assert bulk(three, [2], "reopen") == {"ok": True}
    assert field(three, "state") == ["open"] * 3


def test_journal_compares_before_and_after_the_whole_command(three):
    send(three, "add_user", user="ann")
    run(three, "add_label", 1, label="a")
    run(three, "add_label", 2, label="b")
    bulk(three, [2, 1], "merge", into=3, by=" ann ")
    assert run(three, "journal", 3)["entries"] == [
        {"field": "labels", "from": [], "to": ["a", "b"], "by": "ann"}]


@pytest.mark.parametrize("by", [None, "gus", "bob"])
def test_protection_judges_the_by_of_the_bulk_command(by):
    tracker = Tracker()
    send(tracker, "create", title="Door")
    send(tracker, "add_user", user="ann")
    send(tracker, "add_user", user="gus")
    send(tracker, "set_role", user="gus", role="guest")
    send(tracker, "protect", on=True)
    change = {"do": "start", "by": "ann"}
    assert send(tracker, "bulk", items=[1], change=change,
                by=by) == refused("not_allowed")
    assert bulk(tracker, [1], "start", by="ann") == {"ok": True}
