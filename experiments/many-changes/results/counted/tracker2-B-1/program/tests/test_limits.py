import pytest

from test_tracker import journal, refused, run
from tracker import Tracker


OK = {"ok": True}
TOO_MUCH = refused("too_much_work")


@pytest.fixture
def work():
    """Users ann and bob; items 1 and 2 are ann's, 3 is bob's; all open."""
    tracker = Tracker()
    run(tracker, "add_user", user="ann")
    run(tracker, "add_user", user="bob")
    for number, user in ((1, "ann"), (2, "ann"), (3, "bob")):
        run(tracker, "create", title="t")
        run(tracker, "assign", item=number, user=user)
    return tracker


def limit(tracker, value, user="ann"):
    return run(tracker, "set_limit", user=user, limit=value)


def test_set_limit_answers_before(work):
    assert limit(work, 2.0, user=" ann ") == {"ok": True, "before": None}
    assert limit(work, 0) == {"ok": True, "before": 2}
    assert limit(work, None) == {"ok": True, "before": 0}


@pytest.mark.parametrize("user, value, code", [
    ("ann", -1, "bad_value"), ("ann", 1.5, "bad_value"),
    ("ann", "2", "bad_value"), ("ann", True, "bad_value"),
    ("", 1, "bad_value"), ("eve", -1, "bad_value"),
    ("eve", 1, "unknown_user"),
])
def test_set_limit_refusals(work, user, value, code):
    assert limit(work, value, user=user) == refused(code)


def test_a_refused_set_limit_changes_nothing(work):
    answer = run(work, "set_limit", user="ann", limit=0, by="eve")
    assert answer == refused("unknown_user")
    assert limit(work, None) == {"ok": True, "before": None}


def test_start_stops_at_the_limit(work):
    limit(work, 1)
    assert run(work, "start", item=1) == OK
    assert run(work, "start", item=2) == TOO_MUCH
    assert run(work, "show", item=2)["state"] == "open"
    assert [entry["field"] for entry in journal(work, 2)] == ["assignee"]
    assert run(work, "start", item=3) == OK
    limit(work, None)
    assert run(work, "start", item=2) == OK


def test_done_items_do_not_count(work):
    limit(work, 1)
    run(work, "start", item=1)
    run(work, "close", item=1)
    assert run(work, "start", item=2) == OK


def test_assign_cannot_exceed_the_limit(work):
    run(work, "start", item=1)
    run(work, "start", item=3)
    limit(work, 1)
    assert run(work, "assign", item=3, user="ann") == TOO_MUCH
    assert run(work, "show", item=3)["assignee"] == "bob"
    assert run(work, "assign", item=2, user="ann") == OK
    assert run(work, "assign", item=1, user="ann") == OK
    assert run(work, "assign", item=1, user=None) == OK
    assert run(work, "assign", item=3, user="ann") == OK


def test_a_lower_limit_leaves_items_and_other_commands_alone(work):
    run(work, "start", item=1)
    run(work, "start", item=2)
    assert limit(work, 0)["ok"]
    assert run(work, "show", item=2)["state"] == "doing"
    assert run(work, "edit", item=1, title="new") == OK
    assert run(work, "close", item=1) == OK


def test_a_waiting_item_counts_towards_the_limit(work):
    limit(work, 0)
    run(work, "block", item=1, blocker=2)
    assert run(work, "start", item=1) == refused("too_much_work")
    assert run(work, "close", item=1) == refused("blocked")
