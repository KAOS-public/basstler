import pytest
from test_items import entry, refused
from test_protection import give

from tracker import Tracker


@pytest.fixture
def tracker():
    """Members ann and bob; ann has open item 1 and archived item 2."""
    tracker = Tracker()
    for command in [
            {"do": "add_user", "user": "ann"},
            {"do": "add_user", "user": "bob"},
            *({"do": "create", "title": title} for title in "AB"),
            {"do": "assign", "item": 1, "user": "ann"},
            {"do": "assign", "item": 2, "user": "ann"},
            {"do": "close", "item": 2},
            {"do": "archive", "item": 2}]:
        assert tracker.answer(command)["ok"]
    return tracker


def remove(tracker, user="ann", **fields):
    return give(tracker, "remove_user", user=user, **fields)


def assignee(tracker, number):
    return give(tracker, "show", item=number)["assignee"]


def journal(tracker, number):
    return give(tracker, "journal", item=number)["entries"]


def test_items_are_assigned_to_nobody_except_archived_ones(tracker):
    archived = journal(tracker, 2)
    assert remove(tracker, by="bob") == {"ok": True}
    assert assignee(tracker, 1) is None
    assert journal(tracker, 1)[0] == entry("assignee", "ann", None, "bob")
    assert assignee(tracker, 2) == "ann"
    assert journal(tracker, 2) == archived


@pytest.mark.parametrize("command", [
    {"do": "load", "user": "ann"},
    {"do": "inbox", "user": "ann"},
    {"do": "search", "assignee": "ann"},
    {"do": "assign", "item": 1, "user": "ann"},
    {"do": "remove_user", "user": "ann"},
])
def test_removed_user_is_unknown(tracker, command):
    remove(tracker)
    assert tracker.answer(command) == refused("unknown_user")


def test_new_user_of_the_name_has_nothing_of_the_old_one(tracker):
    give(tracker, "set_role", user="ann", role="guest")
    give(tracker, "set_limit", user="ann", limit=0)
    give(tracker, "watch", item=1, user="ann")
    give(tracker, "watch", item=1, user="bob")
    give(tracker, "edit", item=1, title="C")
    give(tracker, "start", item=1, by="bob")
    remove(tracker)
    assert give(tracker, "add_user", user="ann") == {"ok": True}
    give(tracker, "set_priority", item=1, priority=1)
    assert give(tracker, "inbox", user="ann")["notices"] == []
    assert give(tracker, "set_role", user="ann",
                role="member")["before"] == "member"
    assert give(tracker, "set_limit", user="ann", limit=None)["before"] is None
    assert give(tracker, "search", assignee="ann")["items"] == []


def test_others_keep_watching_and_are_told(tracker):
    give(tracker, "watch", item=1, user="bob")
    remove(tracker)
    assert give(tracker, "inbox", user="bob")["notices"] == [
        {"item": 1, "field": "assignee"}]


@pytest.mark.parametrize("new_user", [False, True])
def test_unarchived_item_does_not_return_to_the_name(tracker, new_user):
    remove(tracker)
    if new_user:
        give(tracker, "add_user", user="ann")
    assert give(tracker, "unarchive", item=2, by="bob") == {"ok": True}
    assert assignee(tracker, 2) is None
    assert entry("assignee", "ann", None, "bob") in journal(tracker, 2)


def test_later_assignment_survives_archiving_again(tracker):
    remove(tracker)
    give(tracker, "add_user", user="ann")
    give(tracker, "unarchive", item=2)
    give(tracker, "assign", item=2, user="ann")
    give(tracker, "archive", item=2)
    give(tracker, "unarchive", item=2)
    assert assignee(tracker, 2) == "ann"


def test_refused_bulk_keeps_the_pending_unassignment(tracker):
    remove(tracker)
    give(tracker, "bulk", items=[2, 9], change={"do": "unarchive"})
    give(tracker, "unarchive", item=2)
    assert assignee(tracker, 2) is None


@pytest.mark.parametrize("user, code", [
    (1, "bad_value"), (None, "bad_value"), ("eve", "unknown_user")])
def test_refusals(tracker, user, code):
    assert remove(tracker, user) == refused(code)


def test_protection(tracker):
    give(tracker, "set_role", user="bob", role="guest", by="ann")
    give(tracker, "protect", on=True, by="ann")
    assert remove(tracker, by="bob") == refused("not_allowed")
    assert remove(tracker, "bob", by="ann") == {"ok": True}


def test_cannot_be_given_in_bulk(tracker):
    change = {"do": "remove_user", "user": "ann"}
    assert give(tracker, "bulk", items=[1],
                change=change) == refused("bad_value")
