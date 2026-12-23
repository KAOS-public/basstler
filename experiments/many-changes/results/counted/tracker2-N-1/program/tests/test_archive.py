import pytest
from conftest import OK, refused


@pytest.fixture(autouse=True)
def archived_first_item(run):
    """Item 1 is done and archived; items 2 and 3 are open."""
    for title in "abc":
        run("create", title=title)
    run("close", item=1)
    assert run("archive", item=1) == OK


def show(run, item):
    return run("show", item=item)


def listed(answer):
    return [item["item"] for item in answer["items"]]


def test_show_and_journal_still_give_it(run):
    assert show(run, 1)["archived"] is True
    assert show(run, 2)["archived"] is False
    assert run("journal", item=1, first=1)["entries"] == [
        {"field": "archived", "from": False, "to": True, "by": None}
    ]


@pytest.mark.parametrize("do, fields", [
    ("list", {}),
    ("list", {"state": "done"}),
    ("search", {}),
    ("search", {"text": "a"}),
])
def test_not_listed(run, do, fields):
    assert 1 not in listed(run(do, **fields))


def test_unarchive_brings_it_back(run):
    assert run("unarchive", item=1) == OK
    assert show(run, 1)["archived"] is False
    assert 1 in listed(run("list"))
    assert run("unarchive", item=1) == refused("wrong_state")


def test_only_done_items_can_be_archived(run):
    assert run("archive", item=2) == refused("wrong_state")
    assert run("unarchive", item=2) == refused("wrong_state")
    assert run("archive", item=9) == refused("unknown_item")
    assert run("unarchive", item=9) == refused("unknown_item")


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
    ("block", {"item": 1, "blocker": 2}),
    ("block", {"item": 2, "blocker": 1}),
    ("block", {"item": 1, "blocker": 1}),
    ("unblock", {"item": 1, "blocker": 2}),
    ("unblock", {"item": 2, "blocker": 1}),
    ("set_parent", {"item": 1, "parent": None}),
    ("set_parent", {"item": 2, "parent": 1}),
    ("set_parent", {"item": 1, "parent": 1}),
    ("create", {"title": "d", "parent": 1}),
])
def test_naming_it_is_refused(run, do, fields):
    before = [show(run, n) for n in (1, 2)]
    assert run(do, **fields) == refused("archived")
    assert [show(run, n) for n in (1, 2)] == before
    assert show(run, 4) == refused("unknown_item")


@pytest.mark.parametrize("do, fields, error", [
    ("edit", {"item": 1, "title": " "}, "bad_value"),
    ("block", {"item": 1, "blocker": 9}, "unknown_item"),
    ("assign", {"item": 1, "user": "nobody"}, "unknown_user"),
])
def test_earlier_errors_win(run, do, fields, error):
    assert run(do, **fields) == refused(error)


def test_a_change_that_would_reopen_it_is_refused(run):
    run("unarchive", item=1)
    run("set_parent", item=2, parent=1)
    run("close", item=2)
    run("close", item=1)
    run("archive", item=1)
    assert run("reopen", item=2) == refused("archived")
    assert show(run, 2)["state"] == "done"
    assert run("set_parent", item=3, parent=2) == refused("archived")
    assert show(run, 3)["parent"] is None


def test_archived_part_allows_closing_and_reopening_the_whole(run):
    run("unarchive", item=1)
    run("set_parent", item=1, parent=2)
    run("archive", item=1)
    assert run("close", item=2) == OK
    assert run("reopen", item=2) == OK


def test_it_counts_as_done_for_waiting_items(run):
    run("unarchive", item=1)
    run("block", item=2, blocker=1)
    run("archive", item=1)
    assert run("start", item=2) == OK
    assert show(run, 2)["blocked_by"] == [1]


@pytest.mark.parametrize("change", [
    lambda item: setattr(item, "priority", 1),
    lambda item: item.labels.append("x"),
    lambda item: setattr(item, "state", "doing"),
])
def test_later_commands_cannot_change_it(run, add_command, change):
    add_command("change_all", change)
    before = show(run, 1)
    assert run("change_all") == refused("archived")
    assert show(run, 1) == before


def test_archived_wins_over_later_rules(run, add_command):
    """Item 2 would be blocked, but changing item 1 is reported first."""
    run("block", item=2, blocker=3)
    def change(item):
        item.title = "z"
        item.state = "done"

    add_command("close_all", change)
    assert run("close_all") == refused("archived")
