import pytest

from helpers import refused, run


def send(tracker, do, **fields):
    return tracker.handle({"do": do, **fields})


def notices(tracker, user="ann", **fields):
    return send(tracker, "inbox", user=user, **fields)["notices"]


def notice(item, field):
    return {"item": item, "field": field}


@pytest.fixture
def watched(tracker):
    """Items 1 and 2, watched by ann; bob is a user too."""
    send(tracker, "create", title="Oil hinge")
    send(tracker, "add_user", user="ann")
    send(tracker, "add_user", user="bob")
    for number in (2, 1):
        run(tracker, "watch", number, user="ann")
    return tracker


def test_notices_are_newest_first_and_shortened_by_first(watched):
    run(watched, "start")
    run(watched, "set_priority", 2, priority=1, by="bob")
    assert notices(watched) == [notice(2, "priority"), notice(1, "state")]
    assert notices(watched, first=1) == [notice(2, "priority")]
    assert notices(watched, "bob") == []


def test_own_commands_give_no_notice(watched):
    run(watched, "start", by=" ann ")
    assert notices(watched) == []


def test_twice_is_once_and_unwatch_stops(watched):
    assert run(watched, "watch", user=" ann ") == {"ok": True}
    run(watched, "start")
    assert run(watched, "unwatch", user="ann") == {"ok": True}
    assert run(watched, "unwatch", user="ann") == {"ok": True}
    run(watched, "close")
    assert notices(watched) == [notice(1, "state")]


def test_earlier_entries_give_no_notice(watched):
    run(watched, "start")
    run(watched, "watch", user="bob")
    assert notices(watched, "bob") == []


def test_watching_writes_no_journal(watched):
    assert run(watched, "journal")["entries"] == []


def test_several_items_stand_by_number(watched):
    send(watched, "bulk", items=[2, 1],
         change={"do": "set_priority", "priority": 5})
    assert notices(watched) == [notice(1, "priority"), notice(2, "priority")]


def test_changes_that_follow_from_a_command_give_notices(watched):
    run(watched, "close")
    run(watched, "set_parent", 2, parent=1)
    assert notices(watched)[:2] == [notice(1, "state"), notice(2, "parent")]


def test_archived_items_are_left_out(watched):
    run(watched, "close")
    run(watched, "archive")
    assert notices(watched) == []
    run(watched, "unarchive")
    assert notices(watched) == [
        notice(1, "archived"), notice(1, "archived"), notice(1, "state")]


@pytest.mark.parametrize("do", ["watch", "unwatch"])
def test_errors(watched, do):
    assert run(watched, do, 9, user="eve") == refused("unknown_item")
    assert run(watched, do, user="eve") == refused("unknown_user")
    run(watched, "close")
    run(watched, "archive")
    assert run(watched, do, user="eve") == refused("unknown_user")
    assert run(watched, do, user="ann") == refused("archived")


def test_inbox_errors(tracker):
    assert send(tracker, "inbox", user="eve") == refused("unknown_user")
    answer = send(tracker, "inbox", user="eve", first=0)
    assert answer == refused("bad_value")


def test_guests_may_watch_and_unwatch(watched):
    send(watched, "set_role", user="bob", role="guest")
    send(watched, "protect", on=True)
    for do in ("watch", "unwatch"):
        assert run(watched, do, user="bob", by="bob") == {"ok": True}
        assert run(watched, do, user="bob") == refused("not_allowed")


def test_refused_bulk_watches_nothing(watched):
    answer = send(watched, "bulk", items=[1, 9],
                  change={"do": "watch", "user": "bob"})
    assert answer == {**refused("unknown_item"), "item": 9}
    run(watched, "start")
    assert notices(watched, "bob") == []
