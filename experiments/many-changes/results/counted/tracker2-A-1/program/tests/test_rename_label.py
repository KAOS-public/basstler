import pytest

from test_items import change, refused

OK = {"ok": True}


@pytest.fixture
def items(send):
    """A program with three items, the first two of them labelled outside."""
    for title in "ABC":
        send("create", title=title)
    for number in (1, 2):
        send("add_label", item=number, label="outside")
    return send


def rename(send, label="outside", name="garden", **fields):
    return send("rename_label", label=label, name=name, **fields)


def labels(send):
    return [send("show", item=number)["labels"] for number in (1, 2, 3)]


def test_the_label_is_replaced_on_all_items_that_have_it(items):
    items("add_label", item=3, label="red")
    assert rename(items) == OK
    assert labels(items) == [["garden"], ["garden"], ["red"]]


def test_the_labels_stay_sorted_and_the_new_one_is_there_once(items):
    items("add_label", item=1, label="garden")
    items("add_label", item=1, label="red")
    items("add_label", item=2, label="apple")
    assert rename(items) == OK
    assert labels(items) == [["garden", "red"], ["apple", "garden"], []]


def test_labels_are_read_as_everywhere(items):
    assert rename(items, " OUTSIDE ", " Garden ") == OK
    assert labels(items) == [["garden"], ["garden"], []]


@pytest.mark.parametrize("label, name", [("outside", "Outside"), ("none", "garden")])
def test_renaming_to_itself_or_an_unused_label_changes_nothing(items, label, name):
    journal = items("journal", item=1)
    assert rename(items, label, name) == OK
    assert labels(items) == [["outside"], ["outside"], []]
    assert items("journal", item=1) == journal


def test_archived_items_stay_as_they_are(items):
    items("close", item=1)
    items("archive", item=1)
    journal = items("journal", item=1)
    assert rename(items) == OK
    assert labels(items) == [["outside"], ["garden"], []]
    assert items("journal", item=1) == journal


def test_the_change_is_noted_and_told_to_watchers(items):
    for user in ("ann", "bob"):
        items("add_user", user=user)
        items("watch", item=2, user=user)
    assert rename(items, by="ann") == OK
    latest = items("journal", item=2)["entries"][0]
    assert latest == change("labels", ["outside"], ["garden"], "ann")
    notices = items("inbox", user="bob")["notices"]
    assert notices == [{"item": 2, "field": "labels"}]
    assert items("inbox", user="ann")["notices"] == []


@pytest.mark.parametrize("field", ["label", "name"])
@pytest.mark.parametrize("value", [None, "", "  ", 7, ["red"]])
def test_wrong_values_are_refused(items, field, value):
    fields = {"label": "outside", "name": "garden", field: value}
    assert items("rename_label", **fields) == refused("bad_value")
    assert labels(items) == [["outside"], ["outside"], []]


@pytest.mark.parametrize("fields", [{"label": "outside"}, {"name": "garden"}])
def test_missing_values_are_refused(items, fields):
    assert items("rename_label", **fields) == refused("bad_value")


@pytest.mark.parametrize("by", [None, "gus"])
def test_under_protection_only_members_rename(items, by):
    items("add_user", user="gus")
    items("set_role", user="gus", role="guest")
    items("add_user", user="ann")
    items("protect", on=True)
    assert rename(items, by=by) == refused("not_allowed")
    assert rename(items, by="ann") == OK


def test_it_cannot_be_given_in_bulk(items):
    command = {"do": "rename_label", "label": "outside", "name": "garden"}
    assert items("bulk", items=[1], change=command) == refused("bad_value")
