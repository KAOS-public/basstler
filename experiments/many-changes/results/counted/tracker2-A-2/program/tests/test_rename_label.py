import pytest

from test_items import refused
from tracker import Tracker


def do(tracker, name_of_command, **values):
    return tracker.handle({"do": name_of_command, **values})


def rename(tracker, label="outside", name="garden", **values):
    return do(tracker, "rename_label", label=label, name=name, **values)


def labels(tracker, item):
    return do(tracker, "show", item=item)["labels"]


def entries(tracker, item):
    return do(tracker, "journal", item=item)["entries"]


@pytest.fixture
def tracker():
    """Item 1 is outside, 2 is outside and garden, 3 is wood; ann exists."""
    tracker = Tracker()
    for title in "abc":
        do(tracker, "create", title=title)
    for item, label in [(1, "outside"), (2, "outside"), (2, "garden"),
                        (3, "wood")]:
        do(tracker, "add_label", item=item, label=label)
    do(tracker, "add_user", user="ann")
    return tracker


def test_replaces_the_label_on_all_items(tracker):
    assert rename(tracker) == {"ok": True}
    assert [labels(tracker, n) for n in (1, 2, 3)] == [
        ["garden"], ["garden"], ["wood"]]


def test_labels_are_normalized(tracker):
    assert rename(tracker, " OutSide ", " Yard ") == {"ok": True}
    assert labels(tracker, 1) == ["yard"]


@pytest.mark.parametrize("label, name", [
    ("outside", "Outside"), ("inside", "garden"),
])
def test_nothing_to_change(tracker, label, name):
    before = [entries(tracker, n) for n in (1, 2, 3)]
    assert rename(tracker, label, name) == {"ok": True}
    assert [entries(tracker, n) for n in (1, 2, 3)] == before
    assert labels(tracker, 1) == ["outside"]


def test_archived_items_stay(tracker):
    do(tracker, "close", item=1)
    do(tracker, "archive", item=1)
    before = entries(tracker, 1)
    assert rename(tracker) == {"ok": True}
    assert labels(tracker, 1) == ["outside"]
    assert entries(tracker, 1) == before
    assert labels(tracker, 2) == ["garden"]


@pytest.mark.parametrize("values", [
    {}, {"label": "outside"}, {"name": "garden"},
    {"label": "", "name": "garden"}, {"label": "outside", "name": " "},
    {"label": "outside", "name": None}, {"label": 7, "name": "garden"},
])
def test_bad_value(tracker, values):
    assert do(tracker, "rename_label", **values) == refused("bad_value")
    assert labels(tracker, 1) == ["outside"]


def test_is_journaled_and_watchers_are_told_once(tracker):
    for item in (1, 2):
        do(tracker, "watch", item=item, user="ann")
    rename(tracker, by="bob")
    assert entries(tracker, 1)[0] == {
        "field": "labels", "from": ["outside"], "to": ["garden"], "by": "bob"}
    assert do(tracker, "inbox", user="ann")["notices"] == [
        {"item": 1, "field": "labels"}, {"item": 2, "field": "labels"}]


@pytest.mark.parametrize("by, answer", [
    (None, refused("not_allowed")), ("ann", {"ok": True}),
])
def test_protection(tracker, by, answer):
    do(tracker, "protect", on=True)
    assert rename(tracker, by=by) == answer


def test_guest_may_not_rename(tracker):
    do(tracker, "set_role", user="ann", role="guest")
    do(tracker, "protect", on=True)
    assert rename(tracker, by="ann") == refused("not_allowed")
