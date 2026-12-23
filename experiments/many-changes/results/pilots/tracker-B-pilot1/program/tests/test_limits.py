import pytest

from commands import COMMANDS

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def busy(run):
    """Ann has items 1 and 2 in doing; item 3 is open and theirs."""
    run("add_user", user="ann")
    for number in (1, 2, 3):
        run("create", title="t")
        run("assign", item=number, user="ann")
    run("start", item=1)
    run("start", item=2)
    return run


def state(run, number):
    return run("show", item=number)["state"]


@pytest.mark.parametrize("limit", [0, 2, 2.0, 100, None])
def test_set_limit_accepts(busy, limit):
    assert busy("set_limit", user="ann", limit=limit) == OK
    assert [state(busy, number) for number in (1, 2)] == ["doing", "doing"]


@pytest.mark.parametrize("limit", [-1, 2.5, float("nan"), float("inf")])
def test_set_limit_refuses_bad_value_before_unknown_user(run, limit):
    assert run("set_limit", user="zed", limit=limit) == refused("bad_value")


def test_set_limit_of_an_unknown_user(run):
    assert run("set_limit", user="zed", limit=1) == refused("unknown_user")


@pytest.mark.parametrize("limit", [0, 1, 2])
def test_start_over_the_limit(busy, limit):
    busy("set_limit", user="ann", limit=limit)
    assert busy("start", item=3) == refused("too_much_work")
    assert state(busy, 3) == "open"
    assert len(busy("journal", item=3)["entries"]) == 1


def test_start_up_to_the_limit(busy):
    busy("set_limit", user="ann", limit=3)
    assert busy("start", item=3) == OK


def test_null_takes_the_limit_away(busy):
    busy("set_limit", user="ann", limit=0)
    busy("set_limit", user="ann", limit=None)
    assert busy("start", item=3) == OK


def test_closing_makes_room(busy):
    busy("set_limit", user="ann", limit=2)
    busy("close", item=1)
    assert busy("start", item=3) == OK


def test_assigning_a_doing_item(busy):
    busy("add_user", user="bob")
    busy("set_limit", user="bob", limit=1)
    assert busy("assign", item=1, user="bob") == OK
    assert busy("assign", item=2, user="bob") == refused("too_much_work")
    assert busy("show", item=2)["assignee"] == "ann"
    assert busy("assign", item=3, user="bob") == OK


def test_what_does_not_raise_the_number_is_accepted(busy):
    busy("set_limit", user="ann", limit=0)
    assert busy("assign", item=1, user="ann") == OK
    assert busy("edit", item=1, title="u") == OK
    assert busy("assign", item=1, user=None) == OK
    assert busy("close", item=2) == OK


def test_earlier_errors_come_first(busy):
    busy("set_limit", user="ann", limit=0)
    assert busy("start", item=1) == refused("wrong_state")
    busy("create", title="blocker")
    busy("block", item=3, blocker=4)
    assert busy("start", item=3) == refused("blocked")
    assert busy("start", item=3, by="zed") == refused("unknown_user")


def test_unknown_giver_leaves_the_limit(busy):
    assert busy("set_limit", user="ann", limit=0, by="zed") == refused(
        "unknown_user")
    assert busy("start", item=3) == OK


def test_later_command_is_limited(busy, monkeypatch):
    def later(store, command):
        store.get(3).state = "doing"
        return {}

    monkeypatch.setitem(COMMANDS, "later", later)
    busy("set_limit", user="ann", limit=2)
    assert busy("later") == refused("too_much_work")
    assert state(busy, 3) == "open"
