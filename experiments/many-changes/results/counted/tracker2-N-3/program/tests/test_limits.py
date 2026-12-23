"""Requirement 13: limits on work."""
import pytest

import commands

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def ann(run):
    """Ann has the items 1 and 2; item 3 belongs to nobody."""
    run("add_user", user="ann")
    for title in "abc":
        run("create", title=title)
    run("assign", item=1, user="ann")
    run("assign", item=2, user="ann")
    return run


def state(run, number):
    return run("show", item=number)["state"]


def limit(run, value, user="ann"):
    return run("set_limit", user=user, limit=value)


def test_answers_with_the_limit_until_then(ann):
    assert limit(ann, 2) == {"ok": True, "before": None}
    assert limit(ann, 0.0, user=" ann ") == {"ok": True, "before": 2}
    assert limit(ann, None) == {"ok": True, "before": 0}
    assert limit(ann, 1) == {"ok": True, "before": None}


@pytest.mark.parametrize("value", [-1, 1.5, float("inf"), float("nan")])
def test_bad_limit_comes_before_unknown_user(ann, value):
    assert limit(ann, value, user="bob") == refused("bad_value")


def test_bad_name_and_unknown_user(ann):
    assert limit(ann, 1, user=" ") == refused("bad_value")
    assert limit(ann, 1, user="bob") == refused("unknown_user")


def test_refused_command_keeps_the_limit(ann):
    limit(ann, 1)
    answer = ann("set_limit", user="ann", limit=5, by="bob")
    assert answer == refused("unknown_user")
    assert limit(ann, None) == {"ok": True, "before": 1}


def test_protection(ann):
    ann("protect", on=True)
    assert limit(ann, 1) == refused("not_allowed")
    assert ann("set_limit", user="ann", limit=1, by="ann")["ok"]


def test_start_up_to_the_limit(ann):
    limit(ann, 1)
    assert ann("start", item=1) == OK
    assert ann("start", item=2) == refused("too_much_work")
    assert state(ann, 2) == "open"
    assert ann("journal", item=2)["entries"][0]["field"] == "assignee"
    assert ann("start", item=3) == OK


def test_done_items_free_the_place(ann):
    limit(ann, 1)
    ann("start", item=1)
    ann("close", item=1)
    assert ann("start", item=2) == OK


def test_assigning_a_doing_item(ann):
    limit(ann, 1)
    ann("start", item=1)
    ann("start", item=3)
    assert ann("assign", item=3, user="ann") == refused("too_much_work")
    assert ann("show", item=3)["assignee"] is None
    assert ann("assign", item=2, user="ann") == OK


def test_lower_limit_changes_no_item_and_allows_what_does_not_raise(ann):
    ann("start", item=1)
    ann("start", item=2)
    limit(ann, 0)
    assert [state(ann, 1), state(ann, 2)] == ["doing", "doing"]
    assert ann("assign", item=1, user="ann") == OK
    assert ann("edit", item=1, title="z") == OK
    assert ann("close", item=1) == OK
    assert ann("reopen", item=1) == OK
    assert ann("start", item=1) == refused("too_much_work")


def test_earlier_errors_come_first(ann):
    limit(ann, 0)
    ann("block", item=1, blocker=2)
    assert ann("close", item=1) == refused("blocked")
    assert ann("start", item=1) == refused("too_much_work")
    ann("close", item=2)
    ann("archive", item=2)
    assert ann("start", item=2) == refused("archived")


@pytest.fixture
def made_up(monkeypatch):
    """Add a command that changes items in a way no real one does."""
    def add(change):
        def handler(items, command):
            change(items)
            return {}

        monkeypatch.setitem(commands.HANDLERS, "made_up", handler)

    return add


def test_swapping_without_raising_is_allowed(ann, made_up):
    ann("start", item=1)
    limit(ann, 0)

    def swap(items):
        items.peek(1).state, items.peek(2).state = "open", "doing"

    made_up(swap)
    assert ann("made_up") == OK


def test_open_parts_comes_first(ann, made_up):
    limit(ann, 0)
    ann("set_parent", item=3, parent=1)

    def close_and_start(items):
        items.peek(1).state, items.peek(2).state = "done", "doing"

    made_up(close_and_start)
    assert ann("made_up") == refused("open_parts")
