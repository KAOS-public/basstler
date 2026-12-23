import pytest

from tracker import Tracker


def ok(tracker, do, **fields):
    answer = tracker.handle({"do": do, **fields})
    assert answer["ok"], answer
    return answer


def item_with(tracker, *labels):
    number = ok(tracker, "create", title="t")["item"]
    for label in labels:
        ok(tracker, "add_label", item=number, label=label)
    return number


def labels_of(tracker, number):
    return ok(tracker, "show", item=number)["labels"]


def rename(tracker, label="outside", name="garden", **fields):
    return tracker.handle(
        {"do": "rename_label", "label": label, "name": name, **fields})


def test_renames_on_all_items_in_every_state():
    tracker = Tracker()
    open_item = item_with(tracker, "outside", "zoo")
    done_item = item_with(tracker, "outside")
    other = item_with(tracker, "zoo")
    ok(tracker, "close", item=done_item)
    assert rename(tracker) == {"ok": True}
    assert labels_of(tracker, open_item) == ["garden", "zoo"]
    assert labels_of(tracker, done_item) == ["garden"]
    assert labels_of(tracker, other) == ["zoo"]


def test_item_with_both_has_new_label_once():
    tracker = Tracker()
    number = item_with(tracker, "outside", "garden")
    rename(tracker)
    assert labels_of(tracker, number) == ["garden"]


def test_archived_items_stay_also_when_unarchived():
    tracker = Tracker()
    number = item_with(tracker, "outside")
    ok(tracker, "close", item=number)
    ok(tracker, "archive", item=number)
    assert rename(tracker) == {"ok": True}
    ok(tracker, "unarchive", item=number)
    assert labels_of(tracker, number) == ["outside"]


def test_labels_are_stripped_and_lowered():
    tracker = Tracker()
    number = item_with(tracker, "outside")
    rename(tracker, " OutSide ", " Garden ")
    assert labels_of(tracker, number) == ["garden"]


@pytest.mark.parametrize("label, name", [
    (" ", "garden"), ("outside", ""), ("x" * 13, "a"), ("outside", "x" * 13)])
def test_bad_value_changes_nothing(label, name):
    tracker = Tracker()
    number = item_with(tracker, "outside")
    assert rename(tracker, label, name, by="nobody")["error"] == "bad_value"
    assert labels_of(tracker, number) == ["outside"]


@pytest.mark.parametrize("label, name", [
    ("missing", "garden"), ("outside", "outside")])
def test_accepted_without_a_change(label, name):
    tracker = Tracker()
    number = item_with(tracker, "outside")
    assert rename(tracker, label, name) == {"ok": True}
    assert labels_of(tracker, number) == ["outside"]
    assert len(ok(tracker, "journal", item=number)["entries"]) == 1


def test_journal_and_notices():
    tracker = Tracker()
    ok(tracker, "add_user", user="ann")
    ok(tracker, "add_user", user="bob")
    number = item_with(tracker, "outside")
    ok(tracker, "watch", item=number, user="bob")
    rename(tracker, by="ann")
    assert ok(tracker, "journal", item=number)["entries"][0] == {
        "field": "labels", "from": ["outside"], "to": ["garden"], "by": "ann"}
    assert ok(tracker, "inbox", user="bob")["notices"] == [
        {"item": number, "field": "labels"}]


def test_unknown_by_changes_nothing():
    tracker = Tracker()
    number = item_with(tracker, "outside")
    assert rename(tracker, by="zed")["error"] == "unknown_user"
    assert labels_of(tracker, number) == ["outside"]


def test_needs_a_member_under_protection():
    tracker = Tracker()
    ok(tracker, "add_user", user="ann")
    ok(tracker, "add_user", user="gus")
    ok(tracker, "set_role", user="gus", role="guest")
    number = item_with(tracker, "outside")
    ok(tracker, "protect", on=True, by="ann")
    assert rename(tracker, by="gus")["error"] == "not_allowed"
    assert rename(tracker)["error"] == "not_allowed"
    assert rename(tracker, by="ann") == {"ok": True}
    assert labels_of(tracker, number) == ["garden"]


def test_bulk_cannot_give_it():
    tracker = Tracker()
    answer = tracker.handle({"do": "bulk", "items": [], "change": {
        "do": "rename_label", "label": "a", "name": "b"}})
    assert answer == {"ok": False, "error": "bad_value"}
