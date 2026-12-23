import json
import re
from pathlib import Path

from conftest import OK, refused

from tracker import commands


def bulk(run, items, do, by=None, **fields):
    extra = {} if by is None else {"by": by}
    return run("bulk", items=items, change={"do": do, **fields}, **extra)


def refused_for(error, item):
    return {**refused(error), "item": item}


def show(run, item):
    return run("show", item=item)


def test_changes_each_of_the_items(run, three_items):
    assert bulk(run, [3, 1], "set_priority", priority=1) == OK
    assert [show(run, n)["priority"] for n in (1, 2, 3)] == [1, 3, 1]


def test_goes_in_the_order_of_items(run, three_items):
    run("block", item=2, blocker=1)
    assert bulk(run, [2, 1], "close") == refused_for("blocked", 2)
    assert bulk(run, [1, 2], "close") == OK


def test_refusal_for_one_item_changes_nothing(run, three_items):
    run("start", item=2)
    before = [show(run, n) for n in (1, 2, 3)]
    assert bulk(run, [1, 2, 3], "start") == refused_for("wrong_state", 2)
    assert [show(run, n) for n in (1, 2, 3)] == before
    assert run("journal", item=1)["entries"] == []


def test_reports_the_first_item_refused(run, three_items):
    assert bulk(run, [1, 9, 8], "close") == refused_for("unknown_item", 9)
    assert bulk(run, [3, 1], "set_priority", priority=9) == refused_for(
        "bad_value", 3)


def test_item_in_change_is_replaced(run, three_items):
    assert bulk(run, [1], "close", item=2) == OK
    assert show(run, 1)["state"] == "done"
    assert show(run, 2)["state"] == "open"


def test_change_that_cannot_be_given_is_bad_value(run, three_items):
    for do in ("show", "journal", "list", "create", "protect", "bulk", "nope"):
        assert bulk(run, [1], do) == refused("bad_value"), do
        assert bulk(run, [], do) == refused("bad_value"), do
    assert run("bulk", items=[1], change={}) == refused("bad_value")


def test_no_items_is_accepted(run):
    assert bulk(run, [], "close") == OK


def test_later_command_on_one_item_can_be_given(run, three_items, monkeypatch):
    def rename(store, command):
        store.find(command["item"]).title = "new"
        return {}

    monkeypatch.setitem(commands.HANDLERS, "rename", rename)
    monkeypatch.setattr(
        commands, "_ON_ONE_ITEM", commands._ON_ONE_ITEM | {rename})
    assert bulk(run, [2], "rename") == OK
    assert show(run, 2)["title"] == "new"


def test_all_documented_commands_with_an_item_are_known():
    readme = Path(__file__).resolve().parent.parent / "README.md"
    examples = [
        json.loads(text) for text in
        re.findall(r"^\| `(\{.*?\})` \|", readme.read_text(), re.MULTILINE)
    ]
    assert {example["do"] for example in examples} == set(commands.HANDLERS)
    documented = {
        commands.HANDLERS[example["do"]]
        for example in examples if "item" in example
    }
    assert documented == commands._ON_ONE_ITEM


def test_by_of_bulk_counts_for_all(run, three_items):
    run("add_user", user="ann")
    run("add_user", user="gus")
    run("set_role", user="gus", role="guest")
    run("protect", on=True)
    assert bulk(run, [1], "close") == refused("not_allowed")
    assert bulk(run, [1], "close", by="gus") == refused("not_allowed")
    assert bulk(run, [1], "show") == refused("not_allowed")
    assert bulk(run, [1, 2], "close", by=" ann ") == OK
    for item in (1, 2):
        assert run("journal", item=item)["entries"][0]["by"] == "ann"


def test_journal_takes_bulk_as_one_command(run, three_items):
    run("add_label", item=1, label="x")
    run("add_label", item=2, label="y")
    assert bulk(run, [1, 2], "merge", into=3) == OK
    assert run("journal", item=3)["entries"] == [
        {"field": "labels", "from": [], "to": ["x", "y"], "by": None},
    ]


def test_archived_item_is_refused(run, three_items):
    run("close", item=2)
    run("archive", item=2)
    assert bulk(run, [1, 2], "edit", title="x") == refused_for("archived", 2)
    assert show(run, 1)["title"] == "a"
    assert bulk(run, [2], "unarchive") == OK


def test_limit_refuses_the_item_that_goes_above_it(run, three_items):
    run("add_user", user="ann")
    run("set_limit", user="ann", limit=1)
    assert bulk(run, [1, 2], "assign", user="ann") == OK
    assert bulk(run, [2, 1], "start") == refused_for("too_much_work", 1)
    assert show(run, 2)["state"] == "open"
