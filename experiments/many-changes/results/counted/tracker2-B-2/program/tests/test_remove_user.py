import pytest

from test_items import refused, send  # noqa: F401

OK = {"ok": True}


@pytest.fixture
def one(send):
    """A program with item 1, assigned to the user ann."""
    send("create", title="a")
    send("add_user", user="ann")
    send("assign", item=1, user="ann")
    return send


def assignee(send, item=1):
    return send("show", item=item)["assignee"]


def archive(send):
    send("close", item=1)
    send("archive", item=1)


def test_remove_user_answers_only_ok_and_the_user_is_gone(one):
    assert one("remove_user", user=" ann ") == OK
    assert one("load", user="ann") == refused("unknown_user")
    assert one("remove_user", user="ann") == refused("unknown_user")


def test_unknown_user_or_by(one):
    assert one("remove_user", user="Ann") == refused("unknown_user")
    assert one("remove_user", user="ann", by="bob") == refused("unknown_user")
    assert assignee(one) == "ann"


@pytest.mark.parametrize("command", [None, "start", "close"])
def test_items_of_every_state_are_assigned_to_nobody(one, command):
    if command:
        one(command, item=1)
    one("remove_user", user="ann")
    assert assignee(one) is None


def test_the_change_is_journaled_and_told_to_watchers(one):
    one("add_user", user="bob")
    one("watch", item=1, user="bob")
    one("remove_user", user="ann", by="ann")
    assert one("journal", item=1)["entries"][0] == {
        "field": "assignee", "from": "ann", "to": None, "by": "ann"
    }
    assert one("inbox", user="bob")["notices"] == [
        {"item": 1, "field": "assignee"}
    ]


def test_a_new_user_of_the_name_has_nothing_of_the_old_one(one):
    one("set_role", user="ann", role="guest")
    one("set_limit", user="ann", limit=0)
    one("watch", item=1, user="ann")
    one("edit", item=1, title="b")
    one("remove_user", user="ann")
    assert one("add_user", user="ann") == OK
    assert one("inbox", user="ann")["notices"] == []
    one("edit", item=1, title="c")
    assert one("inbox", user="ann")["notices"] == []
    assert one("set_role", user="ann", role="member")["before"] == "member"
    assert one("set_limit", user="ann", limit=None)["before"] is None
    assert one("load", user="ann")["count"] == 0


def test_archived_items_stay_as_they_are(one):
    archive(one)
    before = one("journal", item=1)
    one("remove_user", user="ann")
    assert assignee(one) == "ann"
    assert one("journal", item=1) == before


@pytest.mark.parametrize("added_again", [False, True])
def test_unarchiving_does_not_bring_the_removed_user_back(one, added_again):
    archive(one)
    one("remove_user", user="ann")
    if added_again:
        one("add_user", user="ann")
    one("unarchive", item=1)
    assert assignee(one) is None
    fields = [e["field"] for e in one("journal", item=1)["entries"][:2]]
    assert fields == ["archived", "assignee"]


def test_a_new_users_archived_item_keeps_them(one):
    one("remove_user", user="ann")
    one("add_user", user="ann")
    one("assign", item=1, user="ann")
    archive(one)
    one("unarchive", item=1)
    assert assignee(one) == "ann"


def test_a_refused_bulk_unarchive_forgets_nothing(one):
    archive(one)
    one("remove_user", user="ann")
    one("add_user", user="ann")
    one("create", title="b")
    answer = one("bulk", items=[1, 2], change={"do": "unarchive"})
    assert answer == {**refused("wrong_state"), "item": 2}
    assert assignee(one) == "ann"
    one("unarchive", item=1)
    assert assignee(one) is None


def test_protection_needs_a_member(one):
    one("add_user", user="bob")
    one("set_role", user="bob", role="guest")
    one("protect", on=True, by="ann")
    for by in (None, "bob", "zed"):
        assert one("remove_user", user="ann", by=by) == refused("not_allowed")
    assert one("remove_user", user="bob", by="ann") == OK


def test_it_cannot_be_given_by_bulk(one):
    answer = one("bulk", items=[], change={"do": "remove_user"})
    assert answer == refused("bad_value")
