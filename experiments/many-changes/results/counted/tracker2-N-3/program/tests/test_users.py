"""Requirement 6: users."""
import pytest

from commands import execute
from items import Items


@pytest.fixture
def run():
    items = Items()
    run = lambda do, **fields: execute(items, {"do": do, **fields})
    run("create", title="a")
    run("add_user", user="ann")
    return run


def refused(code):
    return {"ok": False, "error": code}


def assignee(run):
    return run("show", item=1)["assignee"]


def test_add_user(run):
    assert run("add_user", user="bob") == {"ok": True}


@pytest.mark.parametrize("name", ["ann", " \tann\n"])
def test_name_in_use_is_refused(run, name):
    assert run("add_user", user=name) == refused("exists")


def test_case_of_a_user_name_matters(run):
    assert run("assign", item=1, user="Ann") == refused("unknown_user")
    assert run("add_user", user="Ann") == {"ok": True}


@pytest.mark.parametrize("name", ["", "  \t", "x" * 13])
def test_bad_user_name(run, name):
    assert run("add_user", user=name) == refused("bad_value")
    assert run("assign", item=9, user=name) == refused("bad_value")


def test_longest_name_is_counted_without_white_space(run):
    assert run("add_user", user=f" {'x' * 12} ") == {"ok": True}
    assert run("assign", item=1, user="x" * 12) == {"ok": True}


def test_assign_and_unassign(run):
    assert assignee(run) is None
    assert run("assign", item=1, user=" ann ") == {"ok": True}
    assert assignee(run) == "ann"
    assert run("assign", item=1, user=None) == {"ok": True}
    assert assignee(run) is None


def test_unknown_user_changes_nothing(run):
    run("assign", item=1, user="ann")
    assert run("assign", item=1, user="bob") == refused("unknown_user")
    assert assignee(run) == "ann"


@pytest.mark.parametrize("user", ["ann", "bob", None])
def test_unknown_item_comes_before_unknown_user(run, user):
    assert run("assign", item=9, user=user) == refused("unknown_item")


def test_assigning_is_journalled_only_when_the_value_changes(run):
    run("assign", item=1, user=None)
    run("assign", item=1, user="ann")
    run("assign", item=1, user="ann")
    assert run("journal", item=1)["entries"] == [
        {"field": "assignee", "from": None, "to": "ann", "by": None}]


def test_list_does_not_show_the_assignee(run):
    run("assign", item=1, user="ann")
    assert "assignee" not in run("list")["items"][0]
