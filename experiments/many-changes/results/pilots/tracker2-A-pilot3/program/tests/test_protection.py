import pytest
from test_items import entry, refused

from tracker import Tracker


def give(tracker, do, **fields):
    return tracker.answer({"do": do, **fields})


@pytest.fixture
def tracker():
    """Member ann, guest gus, items 1 and 2; protection is off."""
    tracker = Tracker()
    for command in [
            {"do": "add_user", "user": "ann"},
            {"do": "add_user", "user": "gus"},
            {"do": "set_role", "user": "gus", "role": "guest"},
            {"do": "create", "title": "A"},
            {"do": "create", "title": "B"}]:
        assert tracker.answer(command)["ok"]
    return tracker


@pytest.fixture
def protected(tracker):
    assert give(tracker, "protect", on=True) == {"ok": True}
    return tracker


CHANGING = [
    {"do": "start", "item": 1},
    {"do": "close", "item": 1},
    {"do": "reopen", "item": 1},
    {"do": "archive", "item": 1},
    {"do": "unarchive", "item": 1},
    {"do": "edit", "item": 1, "title": "C"},
    {"do": "set_priority", "item": 1, "priority": 1},
    {"do": "set_parent", "item": 1, "parent": 2},
    {"do": "set_estimate", "item": 1, "hours": 1},
    {"do": "add_label", "item": 1, "label": "x"},
    {"do": "remove_label", "item": 1, "label": "x"},
    {"do": "assign", "item": 1, "user": "ann"},
    {"do": "block", "item": 1, "blocker": 2},
    {"do": "unblock", "item": 1, "blocker": 2},
    {"do": "merge", "item": 1, "into": 2},
    {"do": "add_user", "user": "bob"},
    {"do": "set_role", "user": "gus", "role": "member"},
    {"do": "protect", "on": False},
    {"do": "set_limit", "user": "ann", "limit": 1},
]


@pytest.mark.parametrize("giver", [{}, {"by": "gus"}, {"by": "bob"},
                                   {"by": None}, {"by": 1}, {"by": []}])
@pytest.mark.parametrize("command", CHANGING)
def test_only_a_member_may_change(protected, command, giver):
    assert protected.answer({**command, **giver}) == refused("not_allowed")


def test_refused_command_changes_nothing(protected):
    give(protected, "edit", item=1, title="C", by="gus")
    give(protected, "protect", on=False, by="gus")
    assert give(protected, "show", item=1)["title"] == "A"
    assert give(protected, "edit", item=1, title="C") == refused("not_allowed")


def test_member_may_change_and_switch_off(protected):
    assert give(protected, "start", item=1, by="ann") == {"ok": True}
    assert give(protected, "protect", on=False, by="ann") == {"ok": True}
    assert give(protected, "close", item=1) == {"ok": True}


@pytest.mark.parametrize("giver", ["ann", "gus"])
def test_members_and_guests_may_create(protected, giver):
    assert give(protected, "create", title="C", by=giver)["item"] == 3


@pytest.mark.parametrize("giver", [{}, {"by": "bob"}])
def test_create_needs_a_user(protected, giver):
    answer = give(protected, "create", title="C", **giver)
    assert answer == refused("not_allowed")


@pytest.mark.parametrize("command", [
    {"do": "show", "item": 1}, {"do": "journal", "item": 1}, {"do": "list"},
    {"do": "search"}, {"do": "load", "user": "ann"}])
def test_reading_is_free(protected, command):
    assert protected.answer(command)["ok"]
    assert protected.answer({**command, "by": "gus"})["ok"]


def test_later_command_is_protected(protected):
    protected._commands["later"] = lambda command: {}
    assert give(protected, "later", by="gus") == refused("not_allowed")
    assert give(protected, "later", by="ann") == {"ok": True}


def test_order_of_codes(protected):
    assert give(protected, "nothing") == refused("unknown_command")
    answer = give(protected, "edit", item=9, title=" ")
    assert answer == refused("not_allowed")


def test_set_role_answers_the_role_before(tracker):
    assert give(tracker, "set_role", user="ann", role="guest") == {
        "ok": True, "before": "member"}
    assert give(tracker, "set_role", user="ann", role="member") == {
        "ok": True, "before": "guest"}


@pytest.mark.parametrize("user, role, code", [
    ("ann", "admin", "bad_value"), ("ann", [], "bad_value"),
    (1, "guest", "bad_value"), ("bob", "admin", "bad_value"),
    ("bob", "guest", "unknown_user")])
def test_set_role_refusals(tracker, user, role, code):
    assert give(tracker, "set_role", user=user, role=role) == refused(code)


@pytest.mark.parametrize("on", [1, "true", None])
def test_protect_takes_only_true_or_false(tracker, on):
    assert give(tracker, "protect", on=on) == refused("bad_value")


def test_name_of_the_giver_must_be_text(tracker):
    assert give(tracker, "edit", item=1, title="C", by=1) == refused(
        "bad_value")
    assert give(tracker, "show", item=1)["title"] == "A"


def test_journal_names_who_gave_the_command(tracker):
    give(tracker, "set_priority", item=1, priority=1, by="ann")
    give(tracker, "set_priority", item=1, priority=2)
    assert give(tracker, "journal", item=1)["entries"] == [
        entry("priority", 1, 2), entry("priority", 3, 1, by="ann")]


def test_journal_names_who_caused_a_reopening(tracker):
    give(tracker, "close", item=1)
    give(tracker, "set_parent", item=2, parent=1, by="gus")
    assert give(tracker, "journal", item=1)["entries"][0] == entry(
        "state", "done", "open", by="gus")
