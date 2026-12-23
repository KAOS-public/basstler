import pytest

from test_tracker import journal, refused, run
from tracker import Tracker


OK = {"ok": True}
UNKNOWN = refused("unknown_sprint")


@pytest.fixture
def team():
    """May holds items 1 (open, 4 h), 2 (doing, 3 h) and 3 (done, 2 h)."""
    tracker = Tracker()
    for sprint in ("may", "june"):
        run(tracker, "add_sprint", sprint=sprint, capacity=10)
    for number, hours in ((1, 4), (2, 3), (3, 2)):
        run(tracker, "create", title="t")
        run(tracker, "set_estimate", item=number, hours=hours)
        run(tracker, "plan", item=number, sprint="may")
    run(tracker, "start", item=2)
    run(tracker, "close", item=3)
    return tracker


def close_sprint(tracker, sprint="may", into="june", **fields):
    return run(tracker, "close_sprint", sprint=sprint, into=into, **fields)


def sprints_of(tracker):
    return [run(tracker, "show", item=number)["sprint"]
            for number in (1, 2, 3)]


@pytest.mark.parametrize("into, target", [(" june ", "june"), (None, None)])
def test_unfinished_items_move_and_done_ones_stay(team, into, target):
    assert close_sprint(team, into=into) == OK
    assert sprints_of(team) == [target, target, "may"]
    assert run(team, "show", item=2)["state"] == "doing"
    entry = journal(team, 1)[0]
    assert (entry["field"], entry["from"], entry["to"]) == (
        "sprint", "may", target)


@pytest.mark.parametrize("sprint, into, code", [
    ("may", " may ", "bad_value"), ("no", "no", "bad_value"),
    ("  ", None, "bad_value"), ("may", "x" * 13, "bad_value"),
    ("no", None, "unknown_sprint"), ("may", "no", "unknown_sprint")])
def test_refusals(team, sprint, into, code):
    assert close_sprint(team, sprint, into) == refused(code)
    assert sprints_of(team) == ["may"] * 3


def test_unknown_user_comes_before_unknown_sprint(team):
    assert close_sprint(team, "no", by="eve") == refused("unknown_user")


def test_too_many_hours_leave_the_sprint_open(team):
    run(team, "create", title="t")
    run(team, "set_estimate", item=4, hours=4)
    run(team, "plan", item=4, sprint="june")
    assert close_sprint(team) == refused("sprint_full")
    assert sprints_of(team) == ["may"] * 3
    assert close_sprint(team, into=None) == OK


def test_closed_sprint_still_reports_and_keeps_its_name(team):
    close_sprint(team)
    answer = run(team, "sprint", sprint="may")
    assert [item["item"] for item in answer["items"]] == [3]
    assert (answer["hours"], answer["progress"]) == (0, 100)
    answer = run(team, "add_sprint", sprint="may", capacity=1)
    assert answer == refused("exists")


def test_closed_sprint_is_unknown_to_other_commands(team):
    close_sprint(team)
    assert run(team, "plan", item=3, sprint="may") == UNKNOWN
    change = {"do": "plan", "sprint": "may"}
    answer = run(team, "bulk", items=[1], change=change)
    assert answer == {**UNKNOWN, "item": 1}
    assert close_sprint(team) == UNKNOWN
    assert close_sprint(team, "june", "may") == UNKNOWN
    assert run(team, "plan", item=3, sprint=None) == OK


def test_reopened_item_stays_in_the_closed_sprint(team):
    close_sprint(team)
    assert run(team, "reopen", item=3) == OK
    assert run(team, "sprint", sprint="may")["hours"] == 2
    assert run(team, "set_estimate", item=3, hours=11) == refused(
        "sprint_full")


def test_needs_a_member_and_is_not_for_bulk(team):
    answer = run(team, "bulk", items=[], change={"do": "close_sprint"})
    assert answer == refused("bad_value")
    run(team, "add_user", user="gus")
    run(team, "set_role", user="gus", role="guest")
    run(team, "protect", on=True)
    assert close_sprint(team, by="gus") == refused("not_allowed")
