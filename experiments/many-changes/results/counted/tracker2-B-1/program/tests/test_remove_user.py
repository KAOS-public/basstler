import pytest

from tracker import Tracker

OK = {"ok": True}


def run(tracker, do, **fields):
    return tracker.handle({"do": do, **fields})


def error(code):
    return {"ok": False, "error": code}


def shown(tracker, item, field):
    return run(tracker, "show", item=item)[field]


def inbox(tracker, user):
    return run(tracker, "inbox", user=user)["notices"]


@pytest.fixture
def tracker():
    """Items 1 (doing), 2 (done, archived) and 3 (done) are ann's."""
    tracker = Tracker()
    for user in ("ann", "bob"):
        run(tracker, "add_user", user=user)
    for number in (1, 2, 3):
        run(tracker, "create", title="t")
        run(tracker, "assign", item=number, user="ann")
    run(tracker, "start", item=1)
    for number in (2, 3):
        run(tracker, "close", item=number)
    run(tracker, "archive", item=2)
    return tracker


def test_items_go_to_nobody_except_archived_ones(tracker):
    run(tracker, "watch", item=1, user="bob")
    assert run(tracker, "remove_user", user=" ann ", by="bob") == OK
    assert [shown(tracker, n, "assignee") for n in (1, 2, 3)] == [
        None, "ann", None]
    assert shown(tracker, 1, "state") == "doing"
    entries = run(tracker, "journal", item=1)["entries"]
    assert entries[0] == {
        "field": "assignee", "from": "ann", "to": None, "by": "bob"}
    assert inbox(tracker, "bob") == []
    assert run(tracker, "load", user="ann") == error("unknown_user")


def test_other_watchers_are_told(tracker):
    run(tracker, "watch", item=3, user="bob")
    run(tracker, "remove_user", user="ann")
    assert inbox(tracker, "bob") == [{"item": 3, "field": "assignee"}]


def test_new_user_of_the_name_has_nothing_of_the_old_one(tracker):
    run(tracker, "set_role", user="ann", role="guest")
    run(tracker, "set_limit", user="ann", limit=0)
    run(tracker, "watch", item=1, user="ann")
    run(tracker, "set_priority", item=1, priority=5)
    run(tracker, "remove_user", user="ann")
    assert run(tracker, "add_user", user="ann") == OK
    assert inbox(tracker, "ann") == []
    run(tracker, "set_priority", item=1, priority=4)
    assert inbox(tracker, "ann") == []
    assert run(tracker, "set_role", user="ann", role="member") == {
        "ok": True, "before": "member"}
    assert run(tracker, "set_limit", user="ann", limit=None) == {
        "ok": True, "before": None}
    assert run(tracker, "search", assignee="ann")["items"] == []


@pytest.mark.parametrize("added_again", [False, True])
def test_unarchived_item_loses_the_removed_assignee(tracker, added_again):
    run(tracker, "remove_user", user="ann")
    if added_again:
        run(tracker, "add_user", user="ann")
    assert run(tracker, "unarchive", item=2) == OK
    assert shown(tracker, 2, "assignee") is None
    entries = run(tracker, "journal", item=2, first=2)["entries"]
    assert [entry["field"] for entry in entries] == ["archived", "assignee"]


def test_only_the_first_unarchiving_clears(tracker):
    run(tracker, "remove_user", user="ann")
    run(tracker, "unarchive", item=2)
    run(tracker, "assign", item=2, user="bob")
    run(tracker, "archive", item=2)
    run(tracker, "unarchive", item=2)
    assert shown(tracker, 2, "assignee") == "bob"


def test_refused_bulk_unarchive_is_undone(tracker):
    run(tracker, "remove_user", user="ann")
    answer = run(
        tracker, "bulk", items=[2, 9], change={"do": "unarchive"})
    assert answer == {"ok": False, "error": "unknown_item", "item": 9}
    assert shown(tracker, 2, "assignee") == "ann"
    run(tracker, "unarchive", item=2)
    assert shown(tracker, 2, "assignee") is None


def test_refusals_change_nothing(tracker):
    run(tracker, "watch", item=1, user="ann")
    run(tracker, "set_priority", item=1, priority=5)
    notices = inbox(tracker, "ann")
    assert run(tracker, "remove_user", user=" ") == error("bad_value")
    assert run(tracker, "remove_user", user="eve") == error("unknown_user")
    assert run(tracker, "remove_user", user="ann", by="eve") == error(
        "unknown_user")
    assert inbox(tracker, "ann") == notices != []
    assert shown(tracker, 1, "assignee") == "ann"
    assert run(tracker, "bulk", items=[], change={"do": "remove_user"}) == (
        error("bad_value"))


def test_protection(tracker):
    run(tracker, "set_role", user="bob", role="guest")
    run(tracker, "protect", on=True)
    for by in (None, "bob"):
        assert run(tracker, "remove_user", user="bob", by=by) == error(
            "not_allowed")
    assert run(tracker, "remove_user", user="ann", by="ann") == OK
