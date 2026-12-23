"""Requirement 5: titles and labels."""
import pytest

from commands import execute
from items import Items


@pytest.fixture
def run():
    items = Items()
    run = lambda do, **fields: execute(items, {"do": do, **fields})
    run("create", title="a")
    return run


def refused(code):
    return {"ok": False, "error": code}


def labels(run, **fields):
    return run("show", item=1, **fields)["labels"]


def test_edit_changes_the_trimmed_title(run):
    assert run("edit", item=1, title=" Paint both doors\n") == {"ok": True}
    assert run("show", item=1)["title"] == "Paint both doors"


def test_edit_allows_a_long_title_in_any_case(run):
    run("edit", item=1, title="A Title Longer Than Any Label")
    assert run("show", item=1)["title"] == "A Title Longer Than Any Label"


@pytest.mark.parametrize("number", [1, 9])
def test_edit_refuses_an_empty_title_first(run, number):
    assert run("edit", item=number, title=" \t") == refused("bad_value")
    assert run("show", item=1)["title"] == "a"


def test_labels_are_cleaned_and_in_alphabetical_order(run):
    for label in ["Outside", " \tDoor\n", "paint"]:
        assert run("add_label", item=1, label=label) == {"ok": True}
    assert labels(run) == ["door", "outside", "paint"]


def test_remove_label_cleans_the_label(run):
    run("add_label", item=1, label="outside")
    run("add_label", item=1, label="door")
    assert run("remove_label", item=1, label=" OUTSIDE ") == {"ok": True}
    assert labels(run) == ["door"]


@pytest.mark.parametrize("do, label", [
    ("add_label", "DOOR"), ("remove_label", "outside")])
def test_label_commands_that_change_nothing(run, do, label):
    run("add_label", item=1, label="door")
    before = run("journal", item=1)
    assert run(do, item=1, label=label) == {"ok": True}
    assert labels(run) == ["door"]
    assert run("journal", item=1) == before


@pytest.mark.parametrize("do", ["add_label", "remove_label"])
@pytest.mark.parametrize("label", ["", " \t\n", "x" * 13])
@pytest.mark.parametrize("number", [1, 9])
def test_bad_label_comes_before_unknown_item(run, do, label, number):
    assert run(do, item=number, label=label) == refused("bad_value")
    assert labels(run) == []


def test_label_length_is_counted_without_white_space(run):
    assert run("add_label", item=1, label=f"  {'x' * 12}  ")["ok"]
    assert labels(run) == ["x" * 12]


@pytest.mark.parametrize("do, fields", [
    ("edit", {"title": "b"}),
    ("add_label", {"label": "a"}),
    ("remove_label", {"label": "a"})])
def test_unknown_item(run, do, fields):
    assert run(do, item=9, **fields) == refused("unknown_item")


def test_title_and_labels_are_journalled(run):
    run("add_label", item=1, label="door")
    run("edit", item=1, title="b")
    run("remove_label", item=1, label="door")
    assert run("journal", item=1)["entries"] == [
        {"field": "labels", "from": ["door"], "to": [], "by": None},
        {"field": "title", "from": "a", "to": "b", "by": None},
        {"field": "labels", "from": [], "to": ["door"], "by": None}]


def test_show_takes_first(run):
    run("add_label", item=1, label="b")
    run("add_label", item=1, label="a")
    assert labels(run, first=1) == ["a"]
    assert labels(run) == ["a", "b"]
    assert run("show", item=9, first=0) == refused("bad_value")


def test_list_does_not_show_labels(run):
    run("add_label", item=1, label="door")
    assert "labels" not in run("list")["items"][0]
