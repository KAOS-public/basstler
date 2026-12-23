import pytest

from test_items import refused
from test_watching import do, notices, watch
from tracker import Tracker


@pytest.fixture
def team():
    """Item 1 is ann's and open, item 2 is ann's, done and archived."""
    tracker = Tracker()
    do(tracker, "add_user", user="ann")
    do(tracker, "add_user", user="bob")
    for number, title in enumerate("ab", 1):
        do(tracker, "create", title=title)
        do(tracker, "assign", item=number, user="ann")
        watch(tracker, item=number)
    do(tracker, "close", item=2)
    do(tracker, "archive", item=2)
    return tracker


def remove(tracker, user="ann", **values):
    return do(tracker, "remove_user", user=user, **values)


def assignee(tracker, item):
    return do(tracker, "show", item=item)["assignee"]


def test_removed_user_is_unknown(team):
    assert remove(team, user=" ann ") == {"ok": True}
    assert do(team, "load", user="ann") == refused("unknown_user")
    assert remove(team) == refused("unknown_user")


@pytest.mark.parametrize("user", [None, "", "  ", 1])
def test_bad_name(team, user):
    assert remove(team, user=user) == refused("bad_value")


def test_items_are_assigned_to_nobody_except_archived(team):
    watch(team, item=1, user="bob")
    remove(team, by="bob")
    assert assignee(team, 1) is None
    assert assignee(team, 2) == "ann"
    assert do(team, "journal", item=1, first=1)["entries"] == [
        {"field": "assignee", "from": "ann", "to": None, "by": "bob"}]
    assert notices(team, user="bob") == []


def test_others_are_notified(team):
    watch(team, item=1, user="bob")
    remove(team)
    assert notices(team, user="bob") == [(1, "assignee")]


@pytest.mark.parametrize("new_user_first", [True, False])
def test_unarchived_item_is_not_of_the_old_user(team, new_user_first):
    remove(team)
    if new_user_first:
        do(team, "add_user", user="ann")
    assert do(team, "unarchive", item=2) == {"ok": True}
    assert assignee(team, 2) is None


def test_new_user_has_nothing_of_the_old_one(team):
    do(team, "set_role", user="ann", role="guest")
    do(team, "set_limit", user="ann", limit=0)
    do(team, "edit", item=1, title="x")
    assert notices(team)
    remove(team)
    assert do(team, "add_user", user="ann") == {"ok": True}
    assert notices(team) == []
    assert do(team, "set_role", user="ann", role="member")["before"] == "member"
    assert do(team, "set_limit", user="ann", limit=None)["before"] is None
    do(team, "edit", item=1, title="y")
    do(team, "unarchive", item=2)
    assert notices(team) == []


def test_new_user_keeps_what_is_assigned_to_them(team):
    remove(team)
    do(team, "add_user", user="ann")
    do(team, "unarchive", item=2)
    do(team, "assign", item=2, user="ann")
    do(team, "archive", item=2)
    do(team, "unarchive", item=2)
    assert assignee(team, 2) == "ann"


def test_only_members_remove_while_protected(team):
    do(team, "set_role", user="bob", role="guest")
    do(team, "protect", on=True, by="ann")
    assert remove(team, by="bob") == refused("not_allowed")
    assert remove(team) == refused("not_allowed")
    assert remove(team, by="ann") == {"ok": True}


def test_bulk_does_not_take_it(team):
    change = {"do": "remove_user", "user": "ann"}
    assert do(team, "bulk", items=[1], change=change) == refused("bad_value")
