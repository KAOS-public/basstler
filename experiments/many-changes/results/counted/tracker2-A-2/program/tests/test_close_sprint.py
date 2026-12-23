import pytest

from test_items import refused
from test_sprints import do, may, plan, show, sprint  # noqa: F401


def close_sprint(tracker, name="may", into="june", **values):
    return do(tracker, "close_sprint", sprint=name, into=into, **values)


@pytest.fixture
def june(may):  # noqa: F811
    """`may` holds the open item 1 and the done item 2; `june` is empty."""
    do(may, "add_sprint", sprint="june", capacity=10)
    plan(may, 1)
    plan(may, 2)
    do(may, "close", item=2)
    return may


@pytest.mark.parametrize("into", ["june", None])
def test_moves_items_that_are_not_done(june, into):
    assert close_sprint(june, " may ", into, by="ann") == {"ok": True}
    assert show(june, 1)["sprint"] == into
    assert show(june, 2)["sprint"] == "may"
    assert do(june, "journal", item=1, first=1)["entries"] == [
        {"field": "sprint", "from": "may", "to": into, "by": "ann"}]


def test_moves_doing_items(june):
    do(june, "start", item=1)
    close_sprint(june)
    assert show(june, 1)["sprint"] == "june"


@pytest.mark.parametrize("values, code", [
    ({"into": "june"}, "bad_value"),
    ({"sprint": "may"}, "bad_value"),
    ({"sprint": None, "into": "june"}, "bad_value"),
    ({"sprint": "may", "into": " "}, "bad_value"),
    ({"sprint": "may", "into": " may "}, "bad_value"),
    ({"sprint": "july", "into": "july"}, "bad_value"),
    ({"sprint": "july", "into": "june"}, "unknown_sprint"),
    ({"sprint": "may", "into": "july"}, "unknown_sprint"),
])
def test_refused(june, values, code):
    assert do(june, "close_sprint", **values) == refused(code)
    assert show(june, 1)["sprint"] == "may"


def test_full_target_takes_nothing_and_sprint_stays_open(june):
    plan(june, 3, "june")
    do(june, "set_estimate", item=1, hours=5)
    assert close_sprint(june) == refused("sprint_full")
    assert show(june, 1)["sprint"] == "may"
    assert plan(june, 1) == {"ok": True}


def test_closed_sprint_still_answers_sprint(june):
    close_sprint(june)
    answer = sprint(june)
    assert [item["item"] for item in answer["items"]] == [2]
    assert (answer["hours"], answer["progress"]) == (0, 100)


def test_closed_sprint_name_stays_taken(june):
    close_sprint(june)
    answer = do(june, "add_sprint", sprint="may", capacity=1)
    assert answer == refused("exists")


@pytest.mark.parametrize("name, values", [
    ("plan", {"item": 3, "sprint": "may"}),
    ("plan", {"item": 2, "sprint": "may"}),
    ("close_sprint", {"sprint": "may", "into": "june"}),
    ("close_sprint", {"sprint": "may", "into": None}),
    ("close_sprint", {"sprint": "june", "into": "may"}),
])
def test_closed_sprint_is_unknown(june, name, values):
    close_sprint(june)
    assert do(june, name, **values) == refused("unknown_sprint")


def test_bulk_plan_into_closed_sprint(june):
    close_sprint(june)
    change = {"do": "plan", "sprint": "may"}
    answer = do(june, "bulk", items=[3], change=change)
    assert answer == {"ok": False, "error": "unknown_sprint", "item": 3}


def test_bulk_does_not_take_close_sprint(june):
    change = {"do": "close_sprint", "sprint": "may", "into": "june"}
    assert do(june, "bulk", items=[1], change=change) == refused("bad_value")


def test_protection(june):
    do(june, "add_user", user="gus")
    do(june, "set_role", user="gus", role="guest")
    do(june, "protect", on=True)
    assert close_sprint(june, by="gus") == refused("not_allowed")


def test_archived_done_item_stays(june):
    do(june, "archive", item=2)
    assert close_sprint(june) == {"ok": True}
    assert show(june, 2)["sprint"] == "may"
