"""Renaming a label on all items that have it."""

import pytest

from test_blocking import OK
from test_items import entry, journal, refused, send  # noqa: F401


@pytest.fixture
def two(send):
    """Items 1 and 2, both labelled `outside`; item 2 also `garden`."""
    for number, title in enumerate("ab", start=1):
        send("create", title=title)
        send("add_label", item=number, label="outside")
    send("add_label", item=2, label="garden")
    return send


def rename(send, label="outside", name="garden", **fields):
    return send("rename_label", label=label, name=name, **fields)


def labels(send, *items):
    return [send("show", item=item)["labels"] for item in items]


def test_replaces_on_all_items_and_keeps_it_once(two):
    two("close", item=1)
    assert rename(two) == OK
    assert labels(two, 1, 2) == [["garden"], ["garden"]]
    assert two("journal", item=1)["entries"][0] == entry(
        "labels", ["outside"], ["garden"])
    assert two("journal", item=2)["entries"][0] == entry(
        "labels", ["garden", "outside"], ["garden"])


def test_labels_stay_alphabetical_and_others_stay(two):
    two("add_label", item=1, label="door")
    assert rename(two, name="attic") == OK
    assert labels(two, 1) == [["attic", "door"]]


def test_both_are_trimmed_and_lower_cased(two):
    assert rename(two, " OutSide ", " Yard ") == OK
    assert labels(two, 1) == [["yard"]]


@pytest.mark.parametrize("label, name", [
    ("outside", "Outside "),
    ("absent", "garden"),
    ("x" * 13, "garden"),
])
def test_changes_nothing(two, label, name):
    before = two("journal", item=2)
    assert rename(two, label, name) == OK
    assert labels(two, 1, 2) == [["outside"], ["garden", "outside"]]
    assert two("journal", item=2) == before


@pytest.mark.parametrize("label, name", [
    (" ", "garden"),
    ("outside", " "),
    ("outside", "x" * 13),
    ("absent", "x" * 13),
])
def test_bad_value_comes_before_unknown_user(two, label, name):
    assert rename(two, label, name, by="bob") == refused("bad_value")
    assert labels(two, 1) == [["outside"]]


def test_name_of_12_characters(two):
    assert rename(two, name=" " + "x" * 12 + " ") == OK
    assert labels(two, 1) == [["x" * 12]]


def test_archived_items_stay(two):
    two("close", item=1)
    two("archive", item=1)
    before = two("journal", item=1)
    assert rename(two) == OK
    assert labels(two, 1, 2) == [["outside"], ["garden"]]
    assert two("journal", item=1) == before


def test_protection_needs_a_member(two):
    assert rename(two, by="bob") == refused("unknown_user")
    two("add_user", user="ann")
    two("add_user", user="gus")
    two("set_role", user="gus", role="guest")
    two("protect", on=True, by="ann")
    assert rename(two) == refused("not_allowed")
    assert rename(two, by="gus") == refused("not_allowed")
    assert rename(two, by="ann") == OK
    assert two("journal", item=1)["entries"][0]["by"] == "ann"


def test_watchers_are_told(two):
    two("add_user", user="ann")
    two("watch", item=1, user="ann")
    rename(two)
    assert two("inbox", user="ann")["notices"] == [
        {"item": 1, "field": "labels"}]


def test_not_allowed_in_bulk(two):
    change = {"do": "rename_label", "label": "outside", "name": "garden"}
    assert two("bulk", items=[1], change=change) == refused("bad_value")


def test_journal_is_empty_for_a_new_item(two):
    two("create", title="c")
    rename(two)
    assert two("journal", item=3) == journal()
