"""Requirement 17: closing sprints."""
import pytest

OK = {"ok": True}


def refused(code, **fields):
    return {"ok": False, "error": code, **fields}


@pytest.fixture
def two(run):
    """May and june with room for 10 hours; in may item 1 done, 2 not."""
    for sprint in ("may", "june"):
        run("add_sprint", sprint=sprint, capacity=10)
    for number, hours in enumerate((6, 4), start=1):
        run("create", title=f"item {number}")
        run("set_estimate", item=number, hours=hours)
        run("plan", item=number, sprint="may")
    run("close", item=1)
    return run


def close(run, sprint="may", into="june", **fields):
    return run("close_sprint", sprint=sprint, into=into, **fields)


def sprint_of(run, number):
    return run("show", item=number)["sprint"]


@pytest.mark.parametrize("into", ["june", None])
def test_unfinished_items_move_and_done_ones_stay(two, into):
    assert close(two, into=into) == OK
    assert sprint_of(two, 1) == "may"
    assert sprint_of(two, 2) == into
    assert two("journal", item=2)["entries"][0] == {
        "field": "sprint", "from": "may", "to": into, "by": None}


def test_names_are_cleaned(two):
    assert close(two, " may ", " june ") == OK
    assert sprint_of(two, 2) == "june"


def test_archived_item_keeps_the_sprint(two):
    two("archive", item=1)
    assert close(two) == OK
    assert sprint_of(two, 1) == "may"


@pytest.mark.parametrize("sprint, into", [
    ("may", "may"), ("may", " may "), ("july", "july"), (" ", "june"),
    ("may", "x" * 13)])
def test_bad_values(two, sprint, into):
    assert close(two, sprint, into) == refused("bad_value")


@pytest.mark.parametrize("sprint, into", [("july", "june"), ("may", "july")])
def test_unknown_sprint(two, sprint, into):
    assert close(two, sprint, into) == refused("unknown_sprint")
    assert sprint_of(two, 2) == "may"


def test_unknown_user_comes_first(two):
    assert close(two, "july", by="bob") == refused("unknown_user")
    assert close(two, by="bob") == refused("unknown_user")
    assert two("plan", item=2, sprint="may") == OK


def test_closed_sprint_still_answers_and_stays_taken(two):
    close(two)
    assert two("sprint", sprint="may") == {
        "ok": True, "hours": 0, "progress": 100, "items": [
            {"item": 1, "title": "item 1", "state": "done", "priority": 3}]}
    answer = two("add_sprint", sprint="may", capacity=1)
    assert answer == refused("exists")


@pytest.mark.parametrize("do, fields", [
    ("plan", {"item": 2, "sprint": "may"}),
    ("plan", {"item": 1, "sprint": "may"}),
    ("close_sprint", {"sprint": "may", "into": None}),
    ("close_sprint", {"sprint": "june", "into": "may"}),
])
def test_closed_sprint_is_unknown_to_other_commands(two, do, fields):
    close(two)
    assert two(do, **fields) == refused("unknown_sprint")


def test_bulk_into_a_closed_sprint(two):
    close(two)
    answer = two("bulk", items=[2], change={"do": "plan", "sprint": "may"})
    assert answer == refused("unknown_sprint", item=2)


def test_full_target_refuses_and_leaves_the_sprint_open(two):
    two("create", title="big")
    two("set_estimate", item=3, hours=7)
    two("plan", item=3, sprint="june")
    assert close(two) == refused("sprint_full")
    assert sprint_of(two, 2) == "may"
    assert two("plan", item=2, sprint="may") == OK


def test_protection(two):
    two("protect", on=True)
    assert close(two) == refused("not_allowed")


def test_not_for_bulk(two):
    answer = two("bulk", items=[1],
                 change={"do": "close_sprint", "sprint": "may", "into": None})
    assert answer == refused("bad_value")
