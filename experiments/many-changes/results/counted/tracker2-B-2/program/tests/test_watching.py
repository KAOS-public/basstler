"""Watching items and the notices in the inbox."""

import pytest

from test_items import refused, send  # noqa: F401

OK = {"ok": True}


def notices(send, user="ann", **fields):
    answer = send("inbox", user=user, **fields)
    assert answer["ok"]
    return [(n["item"], n["field"]) for n in answer["notices"]]


@pytest.fixture
def team(send):
    """Items 1 and 2, the members ann and bo."""
    send("create", title="a")
    send("create", title="b")
    send("add_user", user="ann")
    send("add_user", user="bo")
    return send


def test_notice_form(team):
    assert team("watch", item=1, user="ann") == OK
    team("start", item=1)
    assert team("inbox", user=" ann ") == {
        "ok": True, "notices": [{"item": 1, "field": "state"}]}
    assert notices(team, "bo") == []


def test_only_while_watching_and_twice_changes_nothing(team):
    team("start", item=1)
    assert team("watch", item=1, user="ann") == OK
    assert team("watch", item=1, user=" ann") == OK
    team("close", item=1)
    assert team("unwatch", item=1, user="ann") == OK
    assert team("unwatch", item=1, user="ann") == OK
    team("reopen", item=1)
    assert notices(team) == [(1, "state")]


def test_not_for_own_commands(team):
    team("watch", item=1, user="ann")
    team("watch", item=1, user="bo")
    team("start", item=1, by=" ann ")
    assert notices(team) == []
    assert notices(team, "bo") == [(1, "state")]


def test_latest_first_then_item_and_field(team):
    team("watch", item=1, user="ann")
    team("watch", item=2, user="ann")
    team("set_priority", item=2, priority=5)
    team("add_label", item=2, label="x")
    assert team("merge", item=2, into=1) == OK
    merged = [(1, "labels"), (2, "state")]
    older = [(2, "labels"), (2, "priority")]
    assert notices(team) == merged + older
    assert notices(team, first=1) == merged[:1]


def test_bulk_stands_by_item_number(team):
    change = {"do": "watch", "user": "ann"}
    assert team("bulk", items=[2, 1], change=change) == OK
    team("bulk", items=[2, 1], change={"do": "start"})
    assert notices(team) == [(1, "state"), (2, "state")]


@pytest.mark.parametrize("do, start", [("watch", False), ("unwatch", True)])
def test_refused_bulk_keeps_the_watches(team, do, start):
    if start:
        team("watch", item=1, user="ann")
    change = {"do": do, "user": "ann"}
    assert team("bulk", items=[1, 9], change=change) == {
        **refused("unknown_item"), "item": 9}
    team("start", item=1)
    assert notices(team) == ([(1, "state")] if start else [])


def test_reopened_whole_and_archiving(team):
    team("close", item=1)
    team("watch", item=1, user="ann")
    team("create", title="part", parent=1)
    team("close", item=3)
    team("close", item=1)
    team("archive", item=1)
    assert notices(team) == [(1, "archived"), (1, "state"), (1, "state")]


@pytest.mark.parametrize("do", ["watch", "unwatch"])
def test_errors(team, do):
    assert team(do, item=9, user="no") == refused("unknown_item")
    assert team(do, item=1, user="no") == refused("unknown_user")
    assert team(do, item=1, user="ann", by="no") == refused("unknown_user")
    team("close", item=1)
    team("archive", item=1)
    assert team(do, item=1, user="no") == refused("unknown_user")
    assert team(do, item=1, user="ann") == refused("archived")


def test_inbox_errors(team):
    assert team("inbox", user="no") == refused("unknown_user")
    assert team("inbox", user="no", first=0) == refused("bad_value")


def test_protection(team):
    team("set_role", user="bo", role="guest")
    team("protect", on=True)
    for do in ("watch", "unwatch"):
        assert team(do, item=1, user="ann", by="bo") == OK
        assert team(do, item=1, user="ann") == refused("not_allowed")
    change = {"do": "watch", "user": "bo"}
    assert team("bulk", items=[1], change=change, by="bo") == refused(
        "not_allowed")
    assert notices(team) == []
