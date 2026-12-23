import pytest

from test_tracker import journal, refused, run
from tracker import Tracker


NOT_ALLOWED = refused("not_allowed")


@pytest.fixture
def team():
    """Member ann, guest gus, one open item; protection is off."""
    tracker = Tracker()
    run(tracker, "add_user", user="ann")
    run(tracker, "add_user", user="gus")
    run(tracker, "set_role", user="gus", role="guest")
    run(tracker, "create", title="a")
    return tracker


@pytest.fixture
def protected(team):
    run(team, "protect", on=True)
    return team


def test_a_new_user_is_a_member_and_set_role_answers_before(team):
    run(team, "add_user", user="bob")
    assert run(team, "set_role", user=" bob ", role="guest") == {
        "ok": True, "before": "member"}
    assert run(team, "set_role", user="bob", role="guest") == {
        "ok": True, "before": "guest"}
    assert run(team, "set_role", user="bob", role="member") == {
        "ok": True, "before": "guest"}


@pytest.mark.parametrize("user, role, code", [
    ("ann", "admin", "bad_value"), ("ann", "Guest", "bad_value"),
    ("ann", " guest", "bad_value"), ("", "guest", "bad_value"),
    ("nobody", "admin", "bad_value"), ("nobody", "guest", "unknown_user"),
])
def test_set_role_refusals(team, user, role, code):
    assert run(team, "set_role", user=user, role=role) == refused(code)


CHANGING = [
    ("start", {"item": 1}), ("close", {"item": 1}), ("reopen", {"item": 1}),
    ("set_priority", {"item": 1, "priority": 9}),
    ("edit", {"item": 9, "title": ""}),
    ("add_label", {"item": 1, "label": "x"}),
    ("remove_label", {"item": 1, "label": "x"}),
    ("add_user", {"user": "bob"}), ("assign", {"item": 1, "user": "ann"}),
    ("block", {"item": 1, "blocker": 1}),
    ("unblock", {"item": 1, "blocker": 1}),
    ("set_parent", {"item": 1, "parent": None}),
    ("archive", {"item": 1}), ("unarchive", {"item": 1}),
    ("set_estimate", {"item": 1, "hours": 1}),
    ("set_role", {"user": "gus", "role": "member"}),
    ("protect", {"on": False}),
    ("set_limit", {"user": "gus", "limit": 1}),
    ("merge", {"item": 1, "into": 1}),
]


@pytest.mark.parametrize("do, fields", CHANGING)
@pytest.mark.parametrize("by", [{}, {"by": None}, {"by": "gus"},
                                {"by": "nobody"}, {"by": ""}])
def test_only_members_may_change(protected, do, fields, by):
    assert run(protected, do, **fields, **by) == NOT_ALLOWED


@pytest.mark.parametrize("do, fields", CHANGING)
def test_a_member_is_not_refused_as_such(protected, do, fields):
    assert run(protected, do, **fields, by=" ann ") != NOT_ALLOWED


@pytest.mark.parametrize("by", ["ann", "gus"])
def test_members_and_guests_may_create(protected, by):
    assert run(protected, "create", title="b", by=by)["ok"]


@pytest.mark.parametrize("by", [{}, {"by": "nobody"}])
def test_create_still_needs_a_user(protected, by):
    assert run(protected, "create", title="", **by) == NOT_ALLOWED


@pytest.mark.parametrize("do, fields", [
    ("show", {"item": 1}), ("list", {}), ("journal", {"item": 1}),
    ("search", {}), ("load", {"user": "ann"})])
@pytest.mark.parametrize("by", [{}, {"by": "gus"}])
def test_anyone_may_read(protected, do, fields, by):
    assert run(protected, do, **fields, **by)["ok"]


def test_commands_added_later_are_protected(protected):
    protected._commands["later"] = lambda command: {}
    assert run(protected, "later", by="gus") == NOT_ALLOWED
    assert run(protected, "later", by="ann") == {"ok": True}


def test_unknown_command_comes_before_not_allowed(protected):
    assert run(protected, "nope") == refused("unknown_command")


def test_protection_can_be_switched_off(protected):
    assert run(protected, "protect", on=False, by="ann") == {"ok": True}
    assert run(protected, "start", item=1) == {"ok": True}


@pytest.mark.parametrize("do, fields", [
    ("start", {"item": 1}), ("protect", {"on": True}),
    ("set_role", {"user": "ann", "role": "guest"}),
    ("add_user", {"user": "bob"}), ("show", {"item": 1})])
def test_unknown_by_is_refused_and_changes_nothing(team, do, fields):
    assert run(team, do, **fields, by="bob") == refused("unknown_user")
    assert run(team, "start", item=1) == {"ok": True}
    assert run(team, "add_user", user="bob") == {"ok": True}
    assert run(team, "set_role", user="ann", role="member")["before"] == (
        "member")


@pytest.mark.parametrize("do, fields, code", [
    ("edit", {"item": 9, "title": ""}, "bad_value"),
    ("start", {"item": 9}, "unknown_item"),
    ("add_user", {"user": "ann"}, "unknown_user"),
    ("reopen", {"item": 1}, "unknown_user"),
    ("block", {"item": 1, "blocker": 1}, "unknown_user"),
])
def test_place_of_unknown_by_among_errors(team, do, fields, code):
    assert run(team, do, **fields, by="bob") == refused(code)


def test_unknown_by_comes_before_archived(team):
    run(team, "close", item=1)
    run(team, "archive", item=1)
    assert run(team, "start", item=1, by="bob") == refused("unknown_user")


@pytest.mark.parametrize("by", ["", "  ", "x" * 13])
def test_by_is_read_as_a_user_name(team, by):
    assert run(team, "start", item=9, by=by) == refused("bad_value")


def test_journal_notes_who_caused_each_entry(team):
    run(team, "start", item=1, by=" ann ")
    run(team, "set_priority", item=1, priority=1)
    assert [entry["by"] for entry in journal(team)] == [None, "ann"]


def test_journal_notes_by_for_items_changed_indirectly(protected):
    run(protected, "close", item=1, by="ann")
    run(protected, "create", title="part", parent=1, by="gus")
    assert journal(protected)[0] == {
        "field": "state", "from": "done", "to": "open", "by": "gus"}
