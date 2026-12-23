import pytest

from helpers import refused, run


def set_limit(tracker, limit, user="ann", **fields):
    return tracker.handle(
        {"do": "set_limit", "user": user, "limit": limit, **fields})


def state(tracker, item):
    return run(tracker, "show", item)["state"]


@pytest.fixture
def busy(tracker):
    """Ann has items 1 and 2 and works on item 1; her limit is 1."""
    tracker.handle({"do": "create", "title": "Two"})
    tracker.handle({"do": "add_user", "user": "ann"})
    for number in (1, 2):
        run(tracker, "assign", number, user="ann")
    run(tracker, "start")
    set_limit(tracker, 1)
    return tracker


def test_limit_answers_before(busy):
    assert set_limit(busy, 3.0, " ann ") == {"ok": True, "before": 1}
    answer = set_limit(busy, None)
    assert answer == {"ok": True, "before": 3}
    assert isinstance(answer["before"], int)
    assert set_limit(busy, 0) == {"ok": True, "before": None}


@pytest.mark.parametrize("limit", [-1, 1.5, float("inf"), float("nan")])
def test_bad_limit_changes_nothing(busy, limit):
    assert set_limit(busy, limit, "eve") == refused("bad_value")
    assert set_limit(busy, limit) == refused("bad_value")
    assert set_limit(busy, 1) == {"ok": True, "before": 1}


def test_limit_of_unknown_user(tracker):
    assert set_limit(tracker, 1, "eve") == refused("unknown_user")


def test_start_above_the_limit(busy):
    journal = run(busy, "journal", 2)
    assert run(busy, "start", 2) == refused("too_much_work")
    assert state(busy, 2) == "open"
    assert run(busy, "journal", 2) == journal
    set_limit(busy, 2)
    assert run(busy, "start", 2) == {"ok": True}


def test_no_limit_after_null(busy):
    set_limit(busy, None)
    assert run(busy, "start", 2) == {"ok": True}


def test_assigning_an_item_that_is_doing(busy):
    run(busy, "assign", 2, user=None)
    run(busy, "start", 2)
    assert run(busy, "assign", 2, user="ann") == refused("too_much_work")
    assert run(busy, "show", 2)["assignee"] is None


def test_lower_limit_changes_no_item_and_allows_what_does_not_raise(busy):
    assert set_limit(busy, 0) == {"ok": True, "before": 1}
    assert state(busy, 1) == "doing"
    assert run(busy, "assign", user="ann") == {"ok": True}
    assert run(busy, "edit", title="New") == {"ok": True}
    assert run(busy, "close") == {"ok": True}


def test_other_users_and_items_are_free(busy):
    busy.handle({"do": "add_user", "user": "bob"})
    run(busy, "assign", 2, user="bob")
    assert run(busy, "start", 2) == {"ok": True}


def test_closed_item_makes_room(busy):
    run(busy, "close")
    assert run(busy, "start", 2) == {"ok": True}


def test_wrong_state_comes_first(busy):
    run(busy, "close", 2)
    assert run(busy, "start", 2) == refused("wrong_state")


def test_waiting_item_counts_towards_the_limit(busy):
    run(busy, "block", 2, blocker=1)
    assert run(busy, "start", 2) == refused("too_much_work")
    set_limit(busy, 2)
    assert run(busy, "start", 2) == {"ok": True}


def test_protection_covers_set_limit(busy):
    busy.handle({"do": "protect", "on": True})
    assert set_limit(busy, -1) == refused("not_allowed")
    assert set_limit(busy, 2, by="ann") == {"ok": True, "before": 1}
