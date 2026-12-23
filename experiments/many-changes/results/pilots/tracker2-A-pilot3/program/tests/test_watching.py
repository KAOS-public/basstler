import pytest
from test_items import refused
from test_protection import give

from tracker import Tracker


@pytest.fixture
def tracker():
    """Member ann, guest gus, member bob and three open items."""
    tracker = Tracker()
    for command in [
            *({"do": "add_user", "user": name}
              for name in ("ann", "gus", "bob")),
            {"do": "set_role", "user": "gus", "role": "guest"},
            *({"do": "create", "title": title} for title in "ABC")]:
        assert tracker.answer(command)["ok"]
    return tracker


def watch(tracker, *items, user="ann"):
    for number in items:
        assert give(tracker, "watch", item=number, user=user) == {"ok": True}


def inbox(tracker, user="ann", **fields):
    return give(tracker, "inbox", user=user, **fields)["notices"]


def notice(item, field="state"):
    return {"item": item, "field": field}


def test_empty_inbox(tracker):
    assert give(tracker, "inbox", user="ann") == {"ok": True, "notices": []}


def test_only_changes_while_watching(tracker):
    give(tracker, "start", item=1)
    watch(tracker, 1)
    give(tracker, "close", item=1)
    assert give(tracker, "unwatch", item=1, user="ann") == {"ok": True}
    give(tracker, "reopen", item=1)
    assert inbox(tracker) == [notice(1)]


def test_twice_changes_nothing(tracker):
    watch(tracker, 1, 1)
    give(tracker, "start", item=1)
    assert inbox(tracker) == [notice(1)]
    for _ in range(2):
        assert give(tracker, "unwatch", item=1, user="ann") == {"ok": True}
    give(tracker, "close", item=1)
    assert inbox(tracker) == [notice(1)]


def test_not_for_the_giver(tracker):
    watch(tracker, 1)
    watch(tracker, 1, user="bob")
    give(tracker, "start", item=1, by="ann")
    assert inbox(tracker) == []
    assert inbox(tracker, "bob") == [notice(1)]


def test_newest_first_and_first(tracker):
    watch(tracker, 1, 2)
    give(tracker, "start", item=1)
    give(tracker, "set_priority", item=2, priority=1)
    assert inbox(tracker) == [notice(2, "priority"), notice(1)]
    assert inbox(tracker, first=1) == [notice(2, "priority")]


def test_one_command_changing_several_items(tracker):
    watch(tracker, 3, 1, 2)
    give(tracker, "block", item=3, blocker=1)
    give(tracker, "merge", item=1, into=2)
    assert inbox(tracker)[:2] == [notice(1), notice(3, "blocked_by")]


def test_bulk_is_one_command(tracker):
    watch(tracker, 1, 2, 3)
    give(tracker, "bulk", items=[3, 1, 2], change={"do": "close"})
    assert inbox(tracker) == [notice(1), notice(2), notice(3)]


def test_refused_bulk_leaves_no_notice_and_no_watching(tracker):
    watch(tracker, 1)
    give(tracker, "bulk", items=[1, 9], change={"do": "close"})
    give(tracker, "bulk", items=[2, 9],
         change={"do": "watch", "user": "ann"})
    give(tracker, "close", item=2)
    assert inbox(tracker) == []


def test_reopening_of_a_whole_is_noticed(tracker):
    give(tracker, "close", item=1)
    watch(tracker, 1)
    give(tracker, "create", title="D", parent=1)
    assert inbox(tracker) == [notice(1)]


@pytest.mark.parametrize("do", ["watch", "unwatch"])
@pytest.mark.parametrize("item, user, code", [
    (9, 1, "bad_value"), (9, None, "bad_value"),
    (9, "eve", "unknown_item"), (1, "eve", "unknown_user")])
def test_refusals(tracker, do, item, user, code):
    assert give(tracker, do, item=item, user=user) == refused(code)


@pytest.mark.parametrize("do", ["watch", "unwatch"])
def test_archived_item(tracker, do):
    give(tracker, "close", item=1)
    give(tracker, "archive", item=1)
    assert give(tracker, do, item=1, user="ann") == refused("archived")


@pytest.mark.parametrize("user, code", [
    (1, "bad_value"), (None, "bad_value"), ("eve", "unknown_user")])
def test_inbox_refusals(tracker, user, code):
    assert give(tracker, "inbox", user=user) == refused(code)


@pytest.mark.parametrize("do", ["watch", "unwatch"])
def test_protection(tracker, do):
    give(tracker, "protect", on=True, by="ann")
    command = {"item": 1, "user": "ann"}
    assert give(tracker, do, **command) == refused("not_allowed")
    assert give(tracker, do, **command, by="gus") == {"ok": True}
    assert give(tracker, "inbox", user="ann")["ok"]
