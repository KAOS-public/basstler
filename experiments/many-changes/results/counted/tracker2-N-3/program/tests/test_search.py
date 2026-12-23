"""Requirement 9: search."""
import pytest


@pytest.fixture
def filled(run):
    """Three items that differ in all that can be searched for."""
    run("add_user", user="ann")
    for title in ["Paint the DOOR", "Outdoor lamp", "Window"]:
        run("create", title=title)
    run("add_label", item=1, label="outside")
    run("add_label", item=3, label="outside")
    run("assign", item=1, user="ann")
    run("assign", item=3, user="ann")
    run("start", item=3)
    return run


def found(run, **fields):
    return [entry["item"] for entry in run("search", **fields)["items"]]


def refused(code):
    return {"ok": False, "error": code}


@pytest.mark.parametrize("conditions, numbers", [
    ({}, [1, 2, 3]),
    ({"text": "door"}, [1, 2]),
    ({"text": "dOOr"}, [1, 2]),
    ({"text": " door"}, [1]),
    ({"text": ""}, [1, 2, 3]),
    ({"text": "roof"}, []),
    ({"label": " OUTSIDE "}, [1, 3]),
    ({"label": "out"}, []),
    ({"state": "open"}, [1, 2]),
    ({"state": "done"}, []),
    ({"assignee": " ann "}, [1, 3]),
    ({"assignee": None}, [2]),
    ({"text": "door", "label": "outside", "state": "open",
      "assignee": "ann"}, [1]),
    ({"label": "outside", "state": "doing"}, [3]),
    ({"text": "door", "assignee": None}, [2])])
def test_all_conditions_must_be_met(filled, conditions, numbers):
    assert found(filled, **conditions) == numbers


def test_answer_is_a_list_of_items_by_priority(filled):
    filled("set_priority", item=2, priority=5)
    assert filled("search", text="door") == {"ok": True, "items": [
        {"item": 2, "title": "Outdoor lamp", "state": "open", "priority": 5},
        {"item": 1, "title": "Paint the DOOR", "state": "open",
         "priority": 3}]}


def test_first(filled):
    assert found(filled, text="door", first=1) == [1]
    assert filled("search", first=0) == refused("bad_value")


def test_unknown_user(filled):
    assert filled("search", assignee="bob") == refused("unknown_user")


@pytest.mark.parametrize("fields", [
    {"state": "closed"},
    {"label": " "},
    {"label": "x" * 13},
    {"assignee": ""},
    {"assignee": "x" * 13},
    {"first": 0}])
def test_bad_value_comes_before_unknown_user(filled, fields):
    command = {"assignee": "bob", **fields}
    assert filled("search", **command) == refused("bad_value")


def test_search_changes_nothing(filled):
    before = filled("journal", item=1)
    filled("search", text="door", assignee="ann")
    assert filled("journal", item=1) == before
