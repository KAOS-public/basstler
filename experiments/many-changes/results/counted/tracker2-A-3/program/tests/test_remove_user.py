import pytest

from test_items import OK, entry, journal, refused, send  # noqa: F401


@pytest.fixture
def ann(send):
    """A tracker with the user ann, who has the item 1."""
    send("add_user", user="ann")
    send("create", title="Paint the door")
    send("assign", item=1, user="ann")
    return send


def assignee(send, number=1):
    return send("show", item=number)["assignee"]


def inbox(send, user):
    return send("inbox", user=user)["notices"]


@pytest.mark.parametrize("command", [None, "start", "close"])
def test_items_are_assigned_to_nobody_in_every_state(ann, command):
    if command:
        ann(command, item=1)
    state = ann("show", item=1)["state"]
    assert ann("remove_user", user=" ann ") == OK
    assert assignee(ann) is None
    assert ann("show", item=1)["state"] == state
    assert journal(ann)[0] == entry("assignee", "ann", None)


def test_items_of_others_stay_assigned(ann):
    ann("add_user", user="bob")
    ann("create", title="Paint the wall")
    ann("assign", item=2, user="bob")
    ann("remove_user", user="ann")
    assert assignee(ann, 2) == "bob"


def test_archived_items_stay_as_they_are(ann):
    ann("close", item=1)
    ann("archive", item=1)
    before = ann("show", item=1), journal(ann)
    assert ann("remove_user", user="ann") == OK
    assert (ann("show", item=1), journal(ann)) == before


def test_the_user_is_unknown_afterwards(ann):
    ann("remove_user", user="ann")
    unknown = refused("unknown_user")
    assert ann("remove_user", user="ann") == unknown
    assert ann("assign", item=1, user="ann") == unknown
    assert ann("inbox", user="ann") == unknown


def test_a_new_user_of_that_name_has_nothing_of_the_old_one(ann):
    ann("set_role", user="ann", role="guest")
    ann("set_limit", user="ann", limit=0)
    ann("watch", user="ann", item=1)
    ann("edit", item=1, title="Paint the gate")
    assert inbox(ann, "ann")
    ann("remove_user", user="ann")
    assert ann("add_user", user="ann") == OK
    assert inbox(ann, "ann") == []
    assert assignee(ann) is None
    ann("edit", item=1, title="Paint the fence")
    assert inbox(ann, "ann") == []  # no longer watched
    assert ann("set_role", user="ann", role="member")["before"] == "member"
    assert ann("set_limit", user="ann", limit=None)["before"] is None


def test_other_watchers_hear_of_it(ann):
    ann("add_user", user="bob")
    ann("watch", user="bob", item=1)
    ann("remove_user", user="ann")
    assert inbox(ann, "bob") == [{"item": 1, "field": "assignee"}]


@pytest.mark.parametrize("name", ["", " \t ", 1, None, ["ann"]])
def test_bad_names(send, name):
    assert send("remove_user", user=name) == refused("bad_value")


@pytest.mark.parametrize("by", [None, "gus", "nobody"])
def test_only_members_remove_users_while_protected(ann, by):
    ann("add_user", user="gus")
    ann("set_role", user="gus", role="guest")
    ann("protect", on=True, by="ann")
    assert ann("remove_user", user="ann", by=by) == refused("not_allowed")
    assert assignee(ann) == "ann"


def test_members_can_remove_themselves(ann):
    ann("protect", on=True)
    assert ann("remove_user", user="ann", by="ann") == OK
    assert journal(ann)[0] == entry("assignee", "ann", None, by="ann")
    assert ann("create", title="Paint", by="ann") == refused("not_allowed")


def test_bulk_does_not_take_it(ann):
    change = {"do": "remove_user", "user": "ann"}
    assert ann("bulk", items=[1], change=change) == refused("bad_value")
