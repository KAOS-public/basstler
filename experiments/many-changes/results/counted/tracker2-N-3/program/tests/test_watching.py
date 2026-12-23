"""Requirement 19: watching."""
import pytest

OK = {"ok": True}


@pytest.fixture
def world(run):
    """Items 1 and 2, and the users ann and bob."""
    run("create", title="a")
    run("create", title="b")
    run("add_user", user="ann")
    run("add_user", user="bob")
    return run


def refused(code, **fields):
    return {"ok": False, "error": code, **fields}


def notices(run, user="ann", **fields):
    answer = run("inbox", user=user, **fields)
    assert answer["ok"]
    return [(notice["item"], notice["field"]) for notice in answer["notices"]]


def test_notice_has_item_and_field(world):
    assert world("watch", item=1, user="ann") == OK
    world("start", item=1)
    assert world("inbox", user=" ann ") == {
        "ok": True, "notices": [{"item": 1, "field": "state"}]}


def test_only_entries_written_while_watching(world):
    world("start", item=1)
    world("watch", item=1, user="ann")
    world("set_priority", item=1, priority=5)
    world("set_priority", item=2, priority=5)
    assert world("unwatch", item=1, user="ann") == OK
    world("close", item=1)
    assert notices(world) == [(1, "priority")]
    assert notices(world, "bob") == []


def test_watching_twice_changes_nothing(world):
    assert world("unwatch", item=1, user="ann") == OK
    world("watch", item=1, user="ann")
    assert world("watch", item=1, user="ann") == OK
    world("start", item=1)
    assert notices(world) == [(1, "state")]
    world("unwatch", item=1, user="ann")
    world("close", item=1)
    assert notices(world) == [(1, "state")]
    assert len(world("journal", item=1)["entries"]) == 2


def test_own_commands_give_no_notice(world):
    world("watch", item=1, user="ann")
    world("watch", item=1, user="bob")
    world("start", item=1, by=" ann ")
    assert notices(world) == []
    assert notices(world, "bob") == [(1, "state")]


def test_last_command_first_then_item_and_field(world):
    world("watch", item=1, user="ann")
    world("watch", item=2, user="ann")
    world("set_priority", item=1, priority=1)
    world("bulk", items=[2, 1], change={"do": "start"})
    world("merge", item=2, into=1)
    world("add_label", item=2, label="x")
    assert notices(world) == [
        (2, "labels"), (2, "state"), (1, "state"), (2, "state"),
        (1, "priority")]
    assert notices(world, first=2) == [(2, "labels"), (2, "state")]


def test_one_command_orders_items_by_number(world):
    world("create", title="c")
    world("block", item=1, blocker=3)
    for number in (1, 2, 3):
        world("watch", item=number, user="ann")
    world("merge", item=3, into=2)
    assert notices(world) == [(1, "blocked_by"), (3, "state")]


def test_changes_the_command_does_not_name(world):
    world("set_parent", item=2, parent=1)
    world("close", item=2)
    world("close", item=1)
    world("watch", item=1, user="ann")
    world("reopen", item=2)
    assert notices(world) == [(1, "state")]


def test_refused_commands_give_no_notice_and_watch_nothing(world):
    world("close", item=2)
    change = {"do": "watch", "user": "ann"}
    assert world("bulk", items=[1, 9], change=change) == refused(
        "unknown_item", item=9)
    world("start", item=1)
    assert notices(world) == []


def test_watch_in_bulk(world):
    change = {"do": "watch", "user": "ann"}
    assert world("bulk", items=[2, 1], change=change) == OK
    world("bulk", items=[2, 1], change={"do": "start"})
    assert notices(world) == [(1, "state"), (2, "state")]


def test_archived_items_are_left_out(world):
    world("watch", item=1, user="ann")
    world("close", item=1)
    world("archive", item=1)
    assert notices(world) == []
    assert world("watch", item=1, user="bob") == refused("archived")
    assert world("unwatch", item=1, user="ann") == refused("archived")
    world("unarchive", item=1)
    assert notices(world) == [(1, "archived"), (1, "archived"), (1, "state")]


@pytest.mark.parametrize("do", ["watch", "unwatch"])
@pytest.mark.parametrize("item, user, code", [
    (9, " ", "bad_value"),
    (9, "eve", "unknown_item"),
    (1, "eve", "unknown_user")])
def test_watch_refusals(world, do, item, user, code):
    assert world(do, item=item, user=user) == refused(code)


@pytest.mark.parametrize("fields, code", [
    ({"user": ""}, "bad_value"),
    ({"user": "eve"}, "unknown_user"),
    ({"user": "ann", "first": 0}, "bad_value"),
    ({"user": "ann", "by": "eve"}, "unknown_user")])
def test_inbox_refusals(world, fields, code):
    assert world("inbox", **fields) == refused(code)


@pytest.mark.parametrize("do", ["watch", "unwatch"])
def test_protection(world, do):
    world("set_role", user="bob", role="guest")
    world("protect", on=True, by="ann")
    assert world(do, item=1, user="bob", by="bob") == OK
    assert world(do, item=1, user="bob") == refused("not_allowed")
    assert world("inbox", user="bob") == {"ok": True, "notices": []}
