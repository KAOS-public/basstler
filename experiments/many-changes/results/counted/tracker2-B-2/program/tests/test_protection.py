"""Roles, protection and the user who gives a command."""

import pytest

from test_items import entry, journal, refused, send  # noqa: F401

OK = {"ok": True}
CHANGING = [
    ("start", {"item": 1}), ("close", {"item": 1}), ("reopen", {"item": 1}),
    ("set_priority", {"item": 1, "priority": 1}),
    ("edit", {"item": 1, "title": "b"}),
    ("add_label", {"item": 1, "label": "x"}),
    ("remove_label", {"item": 1, "label": "x"}),
    ("add_user", {"user": "cat"}), ("assign", {"item": 1, "user": "ann"}),
    ("block", {"item": 1, "blocker": 1}),
    ("unblock", {"item": 1, "blocker": 1}),
    ("set_parent", {"item": 1, "parent": None}),
    ("archive", {"item": 1}), ("unarchive", {"item": 1}),
    ("set_estimate", {"item": 1, "hours": 1}),
    ("set_role", {"user": "ann", "role": "member"}),
    ("protect", {"on": False}),
    ("set_limit", {"user": "ann", "limit": 1}),
    ("bulk", {"items": [1], "change": {"do": "close"}}),
]


@pytest.fixture
def team(send):
    """Item 1, the member ann and the guest gus; protection is off."""
    send("create", title="a")
    send("add_user", user="ann")
    send("add_user", user="gus")
    send("set_role", user="gus", role="guest")
    return send


@pytest.fixture
def guarded(team):
    team("protect", on=True)
    return team


def test_set_role_answers_the_role_before(team):
    assert team("set_role", user=" ann ", role="guest") == {
        "ok": True, "before": "member"}
    assert team("set_role", user="ann", role="guest") == {
        "ok": True, "before": "guest"}


@pytest.mark.parametrize("role", ["admin", "Guest", " guest", "", None, 1])
def test_bad_role_comes_before_unknown_user(team, role):
    assert team("set_role", user="bob", role=role) == refused("bad_value")


def test_set_role_of_unknown_user(team):
    assert team("set_role", user="bob", role="guest") == refused(
        "unknown_user")


@pytest.mark.parametrize("do, fields", CHANGING)
@pytest.mark.parametrize("by", [{}, {"by": None}, {"by": "gus"},
                                {"by": "bob"}, {"by": ""}])
def test_only_members_may_change(guarded, do, fields, by):
    assert guarded(do, **fields, **by) == refused("not_allowed")


@pytest.mark.parametrize("by", ["gus", "ann", " gus "])
def test_guests_may_create(guarded, by):
    assert guarded("create", title="b", by=by) == {"ok": True, "item": 2}


@pytest.mark.parametrize("by", [{}, {"by": "bob"}])
def test_create_needs_a_user(guarded, by):
    assert guarded("create", title="b", **by) == refused("not_allowed")


@pytest.mark.parametrize("do, fields", [
    ("show", {"item": 1}), ("list", {}), ("journal", {"item": 1}),
    ("search", {}), ("load", {"user": None})])
def test_reading_is_open(guarded, do, fields):
    assert guarded(do, **fields)["ok"]
    assert guarded(do, **fields, by="gus")["ok"]


def test_not_allowed_directly_after_unknown_command(guarded):
    assert guarded("delete") == refused("unknown_command")
    assert guarded("edit", item=9, title="") == refused("not_allowed")


def test_switching_off_and_members(guarded):
    assert guarded("edit", item=1, title="b", by=" ann ") == OK
    assert guarded("protect", on=False, by="ann") == OK
    assert guarded("edit", item=1, title="c") == OK


@pytest.mark.parametrize("do, fields, code", [
    ("show", {"item": 1}, "unknown_user"),
    ("show", {"item": 9}, "unknown_item"),
    ("show", {"item": 1, "first": 0}, "bad_value"),
    ("edit", {"item": 1, "title": ""}, "bad_value"),
    ("start", {"item": 9}, "unknown_item"),
    ("reopen", {"item": 1}, "unknown_user"),
    ("add_user", {"user": "ann"}, "unknown_user"),
    ("edit", {"item": 1, "title": "z"}, "unknown_user"),
])
def test_unknown_giver_while_off(team, do, fields, code):
    assert team(do, **fields, by="bob") == refused(code)
    assert team("show", item=1)["title"] == "a"
    assert team("journal", item=1) == journal()


def test_journal_names_the_giver(team):
    team("close", item=1, by="gus")
    team("create", title="part", parent=1, by=" ann ")
    team("start", item=2)
    assert team("journal", item=1) == journal(
        entry("state", "done", "open", "ann"),
        entry("state", "open", "done", "gus"))
    assert team("journal", item=2) == journal(
        entry("state", "open", "doing"))
