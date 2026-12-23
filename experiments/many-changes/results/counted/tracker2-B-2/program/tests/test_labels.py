"""Editing titles and labelling items."""

import pytest

from test_items import entry, journal, one, refused, send  # noqa: F401


def labels(send, **fields):
    return send("show", item=1, **fields)["labels"]


def test_edit_changes_the_trimmed_title_in_any_state(one):
    one("close", item=1)
    assert one("edit", item=1, title="  Paint both doors ") == {"ok": True}
    assert one("show", item=1)["title"] == "Paint both doors"
    assert one("edit", item=1, title="x" * 100) == {"ok": True}


@pytest.mark.parametrize("do, fields", [
    ("edit", {"title": " \t"}),
    ("add_label", {"label": " \n"}),
    ("add_label", {"label": "x" * 13}),
    ("remove_label", {"label": ""}),
])
@pytest.mark.parametrize("number", [1, 9])
def test_bad_value_comes_first_and_changes_nothing(one, do, fields, number):
    before = one("show", item=1)
    assert one(do, item=number, **fields) == refused("bad_value")
    assert one("show", item=1) == before
    assert one("journal", item=1) == journal()


@pytest.mark.parametrize("do, fields", [
    ("edit", {"title": "b"}),
    ("add_label", {"label": "b"}),
    ("remove_label", {"label": "b"}),
])
def test_unknown_item(one, do, fields):
    assert one(do, item=9, **fields) == refused("unknown_item")


def test_labels_are_trimmed_lower_case_and_alphabetical(one):
    assert labels(one) == []
    assert one("add_label", item=1, label="  Outside\t") == {"ok": True}
    one("add_label", item=1, label="door")
    one("add_label", item=1, label="OUTSIDE")
    assert labels(one) == ["door", "outside"]
    assert one("remove_label", item=1, label=" Outside ") == {"ok": True}
    assert labels(one) == ["door"]


def test_label_length_limit_counts_after_trimming(one):
    assert one("add_label", item=1, label=" " + "x" * 12 + " ")["ok"]
    assert labels(one) == ["x" * 12]


@pytest.mark.parametrize("label", ["absent", "x" * 13])
def test_removing_a_missing_label_changes_nothing(one, label):
    assert one("remove_label", item=1, label=label) == {"ok": True}
    assert one("journal", item=1) == journal()


def test_title_and_label_changes_are_journaled(one):
    one("edit", item=1, title=" a ")
    one("edit", item=1, title="b")
    one("add_label", item=1, label="z")
    one("add_label", item=1, label="c")
    one("add_label", item=1, label="C")
    one("remove_label", item=1, label="z")
    assert one("journal", item=1) == journal(
        entry("labels", ["c", "z"], ["c"]),
        entry("labels", ["z"], ["c", "z"]),
        entry("labels", [], ["z"]),
        entry("title", "a", "b"),
    )
    assert one("journal", item=1, first=1) == journal(
        entry("labels", ["c", "z"], ["c"]))


def test_show_first_shortens_the_labels(one):
    for label in ("c", "a", "b"):
        one("add_label", item=1, label=label)
    assert labels(one, first=2) == ["a", "b"]
    assert labels(one, first=9) == ["a", "b", "c"]
    assert labels(one) == ["a", "b", "c"]
    assert one("show", item=1, first=1)["title"] == "a"


@pytest.mark.parametrize("number", [1, 9])
def test_show_refuses_a_bad_first(one, number):
    assert one("show", item=number, first=0) == refused("bad_value")
