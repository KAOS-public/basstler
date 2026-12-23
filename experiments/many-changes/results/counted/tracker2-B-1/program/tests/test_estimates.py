import pytest

from test_tracker import refused, run
from tracker import Tracker


def load(hours, count, share):
    return {"ok": True, "hours": hours, "count": count, "share": share}


@pytest.fixture
def team():
    """Items 1 (ann, 2 h), 2 (bob, 1 h) and 3 (nobody, 0 h)."""
    tracker = Tracker()
    for user in ("ann", "bob"):
        run(tracker, "add_user", user=user)
    for title in ("a", "b", "c"):
        run(tracker, "create", title=title)
    for number, user, hours in ((1, "ann", 2), (2, "bob", 1)):
        run(tracker, "assign", item=number, user=user)
        run(tracker, "set_estimate", item=number, hours=hours)
    return tracker


def test_set_estimate_answers_before_and_is_shown_and_journaled(team):
    assert run(team, "set_estimate", item=3, hours=5.0) == {
        "ok": True, "before": 0}
    assert run(team, "set_estimate", item=3, hours=5) == {
        "ok": True, "before": 5}
    assert run(team, "show", item=3)["estimate"] == 5
    assert run(team, "journal", item=3)["entries"] == [
        {"field": "estimate", "from": 0, "to": 5, "by": None}]


@pytest.mark.parametrize("hours", [-1, 1.5, "2", None, True, float("nan")])
def test_bad_hours_are_refused_before_unknown_item(team, hours):
    for number in (1, 9):
        answer = run(team, "set_estimate", item=number, hours=hours)
        assert answer == refused("bad_value")
    assert run(team, "show", item=1)["estimate"] == 2


def test_set_estimate_of_archived_item_is_refused(team):
    run(team, "close", item=1)
    run(team, "archive", item=1)
    assert run(team, "set_estimate", item=1, hours=2) == refused("archived")
    assert run(team, "show", item=1)["estimate"] == 2


def test_load_sums_counts_and_rounds_share_down(team):
    assert run(team, "load", user=" ann ") == load(2, 1, 66)
    run(team, "assign", item=3, user="ann")
    assert run(team, "load", user="ann") == load(2, 2, 66)


def test_all_hours_include_unassigned_items(team):
    run(team, "set_estimate", item=3, hours=1)
    assert run(team, "load", user="ann") == load(2, 1, 50)


def test_done_hours_count_nowhere_until_reopened(team):
    run(team, "close", item=2)
    assert run(team, "load", user="ann") == load(2, 1, 100)
    assert run(team, "load", user="bob") == load(0, 0, 0)
    assert run(team, "set_estimate", item=2, hours=6)["before"] == 1
    assert run(team, "load", user="bob") == load(0, 0, 0)
    run(team, "reopen", item=2)
    assert run(team, "load", user="bob") == load(6, 1, 75)


def test_archived_items_are_left_out(team):
    run(team, "close", item=2)
    run(team, "archive", item=2)
    assert run(team, "load", user="bob") == load(0, 0, 0)
    assert run(team, "load", user="ann") == load(2, 1, 100)


def test_share_is_full_when_there_are_no_hours(team):
    for number in (1, 2):
        run(team, "close", item=number)
    assert run(team, "load", user="ann") == load(0, 0, 100)


@pytest.mark.parametrize("user, code", [
    ("", "bad_value"), ("x" * 13, "bad_value"),
    ("eve", "unknown_user"), ("Ann", "unknown_user")])
def test_load_refuses_bad_and_unknown_users(team, user, code):
    assert run(team, "load", user=user) == refused(code)
