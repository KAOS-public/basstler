import pytest

from test_items import OK, refused, send  # noqa: F401


def found(send, **conditions):
    answer = send("search", **conditions)
    assert answer["ok"], answer
    return [item["item"] for item in answer["items"]]


@pytest.fixture
def house(send):
    send("add_user", user="ann")
    send("create", title="Paint the Door")
    send("create", title="Fix the doorbell")
    send("create", title="Fix the roof")
    for number in (1, 3):
        send("add_label", item=number, label="Outside")
    send("assign", item=1, user="ann")
    send("close", item=2)
    return send


@pytest.mark.parametrize("conditions, numbers", [
    ({}, [1, 2, 3]),
    ({"text": "door"}, [1, 2]),
    ({"text": " DOOR "}, [1, 2]),
    ({"text": "window"}, []),
    ({"label": " OUTSIDE "}, [1, 3]),
    ({"label": "inside"}, []),
    ({"state": "done"}, [2]),
    ({"assignee": " ann "}, [1]),
    ({"assignee": None}, [2, 3]),
    ({"text": "door", "label": "outside", "state": "open",
      "assignee": "ann"}, [1]),
    ({"text": "fix", "assignee": None, "state": "open"}, [3]),
])
def test_items_meet_all_conditions(house, conditions, numbers):
    assert found(house, **conditions) == numbers


def test_answer_has_the_items_as_list_does(house):
    assert house("search") == house("list")


def test_sorted_by_priority_and_shortened_by_first(house):
    house("set_priority", item=3, priority=5)
    assert found(house) == [3, 1, 2]
    assert found(house, text="the", first=2) == [3, 1]


def test_case_is_ignored_beyond_ascii(send):
    send("create", title="Straße fegen")
    assert found(send, text="STRASSE") == [1]


@pytest.mark.parametrize("conditions", [
    {"text": ""}, {"text": "  "}, {"text": None}, {"text": 1},
    {"label": ""}, {"label": None}, {"state": "gone"}, {"state": None},
    {"assignee": ""}, {"assignee": 1}, {"first": 0},
])
def test_bad_values(send, conditions):
    assert send("search", **conditions) == refused("bad_value")


def test_unknown_user(send):
    assert send("search", assignee="bob") == refused("unknown_user")


@pytest.mark.parametrize("bad", [
    {"text": " "}, {"label": 1}, {"state": "gone"}, {"first": 0}])
def test_bad_value_comes_before_unknown_user(send, bad):
    assert send("search", assignee="bob", **bad) == refused("bad_value")


def test_search_changes_nothing(house):
    before = house("list")
    entries = house("journal", item=1)
    assert house("search", text="door")["ok"]
    assert house("list") == before
    assert house("journal", item=1) == entries
    assert house("add_user", user="bob") == OK
