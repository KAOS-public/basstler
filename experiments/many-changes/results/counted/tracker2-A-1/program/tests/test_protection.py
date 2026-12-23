import pytest

from test_items import change, refused
from tracker import Tracker

OK = {"ok": True}


@pytest.fixture
def protected(send):
    """A protected program with a member, a guest and two items."""
    send("add_user", user="ann")
    send("add_user", user="gus")
    send("set_role", user="gus", role="guest")
    send("create", title="A")
    send("create", title="B")
    send("add_sprint", sprint="may", capacity=1)
    send("protect", on=True)
    return send


def test_a_new_user_is_a_member_and_set_role_answers_with_the_role_before(send):
    send("add_user", user="ann")
    guest = send("set_role", user=" ann ", role="guest")
    assert guest == {"ok": True, "before": "member"}
    member = send("set_role", user="ann", role="member")
    assert member == {"ok": True, "before": "guest"}


@pytest.mark.parametrize(
    "fields, error",
    [
        ({"user": "ann"}, "bad_value"),
        ({"user": "ann", "role": "admin"}, "bad_value"),
        ({"user": "ann", "role": None}, "bad_value"),
        ({"role": "guest"}, "bad_value"),
        ({"user": "eve", "role": "admin"}, "bad_value"),
        ({"user": "eve", "role": "guest"}, "unknown_user"),
    ],
)
def test_set_role_refuses(send, fields, error):
    send("add_user", user="ann")
    assert send("set_role", **fields) == refused(error)


@pytest.mark.parametrize("fields", [{}, {"on": 1}, {"on": "true"}, {"on": None}])
def test_protect_needs_true_or_false(send, fields):
    assert send("protect", **fields) == refused("bad_value")


def test_protection_is_off_at_the_start_and_can_be_switched_off(protected):
    assert protected("start", item=1) == refused("not_allowed")
    assert protected("protect", on=False, by="ann") == OK
    assert protected("start", item=1) == OK


@pytest.mark.parametrize(
    "fields",
    [{}, {"by": None}, {"by": ""}, {"by": 7}, {"by": []}, {"by": "eve"}, {"by": "gus"}],
)
def test_only_members_may_change(protected, fields):
    assert protected("start", item=1, **fields) == refused("not_allowed")
    assert protected("show", item=1)["state"] == "open"


@pytest.mark.parametrize(
    "do",
    [
        "start", "close", "reopen", "set_priority", "edit", "add_label",
        "remove_label", "add_user", "assign", "block", "unblock", "set_parent",
        "archive", "unarchive", "set_estimate", "set_role", "protect",
        "set_limit", "merge", "bulk", "add_sprint", "plan",
    ],
)
def test_not_allowed_comes_before_all_other_errors(protected, do):
    assert protected(do, item=9, by="gus") == refused("not_allowed")


def test_unknown_command_comes_before_not_allowed(protected):
    assert protected("dance") == refused("unknown_command")


@pytest.mark.parametrize(
    "do, fields",
    [
        ("show", {"item": 1}),
        ("list", {}),
        ("search", {}),
        ("journal", {"item": 1}),
        ("load", {"user": "ann"}),
        ("sprint", {"sprint": "may"}),
    ],
)
@pytest.mark.parametrize("giver", [{}, {"by": "gus"}, {"by": "eve"}])
def test_everyone_may_read(protected, do, fields, giver):
    assert protected(do, **fields, **giver)["ok"]


@pytest.mark.parametrize("name", ["ann", " gus "])
def test_members_and_guests_may_create(protected, name):
    assert protected("create", title="C", by=name) == {"ok": True, "item": 3}


@pytest.mark.parametrize("fields", [{}, {"by": "eve"}])
def test_create_needs_a_known_user(protected, fields):
    assert protected("create", title="C", **fields) == refused("not_allowed")


def test_a_member_made_guest_loses_the_right_to_change(protected):
    assert protected("set_role", user="ann", role="guest", by="ann")["ok"]
    assert protected("protect", on=False, by="ann") == refused("not_allowed")


def test_the_journal_names_who_caused_each_change(send):
    send("create", title="A")
    send("create", title="B", by="ann")
    send("start", item=1, by=" ann ")
    send("close", item=1)
    send("set_parent", item=2, parent=1, by="bob")
    assert send("journal", item=1)["entries"] == [
        change("state", "done", "open", "bob"),
        change("state", "doing", "done"),
        change("state", "open", "doing", "ann"),
    ]
    assert send("journal", item=2)["entries"] == [change("parent", None, 1, "bob")]


@pytest.mark.parametrize("name", ["", "  ", 7])
def test_a_by_that_is_no_name_is_a_bad_value(send, name):
    assert send("create", title="A", by=name) == refused("bad_value")


def test_commands_added_later_are_protected():
    tracker = Tracker()
    tracker._commands["later"] = lambda command: {}
    tracker.execute({"do": "protect", "on": True})
    assert tracker.execute({"do": "later"}) == refused("not_allowed")
