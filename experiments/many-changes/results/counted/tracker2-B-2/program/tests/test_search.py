"""The search command."""

import pytest

from test_items import refused, send  # noqa: F401


@pytest.fixture
def tracker(send):
    """A program with three items that differ in what search looks at."""
    for title in ("Paint the Front Door", "Fix doorbell", "Mow lawn"):
        send("create", title=title)
    send("add_user", user="ann")
    send("add_label", item=1, label="outside")
    send("add_label", item=3, label="outside")
    send("assign", item=1, user="ann")
    send("start", item=2)
    send("set_priority", item=3, priority=5)
    return send


def found(tracker, conditions):
    return [item["item"] for item in tracker("search", **conditions)["items"]]


@pytest.mark.parametrize(
    "conditions, numbers",
    [
        ({}, [3, 1, 2]),
        ({"text": "door"}, [1, 2]),
        ({"text": "DOOR"}, [1, 2]),
        ({"text": "nt the fr"}, [1]),
        ({"text": "door "}, []),
        ({"text": ""}, [3, 1, 2]),
        ({"text": "window"}, []),
        ({"label": " OutSide "}, [3, 1]),
        ({"label": "out"}, []),
        ({"label": "x" * 13}, []),
        ({"state": "doing"}, [2]),
        ({"state": "done"}, []),
        ({"assignee": " ann "}, [1]),
        ({"assignee": None}, [3, 2]),
        ({"text": "door", "label": "outside", "state": "open",
          "assignee": "ann"}, [1]),
        ({"text": "door", "assignee": None}, [2]),
        ({"label": "outside", "state": "doing"}, []),
        ({"first": 2}, [3, 1]),
        ({"text": "door", "first": 1.0}, [1]),
    ],
)
def test_search_finds(tracker, conditions, numbers):
    assert found(tracker, conditions) == numbers


def test_items_have_the_form_of_list(tracker):
    assert tracker("search") == tracker("list")


@pytest.mark.parametrize(
    "conditions, error",
    [
        ({"label": "  "}, "bad_value"),
        ({"state": None}, "bad_value"),
        ({"state": ""}, "bad_value"),
        ({"state": "Open"}, "bad_value"),
        ({"first": 0}, "bad_value"),
        ({"assignee": "bob"}, "unknown_user"),
        ({"assignee": "Ann"}, "unknown_user"),
        ({"assignee": " "}, "unknown_user"),
        ({"assignee": "bob", "text": "window"}, "unknown_user"),
        ({"assignee": "bob", "label": " "}, "bad_value"),
        ({"assignee": "bob", "state": "no"}, "bad_value"),
        ({"assignee": "bob", "first": 0}, "bad_value"),
    ],
)
def test_search_refuses(tracker, conditions, error):
    assert tracker("search", **conditions) == refused(error)
