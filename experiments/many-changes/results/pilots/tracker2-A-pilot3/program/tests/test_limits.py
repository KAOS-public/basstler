import pytest
from test_items import refused
from test_protection import give

from tracker import DOING, Item, Tracker


def limit(tracker, value, user="ann"):
    return give(tracker, "set_limit", user=user, limit=value)


def state(tracker, number):
    return give(tracker, "show", item=number)["state"]


@pytest.fixture
def tracker(tracker_with_users):
    """Items 1 to 3 are assigned to ann, item 4 to bob; all are open."""
    for number, name in enumerate(["ann", "ann", "ann", "bob"], 1):
        assert give(tracker_with_users, "create", title="A")["ok"]
        assert give(tracker_with_users, "assign", item=number, user=name)["ok"]
    return tracker_with_users


@pytest.fixture
def tracker_with_users():
    tracker = Tracker()
    for name in ["ann", "bob"]:
        assert give(tracker, "add_user", user=name)["ok"]
    return tracker


def test_set_limit_answers_the_limit_before(tracker):
    assert limit(tracker, 2) == {"ok": True, "before": None}
    assert limit(tracker, 0) == {"ok": True, "before": 2}
    assert limit(tracker, None) == {"ok": True, "before": 0}


@pytest.mark.parametrize("user, value, code", [
    ("ann", -1, "bad_value"), ("ann", 1.0, "bad_value"),
    ("ann", True, "bad_value"), ("ann", "1", "bad_value"),
    (None, 1, "bad_value"), ("eve", -1, "bad_value"),
    ("eve", 1, "unknown_user")])
def test_set_limit_refusals(tracker, user, value, code):
    assert limit(tracker, value, user) == refused(code)


def test_start_up_to_the_limit(tracker):
    limit(tracker, 2)
    assert give(tracker, "start", item=1) == {"ok": True}
    assert give(tracker, "start", item=2) == {"ok": True}
    assert give(tracker, "start", item=3) == refused("too_much_work")
    assert state(tracker, 3) == "open"
    assert give(tracker, "journal", item=3)["entries"][0]["field"] != "state"
    assert give(tracker, "start", item=4) == {"ok": True}


def test_no_limit_again(tracker):
    limit(tracker, 0)
    assert give(tracker, "start", item=1) == refused("too_much_work")
    limit(tracker, None)
    assert give(tracker, "start", item=1) == {"ok": True}


def test_assigning_a_doing_item_counts(tracker):
    limit(tracker, 1)
    give(tracker, "start", item=1)
    give(tracker, "start", item=4)
    answer = give(tracker, "assign", item=4, user="ann")
    assert answer == refused("too_much_work")
    assert give(tracker, "show", item=4)["assignee"] == "bob"
    assert give(tracker, "assign", item=2, user="ann") == {"ok": True}


def test_lower_limit_changes_no_item_and_allows_other_work(tracker):
    give(tracker, "start", item=1)
    give(tracker, "start", item=2)
    assert limit(tracker, 0)["ok"]
    assert [state(tracker, 1), state(tracker, 2)] == ["doing", "doing"]
    assert give(tracker, "assign", item=1, user="ann") == {"ok": True}
    assert give(tracker, "edit", item=1, title="B") == {"ok": True}
    assert give(tracker, "close", item=1) == {"ok": True}
    assert give(tracker, "start", item=3) == refused("too_much_work")


def test_starting_a_waiting_item_counts(tracker):
    give(tracker, "block", item=1, blocker=2)
    limit(tracker, 0)
    assert give(tracker, "start", item=1) == refused("too_much_work")


@pytest.mark.parametrize("setup, code", [
    ({"do": "block", "item": 1, "blocker": 4}, "blocked"),
    ({"do": "set_parent", "item": 3, "parent": 1}, "open_parts")])
def test_refused_close_comes_before_too_much_work(tracker, setup, code):
    """Stands for a later command that closes one item and starts another."""
    def both(command):
        tracker._items[1].state = "done"
        tracker._items[2].state = DOING
        return {}

    tracker._commands["both"] = both
    tracker.answer(setup)
    limit(tracker, 0)
    assert give(tracker, "both") == refused(code)


def test_later_commands_keep_the_limit(tracker):
    def create_doing(command):
        tracker._items[5] = Item(5, "N", state=DOING, assignee="ann")
        return {}

    tracker._commands["create_doing"] = create_doing
    limit(tracker, 0)
    assert give(tracker, "create_doing") == refused("too_much_work")
    assert give(tracker, "show", item=5) == refused("unknown_item")
