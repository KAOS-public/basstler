import pytest


def labels(send, number):
    return send("show", item=number)["labels"]


def add_labels(send, number, *names):
    for name in names:
        send("add_label", item=number, label=name)


def rename(send, label="outside", name="garden", **fields):
    return send("rename_label", label=label, name=name, **fields)


def test_label_is_replaced_on_all_items_that_have_it(send):
    add_labels(send, 1, "outside", "door")
    add_labels(send, 2, "outside", "wood")
    send("close", item=2)
    assert rename(send, label=" OutSide ", name=" Garden\t") == {"ok": True}
    assert labels(send, 1) == ["door", "garden"]
    assert labels(send, 2) == ["garden", "wood"]


def test_item_with_the_new_label_has_it_once(send):
    add_labels(send, 1, "outside", "garden")
    rename(send)
    assert labels(send, 1) == ["garden"]


def test_archived_items_stay_as_they_are(send):
    add_labels(send, 1, "outside")
    send("close", item=1)
    send("archive", item=1)
    assert rename(send) == {"ok": True}
    assert labels(send, 1) == ["outside"]


@pytest.mark.parametrize("label, name", [
    ("outside", "OUTSIDE"),
    ("door", "garden"),
    ("x" * 13, "garden"),
])
def test_nothing_to_rename_changes_nothing(send, label, name):
    add_labels(send, 1, "outside")
    before = send("journal", item=1)
    assert rename(send, label=label, name=name) == {"ok": True}
    assert labels(send, 1) == ["outside"]
    assert send("journal", item=1) == before


@pytest.mark.parametrize("fields, code", [
    ({"label": " "}, "bad_value"),
    ({"name": ""}, "bad_value"),
    ({"name": "x" * 13}, "bad_value"),
    ({"name": " ", "by": "no"}, "bad_value"),
    ({"by": "no"}, "unknown_user"),
])
def test_refused_rename_changes_nothing(send, fields, code):
    add_labels(send, 1, "outside")
    assert rename(send, **fields) == {"ok": False, "error": code}
    assert labels(send, 1) == ["outside"]


def test_change_is_journaled_and_told_to_watchers(send):
    add_labels(send, 1, "outside")
    send("watch", item=1, user="ann")
    send("watch", item=2, user="ann")
    rename(send, by="bob")
    assert send("journal", item=1, first=1)["entries"] == [
        {"field": "labels", "from": ["outside"], "to": ["garden"], "by": "bob"}
    ]
    assert send("inbox", user="ann")["notices"] == [{"item": 1, "field": "labels"}]


def test_protection_allows_only_members(send):
    add_labels(send, 1, "outside")
    send("set_role", user="bob", role="guest")
    send("protect", on=True, by="ann")
    assert rename(send, by="bob") == {"ok": False, "error": "not_allowed"}
    assert rename(send, by="ann") == {"ok": True}
    assert labels(send, 1) == ["garden"]


def test_cannot_be_given_in_bulk(send):
    change = {"do": "rename_label", "label": "outside", "name": "garden"}
    assert send("bulk", items=[1], change=change) == {"ok": False, "error": "bad_value"}
