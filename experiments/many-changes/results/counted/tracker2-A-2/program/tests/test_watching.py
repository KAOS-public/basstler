import pytest

from test_items import refused
from tracker import Tracker


def do(tracker, name, **values):
    return tracker.handle({"do": name, **values})


def watch(tracker, item=1, user="ann", **values):
    return do(tracker, "watch", item=item, user=user, **values)


def notices(tracker, user="ann", **values):
    answer = do(tracker, "inbox", user=user, **values)
    assert answer["ok"]
    return [(notice["item"], notice["field"]) for notice in answer["notices"]]


@pytest.fixture
def team():
    """Items 1 to 3; ann is a member, gus is a guest."""
    tracker = Tracker()
    for title in "abc":
        do(tracker, "create", title=title)
    do(tracker, "add_user", user="ann")
    do(tracker, "add_user", user="gus")
    do(tracker, "set_role", user="gus", role="guest")
    return tracker


def test_answer_of_inbox(team):
    watch(team)
    do(team, "start", item=1)
    assert do(team, "inbox", user=" ann ") == {
        "ok": True, "notices": [{"item": 1, "field": "state"}]}


def test_watching_twice_and_unwatching_twice(team):
    assert watch(team) == {"ok": True}
    assert watch(team, user=" ann ") == {"ok": True}
    do(team, "start", item=1)
    for _ in range(2):
        assert do(team, "unwatch", item=1, user="ann") == {"ok": True}
    do(team, "close", item=1)
    assert notices(team) == [(1, "state")]


def test_only_entries_written_while_watching(team):
    do(team, "start", item=1)
    watch(team)
    do(team, "edit", item=2, title="x")
    assert notices(team) == []


def test_own_commands_give_no_notice(team):
    watch(team)
    watch(team, user="gus")
    do(team, "start", item=1, by=" ann ")
    assert notices(team) == []
    assert notices(team, "gus") == [(1, "state")]


def test_latest_first_and_fields_of_one_item_in_journal_order(team):
    watch(team)
    do(team, "set_priority", item=1, priority=5)
    do(team, "merge", item=1, into=2)
    do(team, "add_label", item=1, label="x")
    assert notices(team) == [(1, "labels"), (1, "state"), (1, "priority")]
    assert notices(team, first=1) == [(1, "labels")]


def test_entries_caused_in_other_items_are_noticed(team):
    do(team, "set_parent", item=1, parent=3)
    do(team, "close", item=1)
    do(team, "close", item=3)
    watch(team, item=3)
    watch(team, item=1)
    do(team, "reopen", item=1)
    assert notices(team) == [(1, "state"), (3, "state")]


def test_bulk_is_one_command_ordered_by_item(team):
    for item in (1, 2, 3):
        watch(team, item=item)
    do(team, "set_priority", item=2, priority=1)
    do(team, "bulk", items=[3, 1], change={"do": "start"})
    assert notices(team) == [(1, "state"), (3, "state"), (2, "priority")]


def test_bulk_with_an_item_twice_keeps_latest_first(team):
    watch(team)
    do(team, "block", item=2, blocker=3)
    do(team, "bulk", items=[1, 2, 1],
       change={"do": "set_parent", "parent": 3})
    do(team, "bulk", items=[1], change={"do": "start"})
    assert notices(team) == [(1, "state"), (1, "parent")]


def test_bulk_watches_many_items(team):
    change = {"do": "watch", "user": "ann"}
    assert do(team, "bulk", items=[1, 2], change=change) == {"ok": True}
    do(team, "start", item=2)
    assert notices(team) == [(2, "state")]


def test_refused_commands_give_no_notice(team):
    watch(team)
    do(team, "bulk", items=[1, 9], change={"do": "start"})
    do(team, "block", item=1, blocker=2)
    do(team, "close", item=1)
    assert notices(team) == [(1, "blocked_by")]


@pytest.mark.parametrize("name", ["watch", "unwatch"])
@pytest.mark.parametrize("item, user, code", [
    (9, "", "bad_value"), (9, None, "bad_value"),
    (9, "eve", "unknown_item"), (1, "eve", "unknown_user"),
])
def test_watching_refused(team, name, item, user, code):
    assert do(team, name, item=item, user=user) == refused(code)


@pytest.mark.parametrize("name", ["watch", "unwatch"])
def test_archived_item_cannot_be_watched(team, name):
    do(team, "close", item=1)
    do(team, "archive", item=1)
    assert do(team, name, item=1, user="ann") == refused("archived")


@pytest.mark.parametrize("values, code", [
    ({}, "bad_value"), ({"user": "eve"}, "unknown_user"),
    ({"user": "ann", "first": 0}, "bad_value"),
])
def test_inbox_refused(team, values, code):
    assert do(team, "inbox", **values) == refused(code)


@pytest.mark.parametrize("name", ["watch", "unwatch"])
def test_guests_may_watch_under_protection(team, name):
    do(team, "protect", on=True)
    command = {"item": 1, "user": "gus"}
    assert do(team, name, by="gus", **command) == {"ok": True}
    assert do(team, name, **command) == refused("not_allowed")
    assert do(team, "inbox", user="gus")["ok"]
