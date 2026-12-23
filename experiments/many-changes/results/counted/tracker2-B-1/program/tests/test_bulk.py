import pytest

from test_tracker import journal, refused, run
from tracker import Tracker

OK = {"ok": True}


@pytest.fixture
def tracker():
    """Member ann and three open items."""
    tracker = Tracker()
    run(tracker, "add_user", user="ann")
    for title in "abc":
        run(tracker, "create", title=title)
    return tracker


def bulk(tracker, items, do, by=None, **fields):
    extra = {} if by is None else {"by": by}
    return run(tracker, "bulk", items=items,
               change={"do": do, **fields}, **extra)


def refused_for(code, item):
    return {**refused(code), "item": item}


def show(tracker, item):
    return run(tracker, "show", item=item)


def everything(tracker):
    return [(show(tracker, n), journal(tracker, n)) for n in (1, 2, 3)]


def test_gives_the_change_for_each_item(tracker):
    assert bulk(tracker, [3, 1], "set_priority", priority=1) == OK
    assert [show(tracker, n)["priority"] for n in (1, 2, 3)] == [1, 3, 1]


def test_a_refused_item_undoes_all_and_is_named(tracker):
    run(tracker, "close", item=2)
    before = everything(tracker)
    assert bulk(tracker, [1, 2, 3], "start") == refused_for("wrong_state", 2)
    assert bulk(tracker, [1, 9], "start") == refused_for("unknown_item", 9)
    assert everything(tracker) == before


def test_steps_follow_the_order_of_items(tracker):
    run(tracker, "set_parent", item=2, parent=1)
    assert bulk(tracker, [1, 2], "close") == refused_for("open_parts", 1)
    assert bulk(tracker, [2, 1], "close") == OK


def test_a_number_twice_is_given_twice(tracker):
    assert bulk(tracker, [1, 1], "start") == refused_for("wrong_state", 1)


def test_limit_refuses_the_item_that_exceeds_it(tracker):
    run(tracker, "set_limit", user="ann", limit=1)
    bulk(tracker, [1, 2], "assign", user="ann")
    assert bulk(tracker, [1, 2], "start") == refused_for("too_much_work", 2)
    assert show(tracker, 1)["state"] == "open"


def test_archive_and_unarchive(tracker):
    bulk(tracker, [1, 2], "close")
    assert bulk(tracker, [1, 2], "archive") == OK
    assert bulk(tracker, [1], "edit", title="x") == refused_for("archived", 1)
    assert bulk(tracker, [2, 1], "unarchive") == OK
    assert bulk(tracker, [1, 1], "archive") == refused_for("archived", 1)


@pytest.mark.parametrize("do", [
    "show", "journal", "list", "search", "load", "create", "add_user",
    "set_role", "protect", "set_limit", "bulk", "nope"])
@pytest.mark.parametrize("items", [[], [1]])
def test_other_commands_are_bad_value(tracker, do, items):
    assert bulk(tracker, items, do, by="bob") == refused("bad_value")


def test_no_items_is_accepted_but_by_is_checked(tracker):
    assert bulk(tracker, [], "set_priority", priority=9) == OK
    assert bulk(tracker, [], "start", by="bob") == refused("unknown_user")


def test_errors_of_an_item_keep_their_order_with_by(tracker):
    assert bulk(tracker, [1], "start", by="bob") == refused_for(
        "unknown_user", 1)
    assert bulk(tracker, [9], "start", by="bob") == refused_for(
        "unknown_item", 9)
    assert bulk(tracker, [1], "start", by=" ") == refused("bad_value")
    assert show(tracker, 1)["state"] == "open"


def test_by_of_bulk_counts_for_all(tracker):
    run(tracker, "protect", on=True, by="ann")
    assert bulk(tracker, [1], "start") == refused("not_allowed")
    assert bulk(tracker, [1], "start", by=None) == refused("not_allowed")
    assert run(tracker, "bulk", items=[1], by=" ann ",
               change={"do": "start", "by": "bob"}) == OK
    assert journal(tracker, 1)[0]["by"] == "ann"


def test_the_journal_sees_one_command(tracker):
    run(tracker, "add_label", item=2, label="x")
    run(tracker, "add_label", item=3, label="y")
    assert bulk(tracker, [2, 3], "merge", into=1) == OK
    assert journal(tracker, 1) == [
        {"field": "labels", "from": [], "to": ["x", "y"], "by": None}]
