import pytest

from helpers import run
from tracker import Tracker


def labels(tracker):
    return run(tracker, "show")["labels"]


def journal(tracker):
    return run(tracker, "journal")["entries"]


def test_edit_changes_the_title_and_writes_the_journal(tracker):
    assert run(tracker, "edit", title="  Paint both doors ") == {"ok": True}
    assert run(tracker, "show")["title"] == "Paint both doors"
    assert journal(tracker) == [
        {"field": "title", "from": "Paint the door", "to": "Paint both doors",
         "by": None}]


def test_edit_allows_a_long_title(tracker):
    assert run(tracker, "edit", title="x" * 40) == {"ok": True}


def test_labels_are_cleaned_and_sorted(tracker):
    for label in [" Outside\t", "Door", "wood"]:
        assert run(tracker, "add_label", label=label) == {"ok": True}
    assert labels(tracker) == ["door", "outside", "wood"]
    assert run(tracker, "remove_label", label=" OUTSIDE ") == {"ok": True}
    assert labels(tracker) == ["door", "wood"]


def test_label_changes_are_journalled(tracker):
    run(tracker, "add_label", label="outside")
    run(tracker, "remove_label", label="outside")
    assert journal(tracker) == [
        {"field": "labels", "from": ["outside"], "to": [], "by": None},
        {"field": "labels", "from": [], "to": ["outside"], "by": None},
    ]


@pytest.mark.parametrize("do, label", [
    ("add_label", "OUTSIDE"),
    ("remove_label", "inside"),
    ("remove_label", "much too long a label"),
])
def test_command_without_effect_is_accepted(tracker, do, label):
    run(tracker, "add_label", label="outside")
    before = journal(tracker)
    assert run(tracker, do, label=label) == {"ok": True}
    assert labels(tracker) == ["outside"]
    assert journal(tracker) == before


def test_added_label_may_have_12_characters(tracker):
    label = "a" * 12
    assert run(tracker, "add_label", label=f"  {label}  ") == {"ok": True}
    assert labels(tracker) == [label]


@pytest.mark.parametrize("do, fields", [
    ("edit", {"title": " \t"}),
    ("add_label", {"label": "  "}),
    ("add_label", {"label": "a" * 13}),
    ("remove_label", {"label": ""}),
])
@pytest.mark.parametrize("item", [1, 9])
def test_bad_value_comes_first_and_changes_nothing(tracker, do, fields, item):
    before = run(tracker, "show")
    assert run(tracker, do, item, **fields) == {
        "ok": False, "error": "bad_value"}
    assert run(tracker, "show") == before


@pytest.mark.parametrize("do, fields", [
    ("edit", {"title": "New"}),
    ("add_label", {"label": "new"}),
    ("remove_label", {"label": "new"}),
])
def test_unknown_item(tracker, do, fields):
    assert run(tracker, do, 9, **fields) == {
        "ok": False, "error": "unknown_item"}
