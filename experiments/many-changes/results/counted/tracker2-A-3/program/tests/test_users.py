import pytest

from test_items import OK, journal, entry, refused, send  # noqa: F401


def assignee(send, number=1):
    return send("show", item=number)["assignee"]


def test_assign_and_unassign(send):
    send("create", title="Paint the door")
    assert assignee(send) is None
    assert send("add_user", user="ann") == OK
    assert send("assign", item=1, user="ann") == OK
    assert assignee(send) == "ann"
    assert send("list")["items"][0]["assignee"] == "ann"
    assert send("assign", item=1, user=None) == OK
    assert assignee(send) is None


def test_assignments_are_in_the_journal_only_when_they_change(send):
    send("create", title="Paint the door")
    send("add_user", user="ann")
    send("add_user", user="bob")
    send("assign", item=1, user=None)
    for user in ["ann", "ann", "bob", None]:
        send("assign", item=1, user=user)
    assert journal(send) == [
        entry("assignee", "bob", None),
        entry("assignee", "ann", "bob"),
        entry("assignee", None, "ann"),
    ]


def test_assign_works_in_every_state(send):
    send("create", title="Paint the door")
    send("add_user", user="ann")
    send("close", item=1)
    assert send("assign", item=1, user="ann") == OK


def test_names_are_trimmed_and_keep_their_case(send):
    send("create", title="Paint the door")
    assert send("add_user", user="  ann\t") == OK
    assert send("add_user", user="ann") == refused("exists")
    assert send("add_user", user="Ann") == OK
    assert send("assign", item=1, user=" ann ") == OK
    assert assignee(send) == "ann"


def test_unknown_user_changes_nothing(send):
    send("create", title="Paint the door")
    send("add_user", user="ann")
    send("assign", item=1, user="ann")
    assert send("assign", item=1, user="bob") == refused("unknown_user")
    assert assignee(send) == "ann"


@pytest.mark.parametrize("name", ["", " \t ", 1, True, ["ann"]])
def test_bad_names_come_first(send, name):
    assert send("add_user", user=name) == refused("bad_value")
    assert send("assign", item=9, user=name) == refused("bad_value")


def test_add_user_refuses_null(send):
    assert send("add_user", user=None) == refused("bad_value")


@pytest.mark.parametrize("user", ["bob", None])
def test_unknown_item_comes_before_unknown_user(send, user):
    assert send("assign", item=9, user=user) == refused("unknown_item")
