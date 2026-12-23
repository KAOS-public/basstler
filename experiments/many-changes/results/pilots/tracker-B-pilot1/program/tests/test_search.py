import pytest

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def stock(run):
    """Three items that differ in title, label, state, assignee and priority."""
    run("add_user", user="ann")
    run("create", title="Paint the Door")
    run("create", title="outdoor lamp")
    run("create", title="Straße")
    run("add_label", item=1, label="outside")
    run("add_label", item=2, label="outside")
    run("assign", item=1, user="ann")
    run("start", item=2)
    run("set_priority", item=3, priority=1)
    return run


def found(run, **conditions):
    answer = run("search", **conditions)
    assert answer["ok"]
    return [entry["item"] for entry in answer["items"]]


@pytest.mark.parametrize("conditions, numbers", [
    ({}, [3, 1, 2]),
    ({"text": "door"}, [1, 2]),
    ({"text": "DOOR"}, [1, 2]),
    ({"text": "STRASSE"}, [3]),
    ({"text": " door"}, [1]),
    ({"text": ""}, [3, 1, 2]),
    ({"label": " Outside "}, [1, 2]),
    ({"label": "out"}, []),
    ({"state": "doing"}, [2]),
    ({"assignee": "ann"}, [1]),
    ({"assignee": None}, [3, 2]),
    ({"text": "door", "label": "outside", "state": "open",
      "assignee": "ann"}, [1]),
    ({"text": "lamp", "assignee": "ann"}, []),
])
def test_items_meet_all_conditions(stock, conditions, numbers):
    assert found(stock, **conditions) == numbers


def test_entries_have_the_form_of_every_list(stock):
    assert stock("search", text="paint") == {"ok": True, "items": [
        {"item": 1, "title": "Paint the Door", "state": "open",
         "priority": 3}]}


@pytest.mark.parametrize("conditions, code", [
    ({"state": "Open"}, "bad_value"),
    ({"label": "  "}, "bad_value"),
    ({"assignee": "Ann"}, "unknown_user"),
    ({"assignee": "bob", "state": "gone"}, "bad_value"),
    ({"assignee": "bob", "label": ""}, "bad_value"),
])
def test_refusals(stock, conditions, code):
    assert stock("search", **conditions) == refused(code)


def test_search_changes_and_journals_nothing(stock):
    before = [(stock("show", item=n), stock("journal", item=n))
              for n in (1, 2, 3)]
    found(stock, text="door", assignee="ann")
    assert before == [(stock("show", item=n), stock("journal", item=n))
                      for n in (1, 2, 3)]
