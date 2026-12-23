import pytest
from conftest import OK, refused


@pytest.fixture(autouse=True)
def labelled(run, three_items):
    """Item 1 has `outside`, item 2 also `garden`, item 3 only `door`."""
    for item, label in [(1, "outside"), (2, "outside"), (2, "garden"),
                        (3, "door")]:
        run("add_label", item=item, label=label)


def rename(run, label="outside", name="garden", **fields):
    return run("rename_label", label=label, name=name, **fields)


def labels(run, item):
    return run("show", item=item)["labels"]


def all_labels(run):
    return [labels(run, item) for item in (1, 2, 3)]


def latest(run, item):
    return run("journal", item=item, first=1)["entries"][0]


def test_replaces_the_label_on_all_items_that_have_it(run):
    assert rename(run) == OK
    assert all_labels(run) == [["garden"], ["garden"], ["door"]]


def test_labels_stay_sorted(run):
    run("add_label", item=1, label="door")
    rename(run, name="a")
    assert labels(run, 1) == ["a", "door"]


def test_both_labels_are_normalised(run):
    assert rename(run, label=" OutSide\t", name="\nGARDEN ") == OK
    assert labels(run, 1) == ["garden"]


def test_renaming_to_itself_changes_nothing(run):
    before = run("journal", item=1)
    assert rename(run, name=" Outside ") == OK
    assert labels(run, 1) == ["outside"]
    assert run("journal", item=1) == before


@pytest.mark.parametrize("label", ["window", "a" * 13])
def test_label_nobody_has_changes_nothing(run, label):
    before = all_labels(run)
    assert rename(run, label=label) == OK
    assert all_labels(run) == before


@pytest.mark.parametrize("fields", [
    {"label": " "},
    {"name": " \t"},
    {"name": "a" * 13},
    {"label": "window", "name": "a" * 13},
])
def test_bad_value(run, fields):
    before = all_labels(run)
    assert rename(run, **fields) == refused("bad_value")
    assert all_labels(run) == before


def test_new_label_may_have_12_characters(run):
    assert rename(run, name=" abcdefghijkl ") == OK
    assert labels(run, 1) == ["abcdefghijkl"]


def test_archived_items_stay_as_they_are(run):
    run("close", item=1)
    run("archive", item=1)
    assert rename(run) == OK
    assert labels(run, 1) == ["outside"]
    assert labels(run, 2) == ["garden"]
    run("unarchive", item=1)
    assert labels(run, 1) == ["outside"]


def test_done_items_are_renamed(run):
    run("close", item=1)
    rename(run)
    assert labels(run, 1) == ["garden"]


def test_journal_and_notices(run):
    run("add_user", user="ann")
    run("watch", item=1, user="ann")
    rename(run)
    assert latest(run, 1) == {
        "field": "labels", "from": ["outside"], "to": ["garden"], "by": None
    }
    assert latest(run, 2)["to"] == ["garden"]
    assert run("inbox", user="ann")["notices"] == [
        {"item": 1, "field": "labels"}
    ]


def test_needs_a_member_while_protected(run):
    run("add_user", user="ann")
    run("add_user", user="gus")
    run("set_role", user="gus", role="guest")
    run("protect", on=True)
    assert rename(run, by="gus") == refused("not_allowed")
    assert rename(run, by="ann") == OK


def test_cannot_be_given_by_bulk(run):
    change = {"do": "rename_label", "label": "outside", "name": "x"}
    assert run("bulk", items=[1], change=change) == refused("bad_value")
