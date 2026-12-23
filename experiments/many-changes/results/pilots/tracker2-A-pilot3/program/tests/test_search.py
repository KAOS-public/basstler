import pytest
from test_items import refused

from tracker import Tracker


@pytest.fixture
def tracker():
    """Three items: 1 is ann's and labelled, 2 is done, 3 comes first."""
    tracker = Tracker()
    for command in [
            {"do": "create", "title": "Paint the Door"},
            {"do": "create", "title": "Oil the door"},
            {"do": "create", "title": "Mow the lawn"},
            {"do": "add_user", "user": "ann"},
            {"do": "assign", "item": 1, "user": "ann"},
            {"do": "add_label", "item": 1, "label": "outside"},
            {"do": "add_label", "item": 3, "label": "outside"},
            {"do": "close", "item": 2},
            {"do": "set_priority", "item": 3, "priority": 5}]:
        assert tracker.answer(command)["ok"]
    return tracker


def search(tracker, **conditions):
    return tracker.answer({"do": "search", **conditions})


def found(tracker, **conditions):
    return [entry["item"] for entry in search(tracker, **conditions)["items"]]


@pytest.mark.parametrize("conditions, numbers", [
    ({}, [3, 1, 2]),
    ({"text": "door"}, [1, 2]),
    ({"text": "DOOR"}, [1, 2]),
    ({"text": "nt the d"}, [1]),
    ({"text": "window"}, []),
    ({"label": "outside"}, [3, 1]),
    ({"label": " OutSide "}, [3, 1]),
    ({"label": "inside"}, []),
    ({"state": "done"}, [2]),
    ({"assignee": "ann"}, [1]),
    ({"assignee": None}, [3, 2]),
    ({"text": "door", "label": "outside", "state": "open",
      "assignee": "ann"}, [1]),
    ({"text": "door", "label": "outside", "state": "done"}, []),
    ({"first": 2}, [3, 1]),
    ({"text": "door", "first": 1}, [1]),
])
def test_search_meets_all_conditions(tracker, conditions, numbers):
    assert found(tracker, **conditions) == numbers


def test_search_answers_list_entries(tracker):
    assert search(tracker, text="lawn") == {"ok": True, "items": [
        {"item": 3, "title": "Mow the lawn", "state": "open",
         "priority": 5}]}


@pytest.mark.parametrize("conditions", [
    {"text": 5},
    {"text": None},
    {"label": "  "},
    {"assignee": 5},
    {"state": "closed"},
    {"first": 0},
    {"assignee": "bob", "state": "closed"},
    {"assignee": "bob", "first": 0},
])
def test_search_refuses_bad_value(tracker, conditions):
    assert search(tracker, **conditions) == refused("bad_value")


@pytest.mark.parametrize("name", ["bob", "Ann"])
def test_search_for_unknown_user(tracker, name):
    assert search(tracker, assignee=name) == refused("unknown_user")
