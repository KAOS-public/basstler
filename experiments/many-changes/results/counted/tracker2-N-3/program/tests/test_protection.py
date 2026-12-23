"""Requirement 12: protection."""
import pytest

import commands


@pytest.fixture
def team(run):
    """Item 1, the member ann and the guest gus; protection still off."""
    run("create", title="a")
    run("add_user", user="ann")
    run("add_user", user="gus")
    run("set_role", user="gus", role="guest")
    return run


@pytest.fixture
def guarded(team):
    team("protect", on=True)
    return team


def refused(code):
    return {"ok": False, "error": code}


def test_set_role_answers_with_the_role_until_then(team):
    assert team("set_role", user=" ann ", role="guest") == {
        "ok": True, "before": "member"}
    assert team("set_role", user="ann", role="member") == {
        "ok": True, "before": "guest"}


@pytest.mark.parametrize("user, role, code", [
    ("ann", "admin", "bad_value"),
    ("bob", "admin", "bad_value"),
    ("", "guest", "bad_value"),
    ("bob", "guest", "unknown_user")])
def test_set_role_refusals(team, user, role, code):
    assert team("set_role", user=user, role=role) == refused(code)


def test_protection_is_off_at_the_start_and_can_be_switched(team):
    assert team("start", item=1) == {"ok": True}
    assert team("protect", on=True) == {"ok": True}
    assert team("reopen", item=1) == refused("not_allowed")
    assert team("protect", on=False, by="ann") == {"ok": True}
    assert team("close", item=1) == {"ok": True}


@pytest.mark.parametrize("sender", [
    {}, {"by": "gus"}, {"by": "bob"}, {"by": ""}, {"by": "x" * 13}])
@pytest.mark.parametrize("do, fields", [
    ("start", {"item": 1}),
    ("start", {"item": 9}),
    ("set_priority", {"item": 1, "priority": 9}),
    ("add_user", {"user": "ann"}),
    ("set_role", {"user": "gus", "role": "member"}),
    ("protect", {"on": False})])
def test_only_members_may_change(guarded, sender, do, fields):
    assert guarded(do, **fields, **sender) == refused("not_allowed")


@pytest.mark.parametrize("by", ["ann", " ann "])
def test_member_may_change(guarded, by):
    assert guarded("start", item=1, by=by) == {"ok": True}


def test_guest_may_create(guarded):
    assert guarded("create", title="b", by="gus") == {"ok": True, "item": 2}


@pytest.mark.parametrize("sender", [{}, {"by": "bob"}])
def test_create_needs_a_user(guarded, sender):
    assert guarded("create", title="b", **sender) == refused("not_allowed")


@pytest.mark.parametrize("sender", [{}, {"by": "gus"}])
@pytest.mark.parametrize("do, fields", [
    ("show", {"item": 1}),
    ("list", {}),
    ("search", {}),
    ("journal", {"item": 1}),
    ("load", {"user": "ann"})])
def test_reading_is_not_protected(guarded, sender, do, fields):
    assert guarded(do, **fields, **sender)["ok"]


def test_unknown_command_comes_before_not_allowed(guarded):
    assert guarded("dance") == refused("unknown_command")


def test_later_commands_are_protected(guarded, monkeypatch):
    monkeypatch.setitem(commands.HANDLERS, "later", lambda items, command: {})
    assert guarded("later", by="gus") == refused("not_allowed")
    assert guarded("later", by="ann") == {"ok": True}


@pytest.mark.parametrize("do, fields, code", [
    ("start", {"item": 1, "by": " "}, "bad_value"),
    ("start", {"item": 9, "by": "x" * 13}, "bad_value"),
    ("set_priority", {"item": 1, "priority": 9, "by": "bob"}, "bad_value"),
    ("start", {"item": 9, "by": "bob"}, "unknown_item"),
    ("start", {"item": 1, "by": "bob"}, "unknown_user"),
    ("reopen", {"item": 1, "by": "bob"}, "unknown_user"),
    ("add_user", {"user": "ann", "by": "bob"}, "unknown_user"),
    ("add_user", {"user": "bob", "by": "bob"}, "unknown_user"),
    ("show", {"item": 1, "by": "bob"}, "unknown_user")])
def test_bad_sender_without_protection(team, do, fields, code):
    assert team(do, **fields) == refused(code)
    assert team("show", item=1)["state"] == "open"
    assert team("journal", item=1)["entries"] == []


def test_unknown_sender_comes_before_archived(team):
    team("close", item=1)
    team("archive", item=1)
    assert team("reopen", item=1, by="bob") == refused("unknown_user")


def test_journal_names_the_sender(team):
    team("start", item=1, by=" gus ")
    team("close", item=1)
    assert [entry["by"] for entry in team("journal", item=1)["entries"]] == [
        None, "gus"]


def test_journal_names_the_sender_of_indirect_changes(team):
    team("close", item=1)
    team("create", title="part")
    team("set_parent", item=2, parent=1, by="ann")
    assert [(entry["field"], entry["by"])
            for entry in team("journal", item=1)["entries"]][:1] == [
        ("state", "ann")]
