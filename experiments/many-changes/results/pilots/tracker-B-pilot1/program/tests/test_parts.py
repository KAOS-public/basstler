import pytest

from commands import COMMANDS

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def chain(run):
    """Item 3 is a part of 2, which is a part of 1; 4 stands alone."""
    run("create", title="a")
    run("create", title="b", parent=1)
    run("create", title="c", parent=2)
    run("create", title="d")
    return run


def state(run, number):
    return run("show", item=number)["state"]


def parent(run, number):
    return run("show", item=number)["parent"]


def journal(run, number):
    return run("journal", item=number)["entries"]


def close_all(run):
    for number in (3, 2, 1):
        assert run("close", item=number) == OK


def test_set_parent_and_journal(chain):
    assert parent(chain, 4) is None
    assert chain("set_parent", item=4, parent=1.0) == OK
    assert type(parent(chain, 4)) is int
    assert chain("set_parent", item=4, parent=1) == OK
    assert chain("set_parent", item=4, parent=None) == OK
    assert journal(chain, 4) == [
        {"field": "parent", "from": None, "to": 1, "by": None},
        {"field": "parent", "from": 1, "to": None, "by": None},
    ]


@pytest.mark.parametrize("item, above", [(1, 1), (1, 2), (1, 3)])
def test_part_cycle(chain, item, above):
    assert chain("set_parent", item=item, parent=above) == refused("cycle")
    assert parent(chain, item) is None


@pytest.mark.parametrize("item, above", [(9, 1), (1, 9), (9, None)])
def test_unknown_item(chain, item, above):
    answer = chain("set_parent", item=item, parent=above)
    assert answer == refused("unknown_item")


def test_create_with_unknown_parent_uses_no_number(chain):
    assert chain("create", title="e", parent=5) == refused("unknown_item")
    assert chain("create", title=" ", parent=9) == refused("bad_value")
    assert chain("create", title="e", parent=None) == {"ok": True, "item": 5}


def test_close_needs_done_parts(chain):
    assert chain("close", item=1) == refused("open_parts")
    close_all(chain)


def test_blocked_comes_before_open_parts(chain):
    chain("block", item=1, blocker=4)
    assert chain("close", item=1) == refused("blocked")
    chain("close", item=1)
    chain("unblock", item=1, blocker=4)
    assert chain("close", item=1) == refused("open_parts")


@pytest.mark.parametrize("do, fields", [
    ("reopen", {"item": 3}),
    ("create", {"title": "e", "parent": 3}),
    ("set_parent", {"item": 4, "parent": 3}),
])
def test_undone_part_opens_everything_above(chain, do, fields):
    close_all(chain)
    assert chain(do, **fields)["ok"]
    assert [state(chain, number) for number in (1, 2, 3)] == ["open"] * 3
    assert journal(chain, 1)[-1] == {
        "field": "state", "from": "done", "to": "open",
        "by": None}


def test_item_above_that_is_doing_stays_doing(chain):
    chain("start", item=1)
    chain("close", item=3)
    chain("close", item=2)
    chain("reopen", item=3)
    assert [state(chain, number) for number in (1, 2)] == ["doing", "open"]


def test_done_part_opens_nothing(chain):
    close_all(chain)
    chain("close", item=4)
    assert chain("set_parent", item=4, parent=3) == OK
    assert state(chain, 1) == "done"


def test_later_command_follows_the_rules(chain, monkeypatch):
    def force(store, command):
        for number, new in command["states"]:
            store.get(number).state = new
        return {}

    monkeypatch.setitem(COMMANDS, "force", force)
    assert chain("force", states=[(1, "done")]) == refused("open_parts")
    close_all(chain)
    assert chain("force", states=[(3, "doing")]) == OK
    assert [state(chain, number) for number in (1, 2)] == ["open"] * 2


def test_closing_over_a_blocker_that_reopens_is_refused(chain, monkeypatch):
    close_all(chain)
    chain("block", item=4, blocker=1)

    def reopen_and_close(store, command):
        store.get(3).state = "open"
        store.get(4).state = "done"
        return {}

    monkeypatch.setitem(COMMANDS, "swap", reopen_and_close)
    assert chain("swap") == refused("blocked")
    assert state(chain, 1) == state(chain, 3) == "done"
