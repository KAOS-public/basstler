import pytest

from helpers import refused, run


def rename(tracker, label="outside", name="garden", **fields):
    return tracker.handle(
        {"do": "rename_label", "label": label, "name": name, **fields})


def labels(tracker, item=1):
    return run(tracker, "show", item)["labels"]


def entries(tracker, item=1):
    return run(tracker, "journal", item)["entries"]


@pytest.fixture
def labelled(tracker):
    """Items 1 and 2 have the label `outside`, item 3 does not."""
    tracker.handle({"do": "create", "title": "Paint the fence"})
    tracker.handle({"do": "create", "title": "Paint the wall"})
    run(tracker, "add_label", 1, label="outside")
    run(tracker, "add_label", 2, label="outside")
    run(tracker, "add_label", 2, label="wood")
    run(tracker, "add_label", 3, label="inside")
    return tracker


def test_renames_on_all_items_that_have_it(labelled):
    before = entries(labelled, 3)
    assert rename(labelled) == {"ok": True}
    assert labels(labelled, 1) == ["garden"]
    assert labels(labelled, 2) == ["garden", "wood"]
    assert labels(labelled, 3) == ["inside"]
    assert entries(labelled, 3) == before


def test_labels_are_cleaned(labelled):
    assert rename(labelled, " OUTSIDE ", "  Garden\t") == {"ok": True}
    assert labels(labelled) == ["garden"]


def test_new_label_that_is_there_is_kept_once(labelled):
    assert rename(labelled, "wood", "outside") == {"ok": True}
    assert labels(labelled, 2) == ["outside"]


@pytest.mark.parametrize("label, name", [
    ("outside", "Outside"),
    ("missing", "garden"),
    ("much too long a label", "garden"),
])
def test_rename_without_effect(labelled, label, name):
    before = entries(labelled)
    assert rename(labelled, label, name) == {"ok": True}
    assert labels(labelled) == ["outside"]
    assert entries(labelled) == before


def test_archived_items_stay_as_they_are(labelled):
    run(labelled, "close", 1)
    run(labelled, "archive", 1)
    assert rename(labelled) == {"ok": True}
    assert labels(labelled, 1) == ["outside"]
    assert labels(labelled, 2) == ["garden", "wood"]


@pytest.mark.parametrize("label, name", [
    (" ", "garden"),
    ("outside", " "),
    ("outside", "a" * 13),
    ("missing", "a" * 13),
])
def test_bad_value(labelled, label, name):
    assert rename(labelled, label, name) == refused("bad_value")
    assert labels(labelled) == ["outside"]


def test_is_journalled_and_noticed_by_watchers(labelled):
    labelled.handle({"do": "add_user", "user": "ann"})
    run(labelled, "watch", user="ann")
    rename(labelled, by="bob")
    assert entries(labelled)[0] == {
        "field": "labels", "from": ["outside"], "to": ["garden"], "by": "bob"}
    assert labelled.handle({"do": "inbox", "user": "ann"})["notices"] == [
        {"item": 1, "field": "labels"}]


def test_protection_allows_members_only(labelled):
    for user in ("ann", "gus"):
        labelled.handle({"do": "add_user", "user": user})
    labelled.handle({"do": "set_role", "user": "gus", "role": "guest"})
    labelled.handle({"do": "protect", "on": True, "by": "ann"})
    assert rename(labelled, by="gus") == refused("not_allowed")
    assert labels(labelled) == ["outside"]
    assert rename(labelled, by="ann") == {"ok": True}


def test_cannot_be_given_by_bulk(labelled):
    change = {"do": "rename_label", "label": "outside", "name": "garden"}
    answer = labelled.handle({"do": "bulk", "items": [1], "change": change})
    assert answer == refused("bad_value")
