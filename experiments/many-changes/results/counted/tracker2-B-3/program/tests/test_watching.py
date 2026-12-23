import pytest

from tracker import Tracker


@pytest.fixture
def send():
    """A tracker with items 1 and 2 and the users ann and bob."""
    tracker = Tracker()

    def send_command(do, **fields):
        return tracker.answer({"do": do, **fields})

    for title in ["a", "b"]:
        send_command("create", title=title)
    for user in ["ann", "bob"]:
        send_command("add_user", user=user)
    return send_command


def notices(send, user="ann", **fields):
    answer = send("inbox", user=user, **fields)
    assert answer["ok"]
    return [(notice["item"], notice["field"]) for notice in answer["notices"]]


def watch_both(send):
    for number in (1, 2):
        assert send("watch", item=number, user="ann") == {"ok": True}


def test_notice_form_and_only_while_watching(send):
    send("start", item=1)
    send("watch", item=1, user=" ann ")
    send("close", item=1)
    send("unwatch", item=1, user="ann")
    send("reopen", item=1)
    assert send("inbox", user="ann") == {
        "ok": True, "notices": [{"item": 1, "field": "state"}]
    }
    assert notices(send, "bob") == []


def test_twice_changes_nothing(send):
    for _ in range(2):
        assert send("watch", item=1, user="ann") == {"ok": True}
    send("start", item=1)
    assert notices(send) == [(1, "state")]
    for _ in range(2):
        assert send("unwatch", item=1, user="ann") == {"ok": True}
    send("close", item=1)
    assert notices(send) == [(1, "state")]


def test_own_commands_give_no_notice(send):
    send("watch", item=1, user="ann")
    send("start", item=1, by=" ann ")
    send("close", item=1, by="bob")
    assert notices(send) == [(1, "state")]


def test_newest_first_then_item_then_field(send):
    watch_both(send)
    send("set_priority", item=1, priority=5)
    send("merge", item=2, into=1)
    send("add_label", item=2, label="x")
    send("bulk", items=[2, 1], change={"do": "set_estimate", "hours": 1})
    assert notices(send) == [
        (1, "estimate"), (2, "estimate"), (2, "labels"), (2, "state"), (1, "priority")
    ]
    assert notices(send, first=2) == [(1, "estimate"), (2, "estimate")]


def test_reopening_by_create_gives_notice(send):
    send("close", item=1)
    send("watch", item=1, user="ann")
    send("create", title="c", parent=1)
    assert notices(send) == [(1, "state")]


def test_refused_bulk_neither_watches_nor_notifies(send):
    change = {"do": "watch", "user": "ann"}
    assert send("bulk", items=[1, 9], change=change)["error"] == "unknown_item"
    send("start", item=1)
    assert notices(send) == []
    assert send("bulk", items=[1, 2], change=change) == {"ok": True}
    send("close", item=2)
    assert notices(send) == [(2, "state")]


def test_archived_items_are_left_out_and_refused(send):
    watch_both(send)
    send("close", item=1)
    send("start", item=2)
    send("archive", item=1)
    assert notices(send, first=1) == [(2, "state")]
    for do in ("watch", "unwatch"):
        assert send(do, item=1, user="ann")["error"] == "archived"
    send("unarchive", item=1)
    assert notices(send) == [(1, "archived"), (1, "archived"), (2, "state"), (1, "state")]


@pytest.mark.parametrize(
    "do, fields, code",
    [
        ("watch", {"item": 9, "user": "no"}, "unknown_item"),
        ("watch", {"item": 1, "user": "no"}, "unknown_user"),
        ("unwatch", {"item": 1, "user": None}, "unknown_user"),
        ("watch", {"item": 1, "user": "ann", "by": "no"}, "unknown_user"),
        ("inbox", {"user": None}, "unknown_user"),
        ("inbox", {"user": "no", "first": 0}, "bad_value"),
    ],
)
def test_refusals(send, do, fields, code):
    assert send(do, **fields) == {"ok": False, "error": code}
    send("start", item=1)
    assert notices(send) == []


def test_guests_may_watch_and_unwatch(send):
    send("set_role", user="ann", role="guest")
    send("protect", on=True, by="bob")
    for do in ("watch", "unwatch"):
        assert send(do, item=1, user="ann", by="ann") == {"ok": True}
        assert send(do, item=1, user="ann")["error"] == "not_allowed"
    change = {"do": "watch", "user": "ann"}
    assert send("bulk", items=[1], change=change, by="ann")["error"] == "not_allowed"
    assert notices(send) == []
