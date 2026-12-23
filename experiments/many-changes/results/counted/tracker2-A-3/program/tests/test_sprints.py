import pytest

from test_items import OK, entry, journal, refused, send  # noqa: F401


@pytest.fixture
def may(send):
    """A sprint with room for 10 hours and three items of 6, 4 and 1 hours."""
    send("add_sprint", sprint="may", capacity=10)
    for number, estimate in enumerate((6, 4, 1), start=1):
        send("create", title=f"Task {number}")
        send("set_estimate", item=number, hours=estimate)
    return send


def plan(send, item, sprint="may"):
    return send("plan", item=item, sprint=sprint)


def sprint(send, **fields):
    return send("sprint", sprint="may", **fields)


def show(send, number):
    return send("show", item=number)


def fields(send, number):
    """An item as answers with a list of items show it."""
    answer = show(send, number)
    del answer["ok"]
    return answer


def everything(send, count=3):
    return [(show(send, number), journal(send, number))
            for number in range(1, count + 1)]


@pytest.mark.parametrize("name, capacity", [
    ("may", -1), ("may", 1.0), ("may", True), ("may", None), (" ", 1),
    (None, 1)])
def test_bad_sprint(send, name, capacity):
    assert send("add_sprint", sprint=name, capacity=capacity) == (
        refused("bad_value"))


def test_name_in_use(may):
    assert may("add_sprint", sprint="may", capacity=1) == refused("exists")
    assert may("add_sprint", sprint="may", capacity=-1) == refused("bad_value")
    assert may("add_sprint", sprint="june", capacity=0) == OK


def test_plan_sets_the_field(may):
    assert show(may, 1)["sprint"] is None
    assert plan(may, 1) == OK
    assert show(may, 1)["sprint"] == "may"
    assert journal(may, 1)[0] == entry("sprint", None, "may")
    assert plan(may, 1, None) == OK
    assert show(may, 1)["sprint"] is None


def test_errors_of_plan(may):
    assert plan(may, 9, " ") == refused("bad_value")
    assert plan(may, 9, "june") == refused("unknown_item")
    may("close", item=1)
    may("archive", item=1)
    assert plan(may, 1, "june") == refused("unknown_sprint")
    assert plan(may, 1) == refused("archived")
    assert plan(may, 1, None) == refused("archived")


def test_sprint_answers_with_items_hours_and_progress(may):
    assert sprint(may) == {**OK, "items": [], "hours": 0, "progress": 100}
    plan(may, 1)
    plan(may, 2)
    may("set_priority", item=2, priority=5)
    may("close", item=1)
    answer = sprint(may)
    assert answer["items"] == [fields(may, 2), fields(may, 1)]
    assert (answer["hours"], answer["progress"]) == (4, 50)
    assert sprint(may, first=1) == {**answer, "items": [fields(may, 2)]}
    may("archive", item=1)
    assert sprint(may)["items"] == [fields(may, 2)]
    assert sprint(may)["progress"] == 0


def test_errors_of_sprint(send):
    assert sprint(send) == refused("unknown_sprint")
    assert sprint(send, first=0) == refused("bad_value")
    assert send("sprint", sprint=None) == refused("bad_value")


def test_reading_a_sprint_is_open_under_protection(may):
    may("protect", on=True)
    assert sprint(may)["ok"]
    assert plan(may, 1) == refused("not_allowed")


def test_full_sprint_refuses_plan_and_estimate(may):
    assert plan(may, 1) == OK
    assert plan(may, 2) == OK
    before = everything(may)
    assert plan(may, 3) == refused("sprint_full")
    assert may("set_estimate", item=2, hours=5) == refused("sprint_full")
    assert everything(may) == before
    assert may("set_estimate", item=2, hours=3)["ok"]
    assert plan(may, 3) == OK


def test_items_without_hours_fit_into_a_full_sprint(may):
    plan(may, 1)
    plan(may, 2)
    may("set_estimate", item=3, hours=0)
    assert plan(may, 3) == OK
    may("set_estimate", item=3, hours=0)
    may("close", item=3)
    assert may("set_estimate", item=3, hours=99)["ok"]
    assert may("reopen", item=3) == refused("sprint_full")


def test_moving_to_a_full_sprint_leaves_the_item_where_it_was(may):
    may("add_sprint", sprint="june", capacity=5)
    plan(may, 1)
    assert plan(may, 1, "june") == refused("sprint_full")
    assert show(may, 1)["sprint"] == "may"


@pytest.fixture
def full(may):
    """Item 1 is done in the sprint, which items 2 and 3 have filled since."""
    plan(may, 1)
    may("close", item=1)
    may("set_estimate", item=3, hours=6)
    plan(may, 2)
    assert plan(may, 3) == OK
    return may


def test_reopen_is_refused(full):
    assert full("reopen", item=1) == refused("sprint_full")


@pytest.mark.parametrize("do, fields", [
    ("create", {"title": "Part", "parent": 1}),
    ("set_parent", {"item": 4, "parent": 1}),
])
def test_refused_automatic_reopening_changes_nothing(full, do, fields):
    full("create", title="Task 4")
    before = everything(full, 4)
    assert full(do, **fields) == refused("sprint_full")
    assert everything(full, 4) == before
    assert full("create", title="Next") == {**OK, "item": 5}


def test_reopening_a_part_of_a_done_item_is_refused(may):
    may("set_parent", item=3, parent=1)
    may("close", item=3)
    plan(may, 1)
    may("close", item=1)
    may("set_estimate", item=2, hours=10)
    plan(may, 2)
    before = everything(may)
    assert may("reopen", item=3) == refused("sprint_full")
    assert everything(may) == before


def test_bulk_names_the_item_and_changes_nothing(may):
    before = everything(may)
    answer = may("bulk", items=[1, 2, 3], change={"do": "plan",
                                                  "sprint": "may"})
    assert answer == {**refused("sprint_full"), "item": 3}
    assert everything(may) == before
