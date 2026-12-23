import pytest

from test_items import refused

OK = {"ok": True}


@pytest.fixture
def watched(send):
    """A program with two users and three items, all watched by ann."""
    send("add_user", user="ann")
    send("add_user", user="bob")
    for number, title in enumerate("ABC", start=1):
        send("create", title=title)
        send("watch", item=number, user="ann")
    return send


def notice(item, field="state"):
    return {"item": item, "field": field}


def inbox(send, user="ann", **fields):
    return send("inbox", user=user, **fields)["notices"]


def test_the_last_command_comes_first(watched):
    watched("start", item=2)
    watched("set_priority", item=1, priority=5, by="bob")
    assert inbox(watched) == [notice(1, "priority"), notice(2)]
    assert inbox(watched, "bob") == []


def test_only_what_happens_while_watching_is_told(watched):
    watched("start", item=1)
    assert watched("watch", item=1, user="bob") == OK
    watched("close", item=1)
    assert watched("unwatch", item=1, user="bob") == OK
    watched("reopen", item=1)
    assert inbox(watched, "bob") == [notice(1)]
    assert len(inbox(watched)) == 3


def test_twice_changes_nothing(watched):
    assert watched("watch", item=1, user=" ann ") == OK
    watched("start", item=1)
    assert inbox(watched) == [notice(1)]
    assert watched("unwatch", item=1, user="ann") == OK
    assert watched("unwatch", item=1, user="ann") == OK
    watched("close", item=1)
    assert inbox(watched) == [notice(1)]


def test_the_giver_is_not_told(watched):
    watched("start", item=1, by=" ann ")
    assert inbox(watched) == []


def test_several_items_and_fields_of_one_command(watched):
    watched("add_label", item=3, label="x")
    watched("block", item=2, blocker=3)
    watched("merge", item=3, into=1)
    assert inbox(watched)[:4] == [
        notice(1, "labels"),
        notice(2, "blocked_by"),
        notice(3),
        notice(2, "blocked_by"),
    ]


def test_a_bulk_is_one_command_in_the_order_of_the_items(watched):
    watched("bulk", items=[3, 1, 2], change={"do": "start"})
    assert inbox(watched) == [notice(1), notice(2), notice(3)]
    assert inbox(watched, first=2) == [notice(1), notice(2)]


def test_a_refused_bulk_tells_nothing(watched):
    answer = watched("bulk", items=[1, 9], change={"do": "start"})
    assert answer == {**refused("unknown_item"), "item": 9}
    assert inbox(watched) == []


def test_bulk_can_watch(watched):
    change = {"do": "watch", "user": "bob"}
    assert watched("bulk", items=[1, 2], change=change) == OK
    watched("start", item=2)
    assert inbox(watched, "bob") == [notice(2)]


def test_entries_caused_by_reopening_are_told(watched):
    watched("set_parent", item=2, parent=1, by="ann")
    watched("close", item=2, by="ann")
    watched("close", item=1, by="ann")
    watched("reopen", item=2, by="bob")
    assert inbox(watched) == [notice(1), notice(2)]


@pytest.mark.parametrize("do", ["watch", "unwatch"])
@pytest.mark.parametrize(
    "fields, error",
    [
        ({"item": 9}, "bad_value"),
        ({"item": 9, "user": "eve"}, "unknown_item"),
        ({"item": 1, "user": "eve"}, "unknown_user"),
    ],
)
def test_watching_refuses(watched, do, fields, error):
    assert watched(do, **fields) == refused(error)


@pytest.mark.parametrize("do", ["watch", "unwatch"])
def test_an_archived_item_keeps_its_watchers(watched, do):
    watched("close", item=1)
    watched("archive", item=1)
    user = "bob" if do == "watch" else "ann"
    assert watched(do, item=1, user=user) == refused("archived")
    watched("unarchive", item=1)
    assert inbox(watched)[:2] == [notice(1, "archived"), notice(1, "archived")]
    assert inbox(watched, "bob") == []


@pytest.mark.parametrize(
    "fields, error", [({}, "bad_value"), ({"user": "eve"}, "unknown_user")]
)
def test_inbox_refuses(send, fields, error):
    assert send("inbox", **fields) == refused(error)


def test_guests_may_watch_and_everyone_may_read_the_inbox(watched):
    watched("set_role", user="bob", role="guest")
    watched("protect", on=True)
    assert watched("watch", item=1, user="bob", by="bob") == OK
    assert watched("unwatch", item=1, user="bob", by="bob") == OK
    assert watched("watch", item=1, user="bob") == refused("not_allowed")
    assert inbox(watched, "bob") == []
