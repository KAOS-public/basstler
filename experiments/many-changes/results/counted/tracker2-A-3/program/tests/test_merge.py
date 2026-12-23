import pytest

from test_items import OK, entry, journal, refused, send  # noqa: F401


def create(send, count):
    for number in range(1, count + 1):
        send("create", title=f"Task {number}")


def show(send, number):
    return send("show", item=number)


def everything(send, count):
    return [(show(send, number), journal(send, number))
            for number in range(1, count + 1)]


def merge(send, item=1, into=2):
    return send("merge", item=item, into=into)


@pytest.mark.parametrize("start", [[], [1], [2], [1, 2]])
def test_item_becomes_done_and_the_other_keeps_its_state(send, start):
    create(send, 2)
    for number in start:
        send("start", item=number)
    before = show(send, 2)
    assert merge(send) == OK
    assert show(send, 1)["state"] == "done"
    assert show(send, 2) == before


def test_labels_are_added(send):
    create(send, 2)
    for item, label in [(1, "c"), (1, "a"), (2, "b"), (2, "c")]:
        send("add_label", item=item, label=label)
    merge(send)
    assert show(send, 2)["labels"] == ["a", "b", "c"]
    assert show(send, 1)["labels"] == ["a", "c"]


def test_parts_move_over_done_ones_too(send):
    create(send, 5)
    for part in (3, 4):
        send("set_parent", item=part, parent=1)
    send("set_parent", item=5, parent=2)
    send("close", item=4)
    assert merge(send) == OK
    assert [show(send, n)["parent"] for n in (3, 4, 5)] == [2, 2, 2]
    assert send("close", item=2) == refused("open_parts")


def test_waiting_items_wait_for_the_other(send):
    create(send, 5)
    send("block", item=3, blocker=1)
    send("block", item=4, blocker=1)
    send("block", item=4, blocker=2)
    send("block", item=5, blocker=1)
    assert merge(send) == OK
    assert [show(send, n)["blocked_by"] for n in (3, 4, 5)] == [[2]] * 3
    assert send("close", item=3) == refused("blocked")


def test_done_waiting_item_waits_for_the_other(send):
    create(send, 3)
    send("block", item=3, blocker=1)
    send("close", item=1)
    send("close", item=3)
    send("reopen", item=1)
    assert merge(send) == OK
    assert show(send, 3)["blocked_by"] == [2]
    assert show(send, 3)["state"] == "done"


def test_blockers_are_dropped(send):
    create(send, 3)
    send("block", item=1, blocker=2)
    send("block", item=1, blocker=3)
    assert merge(send) == OK
    assert show(send, 1)["blocked_by"] == []
    assert show(send, 2)["blocked_by"] == []


def test_journal_has_each_changed_field(send):
    create(send, 3)
    send("block", item=1, blocker=3)
    merge(send)
    assert journal(send, 1)[:2] == [
        entry("blocked_by", [3], []), entry("state", "open", "done")]


@pytest.mark.parametrize("item, into", [(1, 1), (9, 9)])
def test_same_item_twice(send, item, into):
    create(send, 1)
    assert merge(send, item, into) == refused("bad_value")


@pytest.mark.parametrize("item, into", [(1, 9), (9, 1)])
def test_unknown_item(send, item, into):
    create(send, 1)
    assert merge(send, item, into) == refused("unknown_item")


@pytest.mark.parametrize("done", [1, 2])
def test_neither_may_be_done(send, done):
    create(send, 2)
    send("close", item=done)
    before = everything(send, 2)
    assert merge(send) == refused("wrong_state")
    assert everything(send, 2) == before


@pytest.mark.parametrize("relation, links", [
    ("block", [(2, 1)]),
    ("block", [(2, 3), (3, 1)]),
    ("set_parent", [(2, 1)]),
    ("set_parent", [(2, 3), (3, 1)]),
])
def test_cycle_changes_nothing(send, relation, links):
    create(send, 4)
    key = "blocker" if relation == "block" else "parent"
    for item, other in links:
        send(relation, item=item, **{key: other})
    send("add_label", item=1, label="x")
    send("set_parent", item=4, parent=1)
    before = everything(send, 4)
    assert merge(send) == refused("cycle")
    assert everything(send, 4) == before


@pytest.mark.parametrize("relation, key", [
    ("block", "blocker"), ("set_parent", "parent")])
def test_the_other_direction_is_no_cycle(send, relation, key):
    create(send, 3)
    send(relation, item=1, **{key: 3})
    send(relation, item=3, **{key: 2})
    assert merge(send) == OK


@pytest.mark.parametrize("archived", [1, 2])
def test_archived_item_cannot_be_named(send, archived):
    create(send, 2)
    send("close", item=archived)
    send("archive", item=archived)
    assert merge(send) == refused("archived")


def test_archived_part_cannot_be_moved(send):
    create(send, 3)
    send("set_parent", item=3, parent=1)
    send("close", item=3)
    send("archive", item=3)
    before = everything(send, 3)
    assert merge(send) == refused("archived")
    assert everything(send, 3) == before


def test_archived_waiting_item_cannot_be_changed(send):
    create(send, 3)
    send("block", item=3, blocker=1)
    send("close", item=1)
    send("close", item=3)
    send("archive", item=3)
    send("reopen", item=1)
    before = everything(send, 3)
    assert merge(send) == refused("archived")
    assert everything(send, 3) == before
