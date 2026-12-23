"""One command given for several items at once."""

import pytest

from test_items import entry, journal, refused, send  # noqa: F401

OK = {"ok": True}


@pytest.fixture
def three(send):
    """A program with the items 1 to 3."""
    for title in "abc":
        send("create", title=title)
    return send


def bulk(send, items, do, by=None, **fields):
    return send("bulk", items=items, change={"do": do, **fields}, by=by)


def failed(code, item):
    return {**refused(code), "item": item}


def field(send, name, *items):
    return [send("show", item=item)[name] for item in items]


def test_changes_the_named_items_and_answers_only_ok(three):
    assert bulk(three, [3, 1], "set_priority", priority=1) == OK
    assert field(three, "priority", 1, 2, 3) == [1, 3, 1]
    assert three("journal", item=3) == journal(entry("priority", 3, 1))


def test_refusal_names_the_item_and_changes_nothing(three):
    three("close", item=2)
    assert bulk(three, [1, 2, 3], "close") == failed("wrong_state", 2)
    assert field(three, "state", 1, 3) == ["open", "open"]
    assert three("journal", item=1) == journal()


def test_items_are_taken_in_their_order(three):
    three("set_parent", item=2, parent=1)
    assert bulk(three, [1, 2], "close") == failed("open_parts", 1)
    assert bulk(three, [2, 1], "close") == OK


def test_first_refused_item_decides(three):
    three("close", item=1)
    assert bulk(three, [1, 9], "close") == failed("wrong_state", 1)
    assert bulk(three, [9, 1], "close") == failed("unknown_item", 9)


def test_reopened_wholes_are_taken_back(three):
    three("set_parent", item=2, parent=1)
    three("close", item=2)
    three("close", item=1)
    assert bulk(three, [2, 9], "reopen") == failed("unknown_item", 9)
    assert field(three, "state", 1, 2) == ["done", "done"]


def test_one_journal_entry_for_the_whole_command(three):
    three("add_label", item=1, label="x")
    three("add_label", item=2, label="y")
    assert bulk(three, [1, 2], "merge", into=3) == OK
    assert three("journal", item=3) == journal(
        entry("labels", [], ["x", "y"]))


def test_limit_names_the_first_item_above_it(three):
    three("add_user", user="ann")
    bulk(three, [1, 2, 3], "assign", user="ann")
    three("set_limit", user="ann", limit=1)
    assert bulk(three, [3, 1, 2], "start") == failed("too_much_work", 1)
    assert field(three, "state", 1, 2, 3) == ["open"] * 3


@pytest.mark.parametrize("do", [
    "show", "journal", "list", "search", "load", "create", "add_user",
    "set_role", "protect", "set_limit", "bulk", "delete", "add_sprint",
    "sprint"])
@pytest.mark.parametrize("items", [[], [1]])
def test_change_that_cannot_be_given(three, do, items):
    assert bulk(three, items, do, by="bob") == refused("bad_value")


def test_bad_value_in_change_names_the_item(three):
    assert bulk(three, [2, 1], "set_priority", priority=9) == failed(
        "bad_value", 2)
    assert bulk(three, [], "set_priority", priority=9) == OK


def test_item_and_by_inside_change_are_replaced(three):
    three("add_user", user="ann")
    change = {"do": "edit", "title": "z", "item": 2, "by": "bob"}
    assert three("bulk", items=[1], change=change) == OK
    assert field(three, "title", 1, 2) == ["z", "b"]
    assert three("journal", item=1)["entries"][0]["by"] is None


def test_unarchive(three):
    bulk(three, [1, 2], "close")
    assert bulk(three, [1, 2], "archive") == OK
    assert bulk(three, [1], "edit", title="z") == failed("archived", 1)
    assert bulk(three, [1, 2], "unarchive") == OK


@pytest.mark.parametrize("items, do, fields, answer", [
    ([1, 9], "close", {}, failed("unknown_user", 1)),
    ([9, 1], "close", {}, failed("unknown_item", 9)),
    ([1], "reopen", {}, failed("unknown_user", 1)),
    ([1], "edit", {"title": ""}, failed("bad_value", 1)),
    ([], "close", {}, refused("unknown_user")),
])
def test_unknown_giver(three, items, do, fields, answer):
    assert bulk(three, items, do, by="bob", **fields) == answer
    assert field(three, "state", 1) == ["open"]


def test_protection(three):
    three("add_user", user="ann")
    three("add_user", user="gus")
    three("set_role", user="gus", role="guest")
    three("protect", on=True)
    for by in (None, "gus", "bob"):
        assert bulk(three, [1], "close", by=by) == refused("not_allowed")
    assert bulk(three, [1, 2], "close", by=" ann ") == OK
    assert three("journal", item=2)["entries"][0]["by"] == "ann"
