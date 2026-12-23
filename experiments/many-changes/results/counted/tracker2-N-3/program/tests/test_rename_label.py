"""Requirement 21: renaming labels."""
import pytest

OK = {"ok": True}


@pytest.fixture
def three(run):
    for title in ("a", "b", "c"):
        run("create", title=title)
    run("add_label", item=1, label="outside")
    run("add_label", item=1, label="door")
    run("add_label", item=2, label="outside")
    run("add_label", item=2, label="garden")
    run("add_label", item=3, label="door")
    return run


def all_labels(run):
    return [run("show", item=number)["labels"] for number in (1, 2, 3)]


UNCHANGED = [["door", "outside"], ["garden", "outside"], ["door"]]


def test_renames_on_all_items_that_have_it(three):
    assert three("rename_label", label="outside", name="garden") == OK
    assert all_labels(three) == [["door", "garden"], ["garden"], ["door"]]


def test_both_labels_are_cleaned(three):
    assert three("rename_label", label=" OUTSIDE ", name="\tAttic\n") == OK
    assert all_labels(three) == [
        ["attic", "door"], ["attic", "garden"], ["door"]]


@pytest.mark.parametrize("label, name", [
    ("unused", "garden"), ("outside", "Outside")])
def test_renaming_that_changes_nothing(three, label, name):
    before = three("journal", item=1)
    assert three("rename_label", label=label, name=name) == OK
    assert all_labels(three) == UNCHANGED
    assert three("journal", item=1) == before


@pytest.mark.parametrize("field", ["label", "name"])
@pytest.mark.parametrize("bad", ["", " \t", "x" * 13])
def test_bad_label(three, field, bad):
    fields = {"label": "outside", "name": "garden", field: bad}
    answer = three("rename_label", **fields)
    assert answer == {"ok": False, "error": "bad_value"}
    assert all_labels(three) == UNCHANGED


def test_archived_items_stay_as_they_are(three):
    three("close", item=1)
    three("archive", item=1)
    before = three("journal", item=1)
    assert three("rename_label", label="outside", name="attic") == OK
    assert all_labels(three) == [
        ["door", "outside"], ["attic", "garden"], ["door"]]
    assert three("journal", item=1) == before


def test_changes_are_journalled_and_watchers_told(three):
    three("add_user", user="ann")
    three("add_user", user="bob")
    for number in (1, 2, 3):
        three("watch", item=number, user="ann")
    three("rename_label", label="outside", name="garden", by="bob")
    assert three("journal", item=2)["entries"][0] == {
        "field": "labels", "from": ["garden", "outside"], "to": ["garden"],
        "by": "bob"}
    assert three("inbox", user="ann")["notices"] == [
        {"item": 1, "field": "labels"}, {"item": 2, "field": "labels"}]


@pytest.mark.parametrize("by", [None, "gus"])
def test_protected(three, by):
    three("add_user", user="gus")
    three("set_role", user="gus", role="guest")
    three("protect", on=True)
    answer = three("rename_label", label="outside", name="attic", by=by)
    assert answer == {"ok": False, "error": "not_allowed"}
    assert all_labels(three) == UNCHANGED


def test_unknown_sender(three):
    answer = three("rename_label", label="outside", name="attic", by="eve")
    assert answer == {"ok": False, "error": "unknown_user"}
    assert all_labels(three) == UNCHANGED


def test_cannot_be_given_in_bulk(three):
    change = {"do": "rename_label", "label": "outside", "name": "attic"}
    answer = three("bulk", items=[1], change=change)
    assert answer == {"ok": False, "error": "bad_value"}
    assert all_labels(three) == UNCHANGED
