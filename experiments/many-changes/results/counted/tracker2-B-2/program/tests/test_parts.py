"""Items that are parts of other items."""

import pytest

from test_blocking import OK
from test_items import entry, journal, refused, send  # noqa: F401


def was(parent):
    return {"ok": True, "before": parent}


@pytest.fixture
def chain(send):
    """Item 3 is a part of 2, which is a part of 1; item 4 stands alone."""
    send("create", title="a")
    send("create", title="b", parent=1)
    send("create", title="c", parent=2)
    send("create", title="d")
    return send


@pytest.fixture
def closed(chain):
    """The same items, all done."""
    for item in (3, 2, 1, 4):
        assert chain("close", item=item) == OK
    return chain


def states(send):
    return [entry["state"] for entry in send("list")["items"]]


def parent(send, item):
    return send("show", item=item)["parent"]


def test_set_parent_answers_before_and_sets_the_field(chain):
    assert parent(chain, 4) is None
    assert chain("set_parent", item=4, parent=1) == was(None)
    assert chain("set_parent", item=4, parent=2) == was(1)
    assert chain("set_parent", item=4, parent=2) == was(2)
    assert chain("set_parent", item=4, parent=None) == was(2)
    assert parent(chain, 4) is None
    assert chain("journal", item=4) == journal(
        entry("parent", 2, None),
        entry("parent", 1, 2),
        entry("parent", None, 1))


def test_create_carries_parent(chain):
    assert parent(chain, 2) == 1
    assert chain("create", title="e", parent=None)["item"] == 5
    assert parent(chain, 5) is None


def test_refused_create_uses_no_number(chain):
    assert chain("create", title="e", parent=5) == refused("unknown_item")
    assert chain("create", title=" ", parent=9) == refused("bad_value")
    assert chain("create", title="e")["item"] == 5


@pytest.mark.parametrize("item, whole", [(9, 1), (1, 9), (9, None)])
def test_unknown_item(chain, item, whole):
    answer = chain("set_parent", item=item, parent=whole)
    assert answer == refused("unknown_item")


@pytest.mark.parametrize("item, whole", [(1, 1), (1, 2), (1, 3), (2, 3)])
def test_cycle(chain, item, whole):
    before = parent(chain, item)
    assert chain("set_parent", item=item, parent=whole) == refused("cycle")
    assert parent(chain, item) == before


@pytest.mark.parametrize("state_command", [None, "start"])
def test_part_not_done_prevents_closing(chain, state_command):
    if state_command:
        chain(state_command, item=3)
    assert chain("close", item=2) == refused("open_parts")
    assert chain("close", item=1) == refused("open_parts")
    assert chain("start", item=1) == OK
    chain("close", item=3)
    assert chain("close", item=2) == OK


def test_blocked_and_wrong_state_come_before_open_parts(chain):
    chain("block", item=2, blocker=4)
    assert chain("close", item=2) == refused("blocked")
    chain("close", item=4)
    assert chain("close", item=2) == refused("open_parts")


def test_reopen_reopens_all_the_way_up(closed):
    assert closed("reopen", item=3) == OK
    assert states(closed) == ["open", "open", "open", "done"]
    reopened = entry("state", "done", "open")
    for item in (1, 2, 3):
        assert closed("journal", item=item)["entries"][0] == reopened


def test_create_reopens_all_the_way_up(closed):
    closed("create", title="e", parent=2)
    assert states(closed) == ["open", "open", "done", "done", "open"]
    assert closed("journal", item=5) == journal()


def test_set_parent_reopens_only_for_a_part_not_done(closed):
    closed("set_parent", item=4, parent=3)
    assert states(closed) == ["done"] * 4
    closed("set_parent", item=4, parent=None)
    closed("reopen", item=4)
    closed("set_parent", item=4, parent=3)
    assert states(closed) == ["open"] * 4


def test_reopening_ignores_blockers_and_leaves_waiting_items(closed):
    closed("block", item=1, blocker=4)
    closed("reopen", item=4)
    assert states(closed) == ["done", "done", "done", "open"]
    closed("reopen", item=3)
    assert states(closed) == ["open"] * 4


def test_refused_set_parent_reopens_nothing(closed):
    assert closed("set_parent", item=1, parent=3) == refused("cycle")
    assert states(closed) == ["done"] * 4
