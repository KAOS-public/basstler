import pytest
from test_items import entry, refused

from tracker import Tracker


def run(tracker, do, **fields):
    return tracker.answer({"do": do, **fields})


def estimate(tracker, item, hours):
    return run(tracker, "set_estimate", item=item, hours=hours)


def load(tracker, user="ann"):
    return run(tracker, "load", user=user)


def answered(hours, count, share):
    return {"ok": True, "hours": hours, "count": count, "share": share}


@pytest.fixture
def tracker():
    """Items 1 and 2 of ann, item 3 of bob, item 4 of nobody."""
    tracker = Tracker()
    for user in ("ann", "bob"):
        run(tracker, "add_user", user=user)
    for number, user in enumerate(("ann", "ann", "bob", None), start=1):
        run(tracker, "create", title="A")
        run(tracker, "assign", item=number, user=user)
    for number, hours in enumerate((1, 2, 3, 4), start=1):
        estimate(tracker, number, hours)
    return tracker


def test_set_estimate_is_answered_shown_and_journaled(tracker):
    assert estimate(tracker, 1, 5) == {"ok": True, "before": 1}
    assert run(tracker, "show", item=1)["estimate"] == 5
    newest = run(tracker, "journal", item=1, first=1)["entries"]
    assert newest == [entry("estimate", 1, 5)]


def test_estimate_starts_at_zero_and_can_return_to_it(tracker):
    run(tracker, "create", title="B")
    assert estimate(tracker, 5, 0) == {"ok": True, "before": 0}


@pytest.mark.parametrize("hours", [-1, 1.5, 2.0, "3", None, True])
def test_bad_estimate_changes_nothing(tracker, hours):
    assert estimate(tracker, 1, hours) == refused("bad_value")
    assert run(tracker, "show", item=1)["estimate"] == 1


def test_bad_value_comes_before_unknown_item(tracker):
    assert estimate(tracker, 9, -1) == refused("bad_value")
    assert estimate(tracker, 9, 1) == refused("unknown_item")


def test_estimate_of_archived_item_is_refused(tracker):
    run(tracker, "close", item=1)
    run(tracker, "archive", item=1)
    assert estimate(tracker, 1, 8) == refused("archived")


def test_load(tracker):
    assert load(tracker) == answered(3, 2, 30)
    assert load(tracker, "bob") == answered(3, 1, 30)


def test_done_items_count_nowhere(tracker):
    run(tracker, "close", item=2)
    run(tracker, "close", item=4)
    assert load(tracker) == answered(1, 1, 25)
    run(tracker, "reopen", item=2)
    assert load(tracker) == answered(3, 2, 50)


def test_archived_items_count_nowhere(tracker):
    run(tracker, "close", item=2)
    run(tracker, "archive", item=2)
    assert load(tracker) == answered(1, 1, 12)


def test_share_of_no_hours_is_full(tracker):
    for number in range(1, 5):
        run(tracker, "close", item=number)
    assert load(tracker) == answered(0, 0, 100)


@pytest.mark.parametrize("user, code", [
    ("eve", "unknown_user"), (None, "bad_value"), (7, "bad_value")])
def test_load_of_no_known_user_is_refused(tracker, user, code):
    assert load(tracker, user) == refused(code)
