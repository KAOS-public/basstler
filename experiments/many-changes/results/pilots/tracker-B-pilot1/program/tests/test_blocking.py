import pytest

from commands import COMMANDS

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def three(run):
    for title in "abc":
        run("create", title=title)
    return run


def shown(run, number=1):
    return run("show", item=number)


def blockers(run, number=1):
    return shown(run, number)["blocked_by"]


def journal(run, number=1):
    return run("journal", item=number)["entries"]


def entry(old, new):
    return {"field": "blocked_by", "from": old, "to": new, "by": None}


def test_blockers_are_sorted_and_journaled_only_on_change(three):
    for by in [3, 2.0, 3]:
        assert three("block", item=1, blocker=by) == OK
    assert blockers(three) == [2, 3]
    assert [type(number) for number in blockers(three)] == [int, int]
    for _ in range(2):
        assert three("unblock", item=1, blocker=3) == OK
    assert journal(three) == [
        entry([], [3]), entry([3], [2, 3]), entry([2, 3], [2]),
    ]
    assert journal(three, 2) == []


@pytest.mark.parametrize("do", ["block", "unblock"])
@pytest.mark.parametrize("item, by", [(1, 9), (9, 1), (9, 9)])
def test_unknown_item(three, do, item, by):
    assert three(do, item=item, blocker=by) == refused("unknown_item")


@pytest.mark.parametrize("do", ["start", "close"])
def test_waiting_item_cannot_be_started_or_closed(three, do):
    three("block", item=1, blocker=2)
    before = shown(three), journal(three)
    assert three(do, item=1) == refused("blocked")
    assert (shown(three), journal(three)) == before
    three("close", item=2)
    assert three(do, item=1) == OK


def test_one_open_blocker_is_enough_and_unblocking_frees(three):
    three("block", item=1, blocker=2)
    three("block", item=1, blocker=3)
    three("close", item=2)
    assert three("close", item=1) == refused("blocked")
    three("unblock", item=1, blocker=3)
    assert three("close", item=1) == OK


def test_only_direct_blockers_count(three):
    three("block", item=2, blocker=3)
    three("close", item=3)
    three("close", item=2)
    three("reopen", item=3)
    three("block", item=1, blocker=2)
    assert three("close", item=1) == OK


def test_doing_item_may_be_blocked_but_not_closed(three):
    three("start", item=1)
    assert three("block", item=1, blocker=2) == OK
    assert three("start", item=1) == refused("wrong_state")
    assert three("close", item=1) == refused("blocked")
    assert shown(three)["state"] == "doing"


def test_done_item_takes_no_new_blocker(three):
    three("block", item=1, blocker=2)
    three("close", item=2)
    three("close", item=1)
    assert three("block", item=1, blocker=3) == refused("wrong_state")
    assert three("block", item=1, blocker=1) == refused("wrong_state")
    assert three("block", item=1, blocker=2) == OK
    assert blockers(three) == [2]
    assert three("unblock", item=1, blocker=2) == OK


def test_reopening_a_blocker_keeps_the_waiting_item_done(three):
    three("block", item=1, blocker=2)
    three("close", item=2)
    three("close", item=1)
    assert three("reopen", item=2) == OK
    assert shown(three)["state"] == "done"
    assert three("reopen", item=1) == OK
    assert three("start", item=1) == refused("blocked")


@pytest.mark.parametrize("by", [1, 2, 3])
def test_cycle(three, by):
    three("block", item=2, blocker=1)
    three("block", item=3, blocker=2)
    three("close", item=1)
    three("reopen", item=1)
    before = journal(three)
    assert three("block", item=1, blocker=by) == refused("cycle")
    assert blockers(three) == []
    assert journal(three) == before


def test_later_command_cannot_get_past_the_rules(three, monkeypatch):
    def force(store, command):
        store.add_user("ann")
        store.add("new")
        item = store.get(1)
        item.title = "changed"
        item.state = command["state"]
        item.blocked_by = command["blockers"]
        return {}

    monkeypatch.setitem(COMMANDS, "force", force)
    before = shown(three)
    for state, numbers, code in [("done", [2], "blocked"),
                                 ("doing", [2], "blocked"),
                                 ("done", [1], "cycle")]:
        answer = three("force", state=state, blockers=numbers)
        assert answer == refused(code)
    assert shown(three) == before
    assert journal(three) == []
    assert shown(three, 4) == refused("unknown_item")
    assert three("add_user", user="ann") == OK
