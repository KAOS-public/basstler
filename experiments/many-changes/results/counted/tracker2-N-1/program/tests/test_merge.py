import pytest
from conftest import OK, refused


pytestmark = pytest.mark.usefixtures("three_items")


def shown(run, item):
    return run("show", item=item)


def everything(run, count):
    return [
        (shown(run, n), run("journal", item=n)["entries"])
        for n in range(1, count + 1)
    ]


def merge(run, item=1, into=2):
    return run("merge", item=item, into=into)


def test_merge_moves_labels_parts_and_waiting_items(run):
    for title in "de":
        run("create", title=title)
    run("add_label", item=1, label="x")
    run("add_label", item=1, label="a")
    run("add_label", item=2, label="x")
    run("add_label", item=2, label="m")
    run("set_parent", item=3, parent=1)
    run("block", item=4, blocker=1)
    run("block", item=4, blocker=5)
    run("block", item=1, blocker=5)
    assert merge(run) == OK
    assert shown(run, 2)["labels"] == ["a", "m", "x"]
    assert shown(run, 2)["state"] == "open"
    assert shown(run, 3)["parent"] == 2
    assert shown(run, 4)["blocked_by"] == [2, 5]
    assert shown(run, 1)["blocked_by"] == []
    assert shown(run, 1)["state"] == "done"
    assert shown(run, 1)["labels"] == ["a", "x"]


def test_merge_is_journalled_with_by(run):
    run("block", item=3, blocker=1)
    run("block", item=3, blocker=2)
    assert run("merge", item=1, into=2, by="ann") == OK
    assert run("journal", item=3)["entries"][0] == {
        "field": "blocked_by", "from": [1, 2], "to": [2], "by": "ann"
    }
    assert run("journal", item=1)["entries"] == [
        {"field": "state", "from": "open", "to": "done", "by": "ann"}
    ]


def test_blocked_item_can_be_merged_away(run):
    run("block", item=1, blocker=3)
    run("start", item=2)
    assert merge(run) == OK


def test_item_waiting_for_the_other_way_round(run):
    run("block", item=1, blocker=2)
    assert merge(run) == OK
    assert shown(run, 2)["blocked_by"] == []


def test_part_of_the_target_may_be_merged_into_it(run):
    run("set_parent", item=1, parent=2)
    assert merge(run) == OK
    assert shown(run, 1)["parent"] == 2


def test_done_waiter_keeps_its_state(run):
    run("block", item=3, blocker=1)
    run("close", item=1)
    run("close", item=3)
    run("reopen", item=1)
    assert merge(run) == OK
    assert shown(run, 3)["state"] == "done"
    assert shown(run, 3)["blocked_by"] == [2]


@pytest.mark.parametrize("item", [1, 9])
def test_same_item_twice(run, item):
    assert merge(run, item, item) == refused("bad_value")


@pytest.mark.parametrize("item, into", [(9, 1), (1, 9)])
def test_unknown_item(run, item, into):
    run("close", item=1)
    assert merge(run, item, into) == refused("unknown_item")


@pytest.mark.parametrize("done", [1, 2])
def test_done_items_are_not_merged(run, done):
    run("close", item=done)
    before = everything(run, 3)
    assert merge(run) == refused("wrong_state")
    assert everything(run, 3) == before


@pytest.mark.parametrize("commands", [
    [("block", {"item": 2, "blocker": 1})],
    [("block", {"item": 2, "blocker": 3}), ("block", {"item": 3, "blocker": 1})],
    [("set_parent", {"item": 2, "parent": 1})],
    [("set_parent", {"item": 2, "parent": 3}),
     ("set_parent", {"item": 3, "parent": 1})],
])
def test_cycle(run, commands):
    run("add_label", item=1, label="x")
    for do, fields in commands:
        assert run(do, **fields)["ok"]
    before = everything(run, 3)
    assert merge(run) == refused("cycle")
    assert everything(run, 3) == before


@pytest.mark.parametrize("item, into", [(1, 2), (2, 1)])
def test_archived_item_named(run, item, into):
    run("close", item=1)
    run("archive", item=1)
    assert merge(run, item, into) == refused("archived")


def part_of_first(run):
    run("set_parent", item=3, parent=1)


def waits_for_first(run):
    run("block", item=3, blocker=1)


@pytest.mark.parametrize("link", [part_of_first, waits_for_first])
@pytest.mark.parametrize("target_done", [False, True])
def test_archived_item_that_would_change(run, link, target_done):
    link(run)
    run("close", item=1)
    run("close", item=3)
    run("archive", item=3)
    run("reopen", item=1)
    if target_done:
        run("close", item=2)
    before = everything(run, 3)
    assert merge(run) == refused("archived")
    assert everything(run, 3) == before


def test_guest_may_not_merge(run):
    run("add_user", user="gus")
    run("set_role", user="gus", role="guest")
    run("protect", on=True)
    assert run("merge", item=1, into=2, by="gus") == refused("not_allowed")
