import pytest
from conftest import refused


@pytest.fixture
def items(run):
    run("add_user", user="ann")
    for title in ["Paint the DOOR", "Fix doorbell", "Mow lawn"]:
        run("create", title=title)
    run("add_label", item=1, label="outside")
    run("add_label", item=3, label="outside")
    run("assign", item=1, user="ann")
    run("start", item=3)


def found(run, **conditions):
    answer = run("search", **conditions)
    assert answer["ok"]
    return [item["item"] for item in answer["items"]]


@pytest.mark.usefixtures("items")
@pytest.mark.parametrize("conditions, numbers", [
    ({}, [1, 2, 3]),
    ({"text": "door"}, [1, 2]),
    ({"text": "OR"}, [1, 2]),
    ({"text": "door "}, []),
    ({"text": ""}, [1, 2, 3]),
    ({"text": "window"}, []),
    ({"label": " OutSide "}, [1, 3]),
    ({"label": "a" * 13}, []),
    ({"state": "doing"}, [3]),
    ({"assignee": " ann "}, [1]),
    ({"assignee": None}, [2, 3]),
    ({"text": "door", "label": "outside", "state": "open",
      "assignee": "ann"}, [1]),
    ({"label": "outside", "assignee": None}, [3]),
    ({"text": "door", "state": "doing"}, []),
])
def test_search_meets_all_conditions_given(run, conditions, numbers):
    assert found(run, **conditions) == numbers


@pytest.mark.usefixtures("items")
def test_search_shows_and_sorts_items_as_every_list_does(run):
    run("set_priority", item=2, priority=5)
    assert run("search", text="door", first=1) == {"ok": True, "items": [
        {"item": 2, "title": "Fix doorbell", "state": "open", "priority": 5},
    ]}
    assert found(run, text="door") == [2, 1]


@pytest.mark.parametrize("conditions", [
    {"label": " "},
    {"state": "closed"},
    {"state": None},
    {"first": 0},
])
def test_bad_value_comes_before_unknown_user(run, conditions):
    assert run("search", assignee="bob", **conditions) == refused("bad_value")


@pytest.mark.parametrize("name", ["bob", "Ann", ""])
@pytest.mark.usefixtures("items")
def test_search_for_unknown_user(run, name):
    assert run("search", assignee=name) == refused("unknown_user")
