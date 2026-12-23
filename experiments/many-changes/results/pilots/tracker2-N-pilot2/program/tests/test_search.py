import pytest

from helpers import refused, run


def search(tracker, **conditions):
    return tracker.handle({"do": "search", **conditions})


def found(tracker, **conditions):
    """Return the numbers of the items that a search answers with."""
    return [item["item"] for item in search(tracker, **conditions)["items"]]


@pytest.fixture
def stocked(tracker):
    """Items 1 to 3; item 2 is ann's, outside and being worked on."""
    for title in ("Oil the DOORS", "Mow the lawn"):
        tracker.handle({"do": "create", "title": title})
    tracker.handle({"do": "add_user", "user": "ann"})
    run(tracker, "assign", 2, user="ann")
    run(tracker, "add_label", 2, label="outside")
    run(tracker, "add_label", 3, label="outside")
    run(tracker, "start", 2)
    return tracker


@pytest.mark.parametrize("conditions, numbers", [
    ({}, [1, 2, 3]),
    ({"text": "door"}, [1, 2]),
    ({"text": "THE D"}, [1, 2]),
    ({"text": "window"}, []),
    ({"label": " OutSide "}, [2, 3]),
    ({"label": "a" * 13}, []),
    ({"state": "open"}, [1, 3]),
    ({"state": None}, [1, 2, 3]),
    ({"assignee": " ann "}, [2]),
    ({"assignee": None}, [1, 3]),
    ({"text": "door", "label": "outside", "state": "doing",
      "assignee": "ann"}, [2]),
    ({"text": "door", "label": "outside", "state": "open"}, []),
])
def test_all_conditions_given_are_met(stocked, conditions, numbers):
    assert found(stocked, **conditions) == numbers


def test_answer_is_a_list_of_items_by_priority(stocked):
    run(stocked, "set_priority", 2, priority=5)
    assert search(stocked, text="door") == {"ok": True, "items": [
        {"item": 2, "title": "Oil the DOORS", "state": "doing", "priority": 5},
        {"item": 1, "title": "Paint the door", "state": "open", "priority": 3},
    ]}


def test_first_shortens_the_list(stocked):
    assert found(stocked, text="door", first=1) == [1]


@pytest.mark.parametrize("conditions", [
    {"state": "closed"}, {"label": "  "}, {"first": 0},
])
def test_bad_value_comes_before_unknown_user(stocked, conditions):
    answer = search(stocked, assignee="bob", **conditions)
    assert answer == refused("bad_value")


def test_unknown_user_is_refused(stocked):
    assert search(stocked, assignee="Ann") == refused("unknown_user")
