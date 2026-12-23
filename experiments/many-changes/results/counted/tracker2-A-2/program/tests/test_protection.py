import pytest

from test_items import refused
from tracker import DONE, Tracker


@pytest.fixture
def team():
    """Item 1; ann is a member, gus is a guest; protection is off."""
    tracker = Tracker()
    for command in [
            {"do": "create", "title": "a"},
            {"do": "add_user", "user": "ann"},
            {"do": "add_user", "user": "gus"},
            {"do": "set_role", "user": "gus", "role": "guest"}]:
        assert tracker.handle(command)["ok"]
    return tracker


@pytest.fixture
def protected(team):
    assert team.handle({"do": "protect", "on": True}) == {"ok": True}
    return team


def show(tracker):
    return tracker.handle({"do": "show", "item": 1})


def entries(tracker, item=1):
    return tracker.handle({"do": "journal", "item": item})["entries"]


def set_role(tracker, user, role, **values):
    return tracker.handle(
        {"do": "set_role", "user": user, "role": role, **values})


def test_new_user_is_a_member_and_set_role_answers_before(team):
    assert set_role(team, " ann ", "guest") == {"ok": True, "before": "member"}
    assert set_role(team, "ann", "member") == {"ok": True, "before": "guest"}


@pytest.mark.parametrize("user, role, code", [
    ("ann", "admin", "bad_value"), ("ann", None, "bad_value"),
    ("ann", ["guest"], "bad_value"), ("", "guest", "bad_value"),
    ("eve", "admin", "bad_value"), ("eve", "guest", "unknown_user"),
])
def test_set_role_refused(team, user, role, code):
    assert set_role(team, user, role) == refused(code)


@pytest.mark.parametrize("values", [
    {}, {"on": 1}, {"on": 0}, {"on": "true"}, {"on": None},
])
def test_protect_bad_value(team, values):
    assert team.handle({"do": "protect", **values}) == refused("bad_value")


@pytest.mark.parametrize("values", [
    {}, {"by": None}, {"by": "gus"}, {"by": "eve"}, {"by": ""}, {"by": 7},
    {"by": ["ann"]},
])
@pytest.mark.parametrize("command", [
    {"do": "start", "item": 1},
    {"do": "start", "item": 9},
    {"do": "edit", "item": 1, "title": ""},
    {"do": "add_user", "user": "bob"},
    {"do": "set_role", "user": "gus", "role": "member"},
    {"do": "protect", "on": False},
])
def test_change_needs_a_member(protected, command, values):
    before = show(protected)
    answer = protected.handle({**command, **values})
    assert answer == refused("not_allowed")
    assert show(protected) == before


def test_member_may_change(protected):
    command = {"do": "start", "item": 1, "by": " ann "}
    assert protected.handle(command) == {"ok": True}


@pytest.mark.parametrize("user", ["ann", "gus"])
def test_members_and_guests_may_create(protected, user):
    command = {"do": "create", "title": "b", "by": user}
    assert protected.handle(command) == {"ok": True, "item": 2}


@pytest.mark.parametrize("values", [{}, {"by": "eve"}, {"by": 7}])
def test_create_needs_a_user(protected, values):
    command = {"do": "create", "title": "b", **values}
    assert protected.handle(command) == refused("not_allowed")


@pytest.mark.parametrize("command", [
    {"do": "show", "item": 1},
    {"do": "list"},
    {"do": "journal", "item": 1},
    {"do": "search"},
    {"do": "load", "user": "ann"},
])
@pytest.mark.parametrize("values", [{}, {"by": "gus"}, {"by": "eve"}])
def test_anyone_may_read(protected, command, values):
    assert protected.handle({**command, **values})["ok"]


def test_unknown_command_comes_before_not_allowed(protected):
    assert protected.handle({"do": "nope"}) == refused("unknown_command")


def test_protection_can_be_switched_off(protected):
    command = {"do": "protect", "on": False, "by": "ann"}
    assert protected.handle(command) == {"ok": True}
    assert protected.handle({"do": "start", "item": 1}) == {"ok": True}


def test_later_command_is_protected(protected):
    protected._commands["sweep"] = lambda command: {}
    assert protected.handle({"do": "sweep"}) == refused("not_allowed")


def test_refused_later_command_leaves_roles_and_protection(team):
    def rush(command):
        team._set_role({"user": "ann", "role": "guest"})
        team._protect({"on": True})
        team._find(command).state = DONE
        return {}

    team._commands["rush"] = rush
    team.handle({"do": "create", "title": "b"})
    team.handle({"do": "block", "item": 1, "blocker": 2})
    assert team.handle({"do": "rush", "item": 1}) == refused("blocked")
    assert set_role(team, "ann", "member")["before"] == "member"


@pytest.mark.parametrize("values, by", [
    ({}, None), ({"by": None}, None), ({"by": " gus "}, "gus"),
    ({"by": "eve"}, "eve"),
])
def test_journal_names_who_gave_the_command(team, values, by):
    team.handle({"do": "start", "item": 1, **values})
    assert entries(team) == [
        {"field": "state", "from": "open", "to": "doing", "by": by}]


def test_journal_names_who_caused_an_item_to_open(protected):
    protected.handle({"do": "close", "item": 1, "by": "ann"})
    protected.handle(
        {"do": "create", "title": "b", "parent": 1, "by": "gus"})
    assert entries(protected)[0] == {
        "field": "state", "from": "done", "to": "open", "by": "gus"}


@pytest.mark.parametrize("by", ["", " ", 7])
@pytest.mark.parametrize("command", [
    {"do": "start", "item": 9}, {"do": "show", "item": 1},
])
def test_bad_by_is_a_bad_value_without_protection(team, command, by):
    assert team.handle({**command, "by": by}) == refused("bad_value")
