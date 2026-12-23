import pytest

from tracker import Tracker

OK = {"ok": True}


@pytest.fixture
def tracker():
    tracker = Tracker()
    for user in ("ann", "bob"):
        run(tracker, "add_user", user=user)
    for title in ("a", "b", "c"):
        run(tracker, "create", title=title)
    return tracker


def run(tracker, do, **fields):
    return tracker.handle({"do": do, **fields})


def inbox(tracker, user="ann", **fields):
    return run(tracker, "inbox", user=user, **fields)["notices"]


def notice(item, field):
    return {"item": item, "field": field}


def test_entries_written_while_watching_are_noticed(tracker):
    run(tracker, "start", item=1)
    assert run(tracker, "watch", item=1, user=" ann ") == OK
    run(tracker, "close", item=1)
    run(tracker, "set_priority", item=1, priority=5)
    run(tracker, "start", item=2)
    assert run(tracker, "unwatch", item=1, user="ann") == OK
    run(tracker, "reopen", item=1)
    assert inbox(tracker) == [notice(1, "priority"), notice(1, "state")]
    assert inbox(tracker, first=1) == [notice(1, "priority")]
    assert inbox(tracker, "bob") == []


def test_twice_changes_nothing(tracker):
    for _ in range(2):
        assert run(tracker, "watch", item=1, user="ann") == OK
    run(tracker, "start", item=1)
    assert inbox(tracker) == [notice(1, "state")]
    for _ in range(2):
        assert run(tracker, "unwatch", item=1, user="ann") == OK
    run(tracker, "close", item=1)
    assert inbox(tracker) == [notice(1, "state")]


def test_own_commands_are_not_noticed(tracker):
    run(tracker, "watch", item=1, user="ann")
    run(tracker, "watch", item=1, user="bob")
    run(tracker, "start", item=1, by=" ann ")
    assert inbox(tracker) == []
    assert inbox(tracker, "bob") == [notice(1, "state")]


def test_several_items_stand_by_number_newest_command_first(tracker):
    for item in (3, 1, 2):
        run(tracker, "watch", item=item, user="ann")
    run(tracker, "set_priority", item=2, priority=1)
    run(tracker, "bulk", items=[3, 1], change={"do": "start"})
    assert inbox(tracker) == [
        notice(1, "state"), notice(3, "state"), notice(2, "priority")]


def test_indirect_changes_are_noticed(tracker):
    run(tracker, "close", item=1)
    run(tracker, "watch", item=1, user="ann")
    run(tracker, "create", title="part", parent=1)
    assert inbox(tracker) == [notice(1, "state")]


def test_bulk_can_watch_and_a_refused_one_watches_nothing(tracker):
    change = {"do": "watch", "user": "ann"}
    assert run(tracker, "bulk", items=[1, 9], change=change)["item"] == 9
    run(tracker, "start", item=1)
    assert inbox(tracker) == []
    assert run(tracker, "bulk", items=[2], change=change) == OK
    run(tracker, "start", item=2)
    assert inbox(tracker) == [notice(2, "state")]


@pytest.mark.parametrize("do", ["watch", "unwatch"])
@pytest.mark.parametrize("fields, error", [
    ({"item": 9, "user": " "}, "bad_value"),
    ({"item": 9, "user": "eve"}, "unknown_item"),
    ({"item": 1, "user": "eve"}, "unknown_user"),
    ({"item": 1, "user": "ann", "by": "eve"}, "unknown_user"),
    ({"item": 3, "user": "ann"}, "archived"),
])
def test_refusals(tracker, do, fields, error):
    run(tracker, "close", item=3)
    run(tracker, "archive", item=3)
    assert run(tracker, do, **fields) == {"ok": False, "error": error}


@pytest.mark.parametrize("fields, error", [
    ({"user": "eve", "first": 0}, "bad_value"),
    ({"user": " "}, "bad_value"),
    ({"user": "eve"}, "unknown_user"),
    ({"user": "ann", "by": "eve"}, "unknown_user"),
])
def test_inbox_refusals(tracker, fields, error):
    assert run(tracker, "inbox", **fields) == {"ok": False, "error": error}


def test_notices_of_archived_items_stay(tracker):
    run(tracker, "watch", item=1, user="ann")
    run(tracker, "close", item=1)
    run(tracker, "archive", item=1)
    assert inbox(tracker) == [notice(1, "archived"), notice(1, "state")]


def test_protection(tracker):
    run(tracker, "set_role", user="bob", role="guest")
    run(tracker, "protect", on=True, by="ann")
    for do in ("watch", "unwatch"):
        assert run(tracker, do, item=1, user="bob", by="bob") == OK
        assert run(tracker, do, item=1, user="bob")["error"] == "not_allowed"
    assert inbox(tracker) == []
