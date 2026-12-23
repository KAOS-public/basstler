import pytest

from helpers import refused, run


@pytest.fixture
def chain(tracker):
    """Item 3 is a part of item 2, which is a part of item 1."""
    for parent, title in enumerate(["Two", "Three"], start=1):
        tracker.handle({"do": "create", "title": title, "parent": parent})
    return tracker


def set_parent(tracker, item, parent):
    return run(tracker, "set_parent", item, parent=parent)


def field(tracker, item, name):
    return run(tracker, "show", item)[name]


def states(tracker):
    return [field(tracker, item, "state") for item in (1, 2, 3)]


def close_all(tracker):
    for item in (3, 2, 1):
        assert run(tracker, "close", item) == {"ok": True}


def test_parent_is_none_at_the_start(tracker):
    assert field(tracker, 1, "parent") is None


def test_set_parent_answers_before_and_is_journalled(chain):
    assert set_parent(chain, 3, 1.0) == {"ok": True, "before": 2}
    assert isinstance(field(chain, 3, "parent"), int)
    assert set_parent(chain, 3, None) == {"ok": True, "before": 1}
    assert run(chain, "journal", 3)["entries"] == [
        {"field": "parent", "from": 1, "to": None, "by": None},
        {"field": "parent", "from": 2, "to": 1, "by": None},
    ]


@pytest.mark.parametrize("item, parent", [(1, 1), (1, 2), (1, 3), (2, 3)])
def test_cycle_is_refused(chain, item, parent):
    before = field(chain, item, "parent")
    assert set_parent(chain, item, parent) == refused("cycle")
    assert field(chain, item, "parent") == before


@pytest.mark.parametrize("item, parent", [(9, 1), (1, 9), (9, None)])
def test_unknown_item(tracker, item, parent):
    assert set_parent(tracker, item, parent) == refused("unknown_item")


@pytest.mark.parametrize("title, parent, code", [
    ("New", 9, "unknown_item"),
    ("New", 2, "unknown_item"),
    (" ", 9, "bad_value"),
])
def test_refused_create_adds_nothing(tracker, title, parent, code):
    command = {"do": "create", "title": title, "parent": parent}
    assert tracker.handle(command) == refused(code)
    assert len(tracker.handle({"do": "list"})["items"]) == 1


@pytest.mark.parametrize("item", [1, 2])
def test_item_with_open_part_is_not_closed(chain, item):
    run(chain, "start", 3)
    assert run(chain, "close", item) == refused("open_parts")
    assert field(chain, item, "state") == "open"


def test_item_with_done_parts_is_closed(chain):
    close_all(chain)
    assert states(chain) == ["done", "done", "done"]


def test_blocked_comes_before_open_parts(chain):
    chain.handle({"do": "create", "title": "Four"})
    run(chain, "block", 1, blocker=4)
    assert run(chain, "close", 1) == refused("blocked")


def test_reopening_a_part_opens_all_above(chain):
    close_all(chain)
    run(chain, "reopen", 3)
    assert states(chain) == ["open", "open", "open"]
    assert run(chain, "journal", 1)["entries"][0] == {
        "field": "state", "from": "done", "to": "open", "by": None}


def test_item_being_worked_on_above_is_opened_too(chain):
    run(chain, "start", 1)
    run(chain, "close", 3)
    run(chain, "close", 2)
    run(chain, "reopen", 3)
    assert states(chain) == ["open", "open", "open"]


def test_item_above_stays_as_it_is_while_no_done_item_is_affected(chain):
    run(chain, "start", 1)
    run(chain, "close", 3)
    run(chain, "reopen", 3)
    assert states(chain) == ["doing", "open", "open"]


@pytest.mark.parametrize("command", [
    {"do": "create", "title": "New", "parent": 3},
    {"do": "set_parent", "item": 4, "parent": 3},
])
def test_new_open_part_opens_all_above(chain, command):
    chain.handle({"do": "create", "title": "Loose"})
    close_all(chain)
    assert chain.handle(command)["ok"]
    assert states(chain) == ["open", "open", "open"]


def test_done_part_leaves_done_items_done(chain):
    chain.handle({"do": "create", "title": "Loose"})
    run(chain, "close", 4)
    close_all(chain)
    set_parent(chain, 4, 3)
    assert states(chain) == ["done", "done", "done"]


def test_later_commands_are_covered(chain):
    """The rule holds for any command, however it gets there."""
    def undo(command):
        chain._items[command["item"]]["state"] = "open"
        return {}

    close_all(chain)
    chain._commands["undo"] = undo
    run(chain, "undo", 3)
    assert states(chain) == ["open", "open", "open"]
