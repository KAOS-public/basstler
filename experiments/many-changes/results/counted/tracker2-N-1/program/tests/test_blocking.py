import pytest
from conftest import OK, refused


pytestmark = pytest.mark.usefixtures("three_items")


def shown(run, item=1):
    return run("show", item=item)


def blockers(run, item=1):
    return shown(run, item)["blocked_by"]


def journal(run, item=1):
    return run("journal", item=item)["entries"]


def test_blockers_are_sorted_and_journalled(run):
    assert run("block", item=1, blocker=3) == OK
    assert run("block", item=1, blocker=2.0) == OK
    assert repr(blockers(run)) == "[2, 3]"
    assert run("unblock", item=1, blocker=3) == OK
    assert blockers(run) == [2]
    assert journal(run)[0] == {
        "field": "blocked_by", "from": [2, 3], "to": [2], "by": None
    }
    assert len(journal(run)) == 3
    assert journal(run, item=2) == []


def test_repeating_changes_nothing(run):
    run("block", item=1, blocker=2)
    assert run("block", item=1, blocker=2) == OK
    assert run("unblock", item=1, blocker=3) == OK
    assert blockers(run) == [2]
    assert len(journal(run)) == 1


def test_done_item_gets_no_new_blocker(run):
    run("block", item=1, blocker=2)
    run("close", item=2)
    run("close", item=1)
    assert run("block", item=1, blocker=3) == refused("wrong_state")
    assert run("block", item=1, blocker=2) == OK
    assert blockers(run) == [2]
    assert run("unblock", item=1, blocker=2) == OK


def test_waiting_item_may_be_started(run):
    run("block", item=1, blocker=2)
    assert run("start", item=1) == OK
    assert shown(run)["state"] == "doing"


@pytest.mark.parametrize("started", [False, True])
def test_waiting_item_cannot_be_closed(run, started):
    run("block", item=1, blocker=2)
    if started:
        run("start", item=1)
    before = shown(run), journal(run)
    assert run("close", item=1) == refused("blocked")
    assert (shown(run), journal(run)) == before
    run("close", item=2)
    assert run("close", item=1) == OK


def test_one_open_blocker_is_enough_and_unblock_frees(run):
    run("block", item=1, blocker=2)
    run("block", item=1, blocker=3)
    run("close", item=2)
    assert run("close", item=1) == refused("blocked")
    run("unblock", item=1, blocker=3)
    assert run("close", item=1) == OK


def test_state_is_kept_when_a_blocker_appears(run):
    run("start", item=1)
    assert run("block", item=1, blocker=2) == OK
    assert shown(run)["state"] == "doing"
    assert run("start", item=1) == refused("wrong_state")
    assert run("close", item=1) == refused("blocked")


def test_reopened_blocker_blocks_again_but_done_stays(run):
    run("block", item=1, blocker=2)
    run("close", item=2)
    run("close", item=1)
    assert run("reopen", item=2) == OK
    assert shown(run)["state"] == "done"
    assert run("reopen", item=1) == OK
    assert run("close", item=1) == refused("blocked")


@pytest.mark.parametrize("chain, last", [
    ([], (1, 1)),
    ([(1, 2)], (2, 1)),
    ([(1, 2), (2, 3)], (3, 1)),
])
def test_cycle(run, chain, last):
    for item, by in chain:
        run("block", item=item, blocker=by)
    item, by = last
    before = blockers(run, item), journal(run, item)
    assert run("block", item=item, blocker=by) == refused("cycle")
    assert (blockers(run, item), journal(run, item)) == before


def test_two_ways_to_the_same_item_are_no_cycle(run):
    for item, by in [(1, 2), (1, 3), (2, 3)]:
        assert run("block", item=item, blocker=by) == OK


def test_wrong_state_comes_before_cycle(run):
    run("close", item=1)
    assert run("block", item=1, blocker=1) == refused("wrong_state")


@pytest.mark.parametrize("do", ["block", "unblock"])
@pytest.mark.parametrize("item, by", [(9, 1), (1, 9)])
def test_unknown_item(run, do, item, by):
    run("close", item=1)
    assert run(do, item=item, blocker=by) == refused("unknown_item")


def test_first_shortens_blockers_shown(run):
    run("block", item=1, blocker=2)
    run("block", item=1, blocker=3)
    assert run("show", item=1, first=1)["blocked_by"] == [2]
    assert blockers(run) == [2, 3]


def test_later_command_cannot_close_waiting_items(run, add_command):
    def change(item):
        item.title = "z"
        item.state = "done"

    run("block", item=3, blocker=1)
    add_command("move_all", lambda item: item.item > 1 and change(item))
    before = [shown(run, number) for number in (1, 2, 3)]
    assert run("move_all") == refused("blocked")
    assert [shown(run, number) for number in (1, 2, 3)] == before
    assert journal(run, item=2) == []


def test_later_command_may_start_waiting_items(run, add_command):
    run("block", item=1, blocker=2)
    add_command("start_all", lambda item: setattr(item, "state", "doing"))
    assert run("start_all") == OK
    assert shown(run)["state"] == "doing"


def test_later_command_may_close_item_together_with_blocker(run, add_command):
    add_command("close_all", lambda item: setattr(item, "state", "done"))
    run("block", item=1, blocker=2)
    assert run("close_all") == OK


def test_cycle_comes_before_blocked_for_later_commands(run, add_command):
    def change(item):
        item.blocked_by = [item.item]
        item.state = "done"

    add_command("tangle", change)
    assert run("tangle") == refused("cycle")
    assert shown(run)["state"] == "open"
