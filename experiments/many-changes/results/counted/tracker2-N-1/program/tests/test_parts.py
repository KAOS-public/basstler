import pytest
from conftest import OK, refused


pytestmark = pytest.mark.usefixtures("three_items")


def states(run, count=3):
    return [run("show", item=n)["state"] for n in range(1, count + 1)]


def parent(run, item):
    return run("show", item=item)["parent"]


def journal(run, item):
    return run("journal", item=item)["entries"]


def chain(run):
    """3 is a part of 2, which is a part of 1."""
    run("set_parent", item=2, parent=1)
    run("set_parent", item=3, parent=2)


def close_all(run):
    for item in (3, 2, 1):
        assert run("close", item=item) == OK


def test_set_parent_answers_before_and_is_journalled(run):
    assert run("set_parent", item=2, parent=1.0) == {**OK, "before": None}
    assert repr(parent(run, 2)) == "1"
    assert run("set_parent", item=2, parent=3) == {**OK, "before": 1}
    assert run("set_parent", item=2, parent=None) == {**OK, "before": 3}
    assert parent(run, 2) is None
    assert journal(run, 2)[0] == {"field": "parent", "from": 3, "to": None, "by": None}


@pytest.mark.parametrize("item, above", [(9, 1), (1, 9), (9, None)])
def test_set_parent_unknown_item(run, item, above):
    assert run("set_parent", item=item, parent=above) == refused(
        "unknown_item"
    )


def test_create_with_parent(run):
    assert run("create", title="d", parent=1) == {**OK, "item": 4}
    assert parent(run, 4) == 1
    assert journal(run, 4) == []
    assert run("create", title="e", parent=None) == {**OK, "item": 5}


def test_create_with_unknown_parent_creates_nothing(run):
    assert run("create", title="d", parent=4) == refused("unknown_item")
    assert run("create", title=" ", parent=9) == refused("bad_value")
    assert run("create", title="d") == {**OK, "item": 4}


@pytest.mark.parametrize("item, above", [(1, 1), (1, 2), (1, 3)])
def test_cycle(run, item, above):
    chain(run)
    assert run("set_parent", item=item, parent=above) == refused("cycle")
    assert parent(run, item) is None


def test_part_may_wait_for_its_whole(run):
    run("set_parent", item=2, parent=1)
    assert run("block", item=2, blocker=1) == OK


def test_open_parts(run):
    chain(run)
    assert run("close", item=1) == refused("open_parts")
    assert states(run) == ["open"] * 3
    close_all(run)
    assert states(run) == ["done"] * 3


def test_blocked_comes_before_open_parts(run):
    run("set_parent", item=2, parent=1)
    run("block", item=1, blocker=3)
    assert run("close", item=1) == refused("blocked")


def test_reopening_a_part_reopens_all_above(run):
    chain(run)
    close_all(run)
    assert run("reopen", item=3) == OK
    assert states(run) == ["open"] * 3
    assert journal(run, 1)[0] == {
        "field": "state", "from": "done", "to": "open", "by": None
    }


def test_doing_item_above_a_reopened_one_becomes_open(run):
    chain(run)
    run("start", item=1)
    run("close", item=3)
    run("close", item=2)
    run("reopen", item=3)
    assert states(run) == ["open"] * 3


def test_doing_whole_stays_if_no_done_item_loses_a_part(run):
    run("set_parent", item=2, parent=1)
    run("start", item=1)
    run("close", item=2)
    run("reopen", item=2)
    assert states(run)[0] == "doing"


@pytest.mark.parametrize("do, fields", [
    ("set_parent", {"item": 3, "parent": 2}),
    ("create", {"title": "d", "parent": 2}),
])
def test_new_open_part_reopens(run, do, fields):
    run("set_parent", item=2, parent=1)
    run("close", item=2)
    run("close", item=1)
    assert run(do, **fields)["ok"]
    assert states(run)[:2] == ["open", "open"]
    assert journal(run, 1)[0]["to"] == "open"


def test_reopened_blocker_blocks_within_the_same_command(run, add_command):
    def change(item):
        if item.item == 2:
            item.state = "open"
        if item.item == 3:
            item.state = "done"

    run("set_parent", item=2, parent=1)
    run("block", item=3, blocker=1)
    run("close", item=2)
    run("close", item=1)
    add_command("swap", change)
    assert run("swap") == refused("blocked")
    assert states(run) == ["done", "done", "open"]


def test_later_command_reopening_a_part(run, add_command):
    chain(run)
    close_all(run)
    add_command("undo", lambda item: item.item == 3 and setattr(
        item, "state", "doing"
    ))
    assert run("undo") == OK
    assert states(run) == ["open", "open", "doing"]


@pytest.mark.parametrize("reopened", [2, 3])
def test_later_command_cannot_close_over_open_parts(run, add_command, reopened):
    def change(item):
        if item.item == 1:
            item.state = "done"
        if item.item == reopened:
            item.state = "open"

    chain(run)
    run("close", item=3)
    run("close", item=2)
    add_command("force", change)
    assert run("force") == refused("open_parts")
    assert states(run) == ["open", "done", "done"]


def test_later_command_may_close_everything_at_once(run, add_command):
    chain(run)
    add_command("finish", lambda item: setattr(item, "state", "done"))
    assert run("finish") == OK
