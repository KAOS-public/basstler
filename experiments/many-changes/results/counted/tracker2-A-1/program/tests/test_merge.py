import pytest

from test_items import change, refused

OK = {"ok": True}


@pytest.fixture
def items(send):
    """A program with five open items."""
    for title in "ABCDE":
        send("create", title=title)
    return send


def merge(send, item=1, into=2):
    return send("merge", item=item, into=into)


def field(send, name, *numbers):
    return [send("show", item=number)[name] for number in numbers]


def everything(send):
    return [
        (send("show", item=n), send("journal", item=n)) for n in range(1, 6)
    ]


def assert_refused(send, error, item=1, into=2):
    before = everything(send)
    assert merge(send, item, into) == refused(error)
    assert everything(send) == before


@pytest.mark.parametrize("state", ["open", "doing"])
def test_the_merged_item_becomes_done(items, state):
    if state == "doing":
        items("start", item=1)
    assert merge(items) == OK
    assert field(items, "state", 1, 2) == ["done", "open"]
    assert items("journal", item=1)["entries"][0] == change("state", state, "done")


def test_the_target_gets_the_labels_of_both(items):
    for number, label in [(1, "red"), (1, "blue"), (2, "red"), (2, "tall")]:
        items("add_label", item=number, label=label)
    merge(items)
    assert field(items, "labels", 1, 2) == [
        ["blue", "red"], ["blue", "red", "tall"],
    ]


def test_the_parts_move_to_the_target(items):
    items("set_parent", item=3, parent=1)
    items("set_parent", item=4, parent=3)
    items("set_parent", item=5, parent=1)
    items("close", item=5)
    items("set_parent", item=1, parent=2)
    assert merge(items) == OK
    assert field(items, "parent", 1, 3, 4, 5) == [2, 2, 3, 2]


def test_the_waiting_items_wait_for_the_target(items):
    items("block", item=3, blocker=1)
    items("block", item=4, blocker=1)
    items("block", item=4, blocker=2)
    items("block", item=4, blocker=5)
    assert merge(items) == OK
    assert field(items, "blocked_by", 3, 4) == [[2], [2, 5]]


def test_the_merged_item_waits_for_nothing_even_if_it_was_blocked(items):
    items("block", item=1, blocker=2)
    items("block", item=1, blocker=3)
    assert merge(items) == OK
    assert field(items, "blocked_by", 1, 2) == [[], []]


@pytest.mark.parametrize(
    "item, into, error",
    [
        (1, 1, "bad_value"),
        (9, 9, "bad_value"),
        (9, 2, "unknown_item"),
        (1, 9, "unknown_item"),
    ],
)
def test_merge_refuses_wrong_numbers(items, item, into, error):
    assert_refused(items, error, item, into)


@pytest.mark.parametrize("done", [1, 2])
def test_done_items_are_not_merged(items, done):
    items("close", item=done)
    assert_refused(items, "wrong_state")


@pytest.mark.parametrize(
    "waits",
    [
        [(2, 1)],
        [(2, 3), (3, 1)],
        [(3, 1), (2, 3)],
        [(2, 4), (4, 3), (3, 1)],
    ],
)
def test_merge_refuses_a_cycle_of_waiting(items, waits):
    for item, blocker in waits:
        items("block", item=item, blocker=blocker)
    assert_refused(items, "cycle")


@pytest.mark.parametrize("parents", [[(2, 1)], [(3, 1), (2, 3)]])
def test_merge_refuses_a_cycle_of_parts(items, parents):
    for item, parent in parents:
        items("set_parent", item=item, parent=parent)
    assert_refused(items, "cycle")


def close_and_archive(send, number):
    send("close", item=number)
    assert send("archive", item=number) == OK


@pytest.mark.parametrize("archived", [1, 2])
def test_merge_refuses_an_archived_item(items, archived):
    close_and_archive(items, archived)
    assert_refused(items, "archived")


@pytest.mark.parametrize(
    "command",
    [("set_parent", {"item": 3, "parent": 1}), ("block", {"item": 3, "blocker": 1})],
)
@pytest.mark.parametrize("with_cycle", [False, True])
def test_merge_changes_no_archived_item(items, command, with_cycle):
    do, fields = command
    items(do, **fields)
    # Item 1 has to be done for a moment, or item 3 cannot be closed.
    items("close", item=1)
    close_and_archive(items, 3)
    items("reopen", item=1)
    if with_cycle:
        items("block", item=2, blocker=1)
    assert_refused(items, "archived")
