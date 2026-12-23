import pytest

from commands import COMMANDS

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def archived(run):
    """Item 1 is archived; 2 is a done part of it, 3 a done part of 2.

    Item 4 is open and waits for 1.
    """
    run("create", title="a")
    run("create", title="b", parent=1)
    run("create", title="c", parent=2)
    run("create", title="d")
    run("block", item=4, blocker=1)
    for number in (3, 2, 1):
        assert run("close", item=number) == OK
    assert run("archive", item=1) == OK
    return run


def everything(run):
    return [(run("show", item=n), run("journal", item=n)) for n in range(1, 5)]


def numbers(answer):
    return [item["item"] for item in answer["items"]]


def test_archive_and_unarchive_are_journaled(archived):
    assert archived("show", item=1)["archived"] is True
    assert archived("unarchive", item=1) == OK
    assert archived("show", item=1)["archived"] is False
    assert archived("journal", item=1)["entries"][-2:] == [
        {"field": "archived", "from": False, "to": True, "by": None},
        {"field": "archived", "from": True, "to": False, "by": None},
    ]
    assert numbers(archived("list")) == [1, 2, 3, 4]


def test_wrong_state_and_unknown_item(run):
    run("create", title="a")
    assert run("archive", item=1) == refused("wrong_state")
    assert run("unarchive", item=1) == refused("wrong_state")
    run("start", item=1)
    assert run("archive", item=1) == refused("wrong_state")
    assert run("archive", item=2) == refused("unknown_item")
    assert run("unarchive", item=2) == refused("unknown_item")


@pytest.mark.parametrize("do, fields", [
    ("list", {}),
    ("list", {"state": "done"}),
    ("search", {}),
    ("search", {"text": "a"}),
])
def test_left_out_of_lists(archived, do, fields):
    assert 1 not in numbers(archived(do, **fields))


@pytest.mark.parametrize("do, fields", [
    ("archive", {"item": 1}),
    ("start", {"item": 1}),
    ("close", {"item": 1}),
    ("reopen", {"item": 1}),
    ("set_priority", {"item": 1, "priority": 3}),
    ("edit", {"item": 1, "title": "a"}),
    ("add_label", {"item": 1, "label": "x"}),
    ("remove_label", {"item": 1, "label": "x"}),
    ("assign", {"item": 1, "user": None}),
    ("block", {"item": 1, "blocker": 4}),
    ("block", {"item": 4, "blocker": 1}),
    ("unblock", {"item": 1, "blocker": 4}),
    ("unblock", {"item": 4, "blocker": 1}),
    ("set_parent", {"item": 1, "parent": None}),
    ("set_parent", {"item": 4, "parent": 1}),
    ("create", {"title": "e", "parent": 1}),
    # these name no archived item, but would open one
    ("reopen", {"item": 2}),
    ("reopen", {"item": 3}),
    ("create", {"title": "e", "parent": 3}),
    ("set_parent", {"item": 4, "parent": 3}),
])
def test_refused_and_nothing_changes(archived, do, fields):
    before = everything(archived)
    assert archived(do, **fields) == refused("archived")
    assert everything(archived) == before
    assert archived("create", title="e") == {"ok": True, "item": 5}


@pytest.mark.parametrize("do, fields, code", [
    ("set_priority", {"item": 1, "priority": 9}, "bad_value"),
    ("block", {"item": 1, "blocker": 9}, "unknown_item"),
    ("assign", {"item": 1, "user": "ann"}, "unknown_user"),
])
def test_errors_before_archived(archived, do, fields, code):
    assert archived(do, **fields) == refused(code)


def test_archived_comes_before_cycle(archived):
    archived("unarchive", item=1)
    archived("set_parent", item=1, parent=4)
    archived("archive", item=1)
    # a loop of parts, which would also open the archived item
    assert archived("set_parent", item=4, parent=3) == refused("archived")


def test_later_command_cannot_change_an_archived_item(archived, monkeypatch):
    def rename_all(store, command):
        for number in (1, 2):
            store.get(number).title = "z"
        return {}

    monkeypatch.setitem(COMMANDS, "rename_all", rename_all)
    assert archived("rename_all") == refused("archived")
    assert archived("show", item=2)["title"] == "b"


def test_counts_as_done_for_waiting_item(archived):
    assert archived("start", item=4) == OK


def test_part_may_leave_an_archived_item(archived):
    assert archived("set_parent", item=2, parent=None) == OK
    assert archived("reopen", item=2) == OK
