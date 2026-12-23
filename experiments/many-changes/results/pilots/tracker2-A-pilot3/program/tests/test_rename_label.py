import pytest
from test_items import entry, refused
from test_protection import give

from tracker import Tracker


def rename(tracker, label="outside", name="garden", **fields):
    return give(tracker, "rename_label", label=label, name=name, **fields)


def labels(tracker, number):
    return give(tracker, "show", item=number)["labels"]


def journal(tracker, number):
    return give(tracker, "journal", item=number)["entries"]


@pytest.fixture
def tracker():
    """Item 1 is outside, 2 is outside and garden, 3 is paint."""
    tracker = Tracker()
    for title in "ABC":
        assert give(tracker, "create", title=title)["ok"]
    for number, label in [(1, "outside"), (1, "urgent"), (2, "outside"),
                          (2, "garden"), (3, "paint")]:
        assert give(tracker, "add_label", item=number, label=label)["ok"]
    return tracker


def test_replaces_the_label_on_all_items(tracker):
    assert rename(tracker) == {"ok": True}
    assert labels(tracker, 1) == ["garden", "urgent"]
    assert labels(tracker, 2) == ["garden"]
    assert labels(tracker, 3) == ["paint"]


def test_done_items_are_renamed(tracker):
    give(tracker, "close", item=1)
    assert rename(tracker) == {"ok": True}
    assert labels(tracker, 1) == ["garden", "urgent"]


def test_archived_items_stay(tracker):
    give(tracker, "close", item=1)
    give(tracker, "archive", item=1)
    before = journal(tracker, 1)
    assert rename(tracker) == {"ok": True}
    assert labels(tracker, 1) == ["outside", "urgent"]
    assert journal(tracker, 1) == before
    assert labels(tracker, 2) == ["garden"]


def test_labels_are_trimmed_and_lower_cased(tracker):
    assert rename(tracker, " OutSide ", "\tGarden\n") == {"ok": True}
    assert labels(tracker, 1) == ["garden", "urgent"]


@pytest.mark.parametrize("label, name", [
    ("inside", "garden"), ("outside", " Outside ")])
def test_rename_without_effect(tracker, label, name):
    before = journal(tracker, 1)
    assert rename(tracker, label, name) == {"ok": True}
    assert labels(tracker, 1) == ["outside", "urgent"]
    assert labels(tracker, 3) == ["paint"]
    assert journal(tracker, 1) == before


@pytest.mark.parametrize("label, name", [("  ", "garden"), ("outside", "")])
def test_empty_label_is_refused(tracker, label, name):
    assert rename(tracker, label, name) == refused("bad_value")
    assert labels(tracker, 1) == ["outside", "urgent"]


def test_journal_and_notices(tracker):
    give(tracker, "add_user", user="ann")
    give(tracker, "watch", item=2, user="ann")
    assert rename(tracker, by="bob") == {"ok": True}
    assert journal(tracker, 2)[0] == entry(
        "labels", ["garden", "outside"], ["garden"], by="bob")
    assert give(tracker, "inbox", user="ann")["notices"] == [
        {"item": 2, "field": "labels"}]


def test_protection(tracker):
    give(tracker, "add_user", user="ann")
    give(tracker, "add_user", user="gus")
    give(tracker, "set_role", user="gus", role="guest")
    give(tracker, "protect", on=True, by="ann")
    for giver in ({}, {"by": "gus"}):
        assert rename(tracker, **giver) == refused("not_allowed")
    assert rename(tracker, by="ann") == {"ok": True}


def test_cannot_be_given_by_bulk(tracker):
    change = {"do": "rename_label", "label": "outside", "name": "garden"}
    answer = give(tracker, "bulk", items=[1], change=change)
    assert answer == refused("bad_value")
    assert labels(tracker, 1) == ["outside", "urgent"]
