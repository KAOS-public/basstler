import pytest

from test_items import OK, refused, send  # noqa: F401


@pytest.fixture
def watched(send):
    """Three items and the users ann and bob; ann watches all the items."""
    for user in ["ann", "bob"]:
        send("add_user", user=user)
    for number in (1, 2, 3):
        send("create", title=f"Task {number}")
        send("watch", item=number, user="ann")
    return send


def inbox(send, user="ann", **fields):
    return send("inbox", user=user, **fields)["notices"]


def notice(item, field):
    return {"item": item, "field": field}


def test_each_entry_gives_a_notice_last_command_first(watched):
    watched("start", item=2)
    watched("set_priority", item=1, priority=5)
    assert inbox(watched) == [notice(1, "priority"), notice(2, "state")]
    assert inbox(watched, first=1) == [notice(1, "priority")]
    assert inbox(watched, "bob") == []


def test_watching_twice_and_unwatching_twice(watched):
    assert watched("watch", item=1, user=" ann ") == OK
    watched("start", item=1)
    assert inbox(watched) == [notice(1, "state")]
    for _ in range(2):
        assert watched("unwatch", item=1, user="ann") == OK
    watched("close", item=1)
    assert inbox(watched) == [notice(1, "state")]


def test_nothing_from_before_watching(watched):
    watched("start", item=1)
    watched("watch", item=1, user="bob")
    assert inbox(watched, "bob") == []


def test_no_notice_of_own_commands(watched):
    watched("watch", item=1, user="bob")
    watched("start", item=1, by=" ann ")
    assert inbox(watched) == []
    assert inbox(watched, "bob") == [notice(1, "state")]


def test_several_items_go_by_number(watched):
    watched("block", item=3, blocker=2)
    watched("add_label", item=2, label="x")
    before = inbox(watched)
    watched("merge", item=2, into=1)
    assert inbox(watched) == [
        notice(1, "labels"), notice(2, "state"), notice(3, "blocked_by"),
    ] + before


def test_reopened_wholes_are_noticed(watched):
    watched("close", item=1)
    watched("set_parent", item=2, parent=1, by="bob")
    assert inbox(watched) == [
        notice(1, "state"), notice(2, "parent"), notice(1, "state")]


def test_bulk_is_one_command(watched):
    watched("start", item=2)
    change = {"do": "close"}
    assert watched("bulk", items=[3, 1], change=change) == OK
    assert inbox(watched) == [
        notice(1, "state"), notice(3, "state"), notice(2, "state")]


def test_bulk_keeps_later_entries_of_an_item_first(watched):
    watched("set_parent", item=2, parent=1)
    watched("close", item=2)
    watched("close", item=1)
    before = inbox(watched)
    watched("bulk", items=[2, 2], change={"do": "set_estimate", "hours": 1})
    watched("bulk", items=[2], change={"do": "reopen"}, by="bob")
    assert inbox(watched) == [
        notice(1, "state"), notice(2, "state"), notice(2, "estimate"),
    ] + before


def test_refused_bulk_gives_no_notice(watched):
    change = {"do": "start"}
    assert not watched("bulk", items=[1, 9], change=change)["ok"]
    watched("start", item=2)
    assert inbox(watched) == [notice(2, "state")]


def test_bulk_can_watch(watched):
    change = {"do": "watch", "user": "bob"}
    assert watched("bulk", items=[1, 2], change=change) == OK
    watched("start", item=2)
    assert inbox(watched, "bob") == [notice(2, "state")]


def test_archiving_is_noticed_and_notices_stay(watched):
    watched("close", item=1)
    watched("archive", item=1)
    assert inbox(watched) == [notice(1, "archived"), notice(1, "state")]


@pytest.mark.parametrize("do", ["watch", "unwatch"])
def test_refusals(watched, do):
    assert watched(do, item=9, user=None) == refused("bad_value")
    assert watched(do, item=9, user="eve") == refused("unknown_item")
    watched("close", item=1)
    watched("archive", item=1)
    assert watched(do, item=1, user="eve") == refused("unknown_user")
    assert watched(do, item=1, user="ann") == refused("archived")


def test_inbox_refusals(watched):
    assert watched("inbox", user=" ") == refused("bad_value")
    assert watched("inbox", user="eve") == refused("unknown_user")
    assert watched("inbox", user="eve", first=0) == refused("bad_value")


def test_protection(watched):
    watched("add_user", user="gil")
    watched("set_role", user="gil", role="guest")
    watched("protect", on=True, by="ann")
    for do in ["watch", "unwatch"]:
        assert watched(do, item=1, user="gil", by="gil") == OK
        assert watched(do, item=1, user="gil") == refused("not_allowed")
    assert watched("inbox", user="ann")["ok"]
