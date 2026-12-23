import pytest

from helpers import refused, run


@pytest.fixture
def archived(tracker):
    """Item 1 is done and archived; item 2 is open and loose."""
    tracker.handle({"do": "create", "title": "Loose"})
    tracker.handle({"do": "add_user", "user": "ann"})
    run(tracker, "close")
    assert run(tracker, "archive") == {"ok": True}
    return tracker


def listed(tracker, do="list", **conditions):
    answer = tracker.handle({"do": do, **conditions})
    return [item["item"] for item in answer["items"]]


def snapshot(tracker):
    """Return all that `show` and `journal` give for every item."""
    return [(run(tracker, "show", number), run(tracker, "journal", number))
            for number in tracker._items]


def assert_refused(tracker, command, code="archived"):
    before = snapshot(tracker)
    assert tracker.handle(command) == refused(code)
    assert snapshot(tracker) == before


def test_archive_and_unarchive_are_shown_and_journalled(archived):
    assert run(archived, "show")["archived"] is True
    assert run(archived, "unarchive") == {"ok": True}
    assert run(archived, "show")["archived"] is False
    assert run(archived, "journal")["entries"][:2] == [
        {"field": "archived", "from": True, "to": False, "by": None},
        {"field": "archived", "from": False, "to": True, "by": None},
    ]


@pytest.mark.parametrize("do", ["archive", "unarchive"])
def test_wrong_state(tracker, do):
    assert_refused(tracker, {"do": do, "item": 1}, "wrong_state")


@pytest.mark.parametrize("do", ["archive", "unarchive"])
def test_unknown_item(tracker, do):
    assert_refused(tracker, {"do": do, "item": 9}, "unknown_item")


@pytest.mark.parametrize("do, conditions", [
    ("list", {}),
    ("list", {"state": "done"}),
    ("search", {}),
    ("search", {"text": "door"}),
])
def test_archived_item_is_not_listed(archived, do, conditions):
    assert 1 not in listed(archived, do, **conditions)
    run(archived, "unarchive")
    assert 1 in listed(archived, do, **conditions)


@pytest.mark.parametrize("command", [
    {"do": "archive", "item": 1},
    {"do": "start", "item": 1},
    {"do": "close", "item": 1},
    {"do": "reopen", "item": 1},
    {"do": "set_priority", "item": 1, "priority": 3},
    {"do": "edit", "item": 1, "title": "Paint the door"},
    {"do": "add_label", "item": 1, "label": "outside"},
    {"do": "remove_label", "item": 1, "label": "outside"},
    {"do": "assign", "item": 1, "user": None},
    {"do": "block", "item": 1, "blocker": 2},
    {"do": "block", "item": 2, "blocker": 1},
    {"do": "unblock", "item": 1, "blocker": 2},
    {"do": "unblock", "item": 2, "blocker": 1},
    {"do": "set_parent", "item": 1, "parent": None},
    {"do": "set_parent", "item": 2, "parent": 1},
    {"do": "set_parent", "item": 1, "parent": 1},
    {"do": "create", "title": "Part", "parent": 1},
])
def test_command_naming_an_archived_item_is_refused(archived, command):
    assert_refused(archived, command)
    assert listed(archived) == [2]


@pytest.mark.parametrize("command, code", [
    ({"do": "set_priority", "item": 1, "priority": 9}, "bad_value"),
    ({"do": "block", "item": 1, "blocker": 9}, "unknown_item"),
    ({"do": "set_parent", "item": 1, "parent": 9}, "unknown_item"),
    ({"do": "assign", "item": 1, "user": "bob"}, "unknown_user"),
])
def test_errors_that_come_before_archived(archived, command, code):
    assert_refused(archived, command, code)


@pytest.fixture
def family(tracker):
    """Item 3 is in 2, which is in 1; all are done and 1 is archived."""
    for parent, title in enumerate(["Two", "Three"], start=1):
        tracker.handle({"do": "create", "title": title, "parent": parent})
    for number in (3, 2, 1):
        run(tracker, "close", number)
    run(tracker, "archive")
    tracker.handle({"do": "create", "title": "Loose"})
    return tracker


@pytest.mark.parametrize("command", [
    {"do": "reopen", "item": 2},
    {"do": "reopen", "item": 3},
    {"do": "create", "title": "New", "parent": 3},
    {"do": "set_parent", "item": 4, "parent": 2},
])
def test_command_that_would_open_an_archived_item_is_refused(family, command):
    assert_refused(family, command)
    assert len(listed(family)) == 3


def test_wrong_state_when_nothing_would_change(family):
    assert_refused(family, {"do": "start", "item": 2}, "wrong_state")


def test_part_of_an_archived_item_can_be_changed(family):
    assert run(family, "edit", 2, title="Still two")["ok"]
    assert run(family, "set_parent", 2, parent=None)["ok"]
    assert run(family, "reopen", 3)["ok"]


def test_later_commands_cannot_change_an_archived_item(archived):
    def meddle(command):
        archived._items[1]["title"] = "Changed"
        archived._users["eve"] = "member"
        return {}

    archived._commands["meddle"] = meddle
    assert_refused(archived, {"do": "meddle"})
    assert archived.handle({"do": "add_user", "user": "eve"}) == {"ok": True}


def test_archived_blocker_counts_as_done(tracker):
    tracker.handle({"do": "create", "title": "Waiting"})
    run(tracker, "block", 2, blocker=1)
    run(tracker, "close")
    run(tracker, "archive")
    assert run(tracker, "close", 2) == {"ok": True}
    assert run(tracker, "show", 2)["blocked_by"] == [1]
