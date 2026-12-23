import pytest

from commands import COMMANDS

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def guarded(run):
    """Ann is a member, gus a guest, item 1 exists, protection is on."""
    run("add_user", user="ann")
    run("add_user", user="gus")
    assert run("set_role", user="gus", role="guest") == OK
    run("create", title="a")
    assert run("protect", on=True) == OK
    return run


def journal(run, number=1):
    return run("journal", item=number)["entries"]


@pytest.mark.parametrize("role", ["admin", "Guest", " member", ""])
def test_set_role_refuses_other_roles_before_unknown_user(run, role):
    assert run("set_role", user="nobody", role=role) == refused("bad_value")


def test_set_role_of_an_unknown_user(run):
    assert run("set_role", user="ann", role="guest") == refused("unknown_user")


@pytest.mark.parametrize("by", [{}, {"by": None}, {"by": "gus"},
                                {"by": "zed"}])
@pytest.mark.parametrize("do", sorted(
    set(COMMANDS) - {"create", "show", "list", "search", "journal", "load"}))
def test_only_members_may_change(guarded, do, by):
    # no other field is read before the command is refused
    assert guarded(do, **by) == refused("not_allowed")


def test_later_command_needs_a_member(guarded, monkeypatch):
    monkeypatch.setitem(COMMANDS, "later", lambda store, command: {})
    assert guarded("later", by="gus") == refused("not_allowed")
    assert guarded("later", by="ann") == OK


def test_unknown_command_comes_first(guarded):
    assert guarded("fly") == refused("unknown_command")


@pytest.mark.parametrize("by", ["ann", "gus"])
def test_members_and_guests_may_create(guarded, by):
    assert guarded("create", title="b", by=by) == {"ok": True, "item": 2}


@pytest.mark.parametrize("by", [None, "zed"])
def test_create_needs_a_user(guarded, by):
    answer = guarded("create", title=" ", by=by)
    assert answer == refused("not_allowed")


@pytest.mark.parametrize("do, fields", [
    ("show", {"item": 1}),
    ("list", {}),
    ("search", {}),
    ("journal", {"item": 1}),
    ("load", {"user": "ann"}),
])
def test_reading_is_open(guarded, do, fields):
    assert guarded(do, **fields)["ok"]
    assert guarded(do, by="gus", **fields)["ok"]


def test_protection_can_be_switched_off(guarded):
    assert guarded("protect", on=False, by="ann") == OK
    assert guarded("start", item=1) == OK


def test_a_role_counts_from_the_next_command(guarded):
    assert guarded("set_role", user="ann", role="guest", by="ann") == OK
    assert guarded("start", item=1, by="ann") == refused("not_allowed")


def test_journal_names_the_giver(run):
    run("add_user", user="ann")
    run("create", title="a")
    run("close", item=1)
    run("create", title="b", parent=1, by="ann")
    assert [(entry["to"], entry["by"]) for entry in journal(run)] == [
        ("done", None), ("open", "ann"),
    ]


@pytest.mark.parametrize("do, fields, code", [
    ("set_priority", {"item": 9, "priority": 9}, "bad_value"),
    ("start", {"item": 9}, "unknown_item"),
    ("start", {"item": 1}, "unknown_user"),
    ("reopen", {"item": 1}, "unknown_user"),
    ("add_user", {"user": "ann"}, "unknown_user"),
    ("show", {"item": 1}, "unknown_user"),
])
def test_unknown_giver_in_the_order_of_errors(run, do, fields, code):
    run("add_user", user="ann")
    run("create", title="a")
    assert run(do, by="zed", **fields) == refused(code)


@pytest.mark.parametrize("do, fields", [
    ("create", {"title": "b"}),
    ("add_user", {"user": "zed"}),
    ("protect", {"on": True}),
    ("set_role", {"user": "ann", "role": "guest"}),
    ("start", {"item": 1}),
])
def test_unknown_giver_changes_nothing(run, do, fields):
    run("add_user", user="ann")
    run("create", title="a")
    assert run(do, by="zed", **fields) == refused("unknown_user")
    assert run("show", item=2) == refused("unknown_item")
    assert journal(run) == []
    assert run("add_user", user="zed") == OK
    assert run("start", item=1, by="ann") == OK
