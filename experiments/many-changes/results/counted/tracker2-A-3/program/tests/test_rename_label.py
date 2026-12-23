import pytest

from test_items import OK, entry, journal, refused, send  # noqa: F401


@pytest.fixture
def labeled(send):
    """Items 1 and 2 are labeled outside, item 3 is labeled inside."""
    for number, label in enumerate(("outside", "outside", "inside"), 1):
        send("create", title="Door")
        send("add_label", item=number, label=label)
    return send


def rename(send, label="outside", name="garden", **fields):
    return send("rename_label", label=label, name=name, **fields)


def labels(send, number):
    return send("show", item=number)["labels"]


def test_replaces_the_label_on_all_items_that_have_it(labeled):
    assert rename(labeled) == OK
    assert [labels(labeled, n) for n in (1, 2, 3)] == [
        ["garden"], ["garden"], ["inside"]]
    assert journal(labeled, 1)[0] == entry("labels", ["outside"], ["garden"])
    assert len(journal(labeled, 3)) == 1


def test_item_with_the_new_label_has_it_once(labeled):
    labeled("add_label", item=1, label="garden")
    labeled("add_label", item=1, label="attic")
    assert rename(labeled) == OK
    assert labels(labeled, 1) == ["attic", "garden"]


def test_archived_items_stay_as_they_are(labeled):
    labeled("close", item=1)
    labeled("archive", item=1)
    before = labeled("show", item=1), journal(labeled, 1)
    assert rename(labeled) == OK
    assert (labeled("show", item=1), journal(labeled, 1)) == before
    assert labels(labeled, 2) == ["garden"]


def test_done_items_are_renamed(labeled):
    labeled("close", item=1)
    rename(labeled)
    assert labels(labeled, 1) == ["garden"]


def test_labels_are_read_like_all_labels(labeled):
    assert rename(labeled, " OutSide ", " Garden ") == OK
    assert labels(labeled, 1) == ["garden"]


@pytest.mark.parametrize("label, name", [
    ("outside", " Outside "), ("unused", "garden")])
def test_nothing_to_change(labeled, label, name):
    before = labeled("show", item=1), journal(labeled, 1)
    assert rename(labeled, label, name) == OK
    assert (labeled("show", item=1), journal(labeled, 1)) == before


@pytest.mark.parametrize("label, name", [
    (" ", "garden"), (None, "garden"), ("outside", ""), ("outside", 1)])
def test_bad_value(labeled, label, name):
    assert rename(labeled, label, name) == refused("bad_value")
    assert labels(labeled, 1) == ["outside"]


def test_watchers_are_told(labeled):
    labeled("add_user", user="ann")
    labeled("watch", user="ann", item=2)
    rename(labeled)
    assert labeled("inbox", user="ann")["notices"] == [
        {"item": 2, "field": "labels"}]
