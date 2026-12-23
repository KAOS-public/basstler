import pytest

from helpers import refused, run
from tracker import Tracker


def send(tracker, do, **fields):
    return tracker.handle({"do": do, **fields})


@pytest.fixture
def protected(tracker):
    """Protection is on; ann is a member and gus a guest."""
    send(tracker, "add_user", user="ann")
    send(tracker, "add_user", user="gus")
    send(tracker, "set_role", user="gus", role="guest")
    send(tracker, "protect", on=True)
    return tracker


def test_set_role_answers_with_the_role_until_then(tracker):
    send(tracker, "add_user", user="ann")
    assert send(tracker, "set_role", user=" ann ", role="guest") == {
        "ok": True, "before": "member"}
    assert send(tracker, "set_role", user="ann", role="member") == {
        "ok": True, "before": "guest"}


@pytest.mark.parametrize("user, role, code", [
    ("bob", "guest", "unknown_user"),
    ("bob", "admin", "bad_value"),
    ("ann", "Guest", "bad_value"),
])
def test_set_role_errors(tracker, user, role, code):
    send(tracker, "add_user", user="ann")
    assert send(tracker, "set_role", user=user, role=role) == refused(code)


def test_protection_is_off_at_the_start(tracker):
    assert run(tracker, "start") == {"ok": True}
    assert run(tracker, "close", by="nobody") == {"ok": True}


@pytest.mark.parametrize("command", [
    {"do": "start", "item": 1},
    {"do": "close", "item": 9},
    {"do": "set_priority", "item": 1, "priority": 9},
    {"do": "add_user", "user": "bob"},
    {"do": "set_role", "user": "gus", "role": "member"},
    {"do": "protect", "on": False},
    {"do": "block", "item": 1, "blocker": 1},
])
@pytest.mark.parametrize("by", [{}, {"by": None}, {"by": "gus"},
                                {"by": "bob"}])
def test_only_members_may_change(protected, command, by):
    assert protected.handle({**command, **by}) == refused("not_allowed")


def test_refused_command_changes_nothing(protected):
    run(protected, "start", by="gus")
    assert run(protected, "show")["state"] == "open"
    assert run(protected, "journal")["entries"] == []


def test_member_may_change_and_switch_protection_off(protected):
    assert run(protected, "start", by=" ann ") == {"ok": True}
    assert send(protected, "protect", on=False, by="ann") == {"ok": True}
    assert run(protected, "close") == {"ok": True}


def test_unknown_command_comes_first(protected):
    assert send(protected, "nope") == refused("unknown_command")


@pytest.mark.parametrize("by", ["ann", "gus"])
def test_members_and_guests_may_create(protected, by):
    assert send(protected, "create", title="Oil", by=by) == {
        "ok": True, "item": 2}


@pytest.mark.parametrize("fields", [{}, {"by": "bob"}])
def test_create_needs_a_user(protected, fields):
    answer = send(protected, "create", title="", **fields)
    assert answer == refused("not_allowed")


@pytest.mark.parametrize("command", [
    {"do": "show", "item": 1},
    {"do": "journal", "item": 1},
    {"do": "list"},
    {"do": "search"},
    {"do": "load", "user": "ann"},
])
@pytest.mark.parametrize("by", [{}, {"by": "gus"}, {"by": "bob"}])
def test_everyone_may_read(protected, command, by):
    assert protected.handle({**command, **by})["ok"]


def test_journal_names_who_caused_each_change():
    tracker = Tracker()
    send(tracker, "create", title="Door")
    send(tracker, "add_user", user="gus")
    send(tracker, "set_role", user="gus", role="guest")
    run(tracker, "close")
    send(tracker, "protect", on=True)
    send(tracker, "create", title="Hinge", parent=1, by="gus")
    assert run(tracker, "journal")["entries"] == [
        {"field": "state", "from": "done", "to": "open", "by": "gus"},
        {"field": "state", "from": "open", "to": "done", "by": None},
    ]
