import pytest

from helpers import refused, run


def estimate(tracker, hours, item=1):
    return run(tracker, "set_estimate", item, hours=hours)


def load(tracker, user="ann"):
    return tracker.handle({"do": "load", "user": user})


def loaded(hours, count, share):
    return {"ok": True, "hours": hours, "count": count, "share": share}


@pytest.fixture
def team(tracker):
    """Items 1 and 2 are of ann, item 3 is of bob; they take 1, 2, 4 hours."""
    for title in ("Two", "Three"):
        tracker.handle({"do": "create", "title": title})
    for user in ("ann", "bob"):
        tracker.handle({"do": "add_user", "user": user})
    for number, user, hours in [(1, "ann", 1), (2, "ann", 2), (3, "bob", 4)]:
        run(tracker, "assign", number, user=user)
        estimate(tracker, hours, number)
    return tracker


def test_estimate_starts_at_0_and_answers_before(tracker):
    assert run(tracker, "show")["estimate"] == 0
    assert estimate(tracker, 5) == {"ok": True, "before": 0}
    assert estimate(tracker, 0) == {"ok": True, "before": 5}
    assert run(tracker, "journal")["entries"] == [
        {"field": "estimate", "from": 5, "to": 0, "by": None},
        {"field": "estimate", "from": 0, "to": 5, "by": None},
    ]


def test_whole_float_estimate_is_stored_as_integer(tracker):
    estimate(tracker, 5.0)
    hours = run(tracker, "show")["estimate"]
    assert hours == 5 and isinstance(hours, int)


@pytest.mark.parametrize("hours", [-1, 1.5, float("inf"), float("nan")])
@pytest.mark.parametrize("item", [1, 9])
def test_bad_estimate_changes_nothing(tracker, hours, item):
    assert estimate(tracker, hours, item) == refused("bad_value")
    assert run(tracker, "show")["estimate"] == 0


def test_estimate_of_unknown_item(tracker):
    assert estimate(tracker, 1, 9) == refused("unknown_item")


def test_estimate_of_archived_item(tracker):
    run(tracker, "close")
    run(tracker, "archive")
    assert estimate(tracker, 0) == refused("archived")


def test_load_rounds_the_share_down(team):
    assert load(team) == loaded(3, 2, 42)
    assert load(team, " bob ") == loaded(4, 1, 57)


def test_done_items_count_nowhere(team):
    run(team, "close", 2)
    assert load(team) == loaded(1, 1, 20)
    estimate(team, 100, 2)
    assert load(team) == loaded(1, 1, 20)
    run(team, "archive", 2)
    assert load(team) == loaded(1, 1, 20)
    run(team, "unarchive", 2)
    run(team, "reopen", 2)
    assert load(team) == loaded(101, 2, 96)


def test_unassigned_items_are_part_of_all_hours(team):
    run(team, "assign", 3, user=None)
    assert load(team) == loaded(3, 2, 42)
    assert load(team, "bob") == loaded(0, 0, 0)


def test_share_is_100_without_any_hours(tracker):
    tracker.handle({"do": "add_user", "user": "ann"})
    assert load(tracker) == loaded(0, 0, 100)


def test_load_of_unknown_user(tracker):
    assert load(tracker) == refused("unknown_user")
