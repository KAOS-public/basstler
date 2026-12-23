import pytest
from conftest import refused


@pytest.fixture
def item(run):
    run("create", title="a")


def labels(run, **fields):
    return run("show", item=1, **fields)["labels"]


def journal(run):
    return run("journal", item=1)["entries"]


def entry(field, old, new):
    return {"field": field, "from": old, "to": new, "by": None}


@pytest.mark.usefixtures("item")
def test_edit_changes_the_title_in_every_state(run):
    run("close", item=1)
    assert run("edit", item=1, title=" Paint both doors\n") == {"ok": True}
    assert run("show", item=1)["title"] == "Paint both doors"
    assert journal(run)[0] == entry("title", "a", "Paint both doors")


@pytest.mark.usefixtures("item")
def test_edit_to_the_same_title_writes_nothing(run):
    assert run("edit", item=1, title=" a ") == {"ok": True}
    assert journal(run) == []


@pytest.mark.usefixtures("item")
@pytest.mark.parametrize("title", ["", " \t\n"])
def test_edit_refuses_empty_title(run, title):
    assert run("edit", item=1, title=title) == refused("bad_value")
    assert run("show", item=1)["title"] == "a"


@pytest.mark.usefixtures("item")
def test_labels_are_normalised_and_sorted(run):
    for label in [" Outside\t", "door", "\nPAINT "]:
        assert run("add_label", item=1, label=label) == {"ok": True}
    assert labels(run) == ["door", "outside", "paint"]
    assert run("remove_label", item=1, label=" OutSide ") == {"ok": True}
    assert labels(run) == ["door", "paint"]


@pytest.mark.usefixtures("item")
def test_journal_of_labels(run):
    run("add_label", item=1, label="b")
    run("add_label", item=1, label="a")
    run("remove_label", item=1, label="b")
    assert journal(run) == [
        entry("labels", ["a", "b"], ["a"]),
        entry("labels", ["b"], ["a", "b"]),
        entry("labels", [], ["b"]),
    ]


@pytest.mark.usefixtures("item")
def test_adding_present_or_removing_absent_label_changes_nothing(run):
    run("add_label", item=1, label="door")
    assert run("add_label", item=1, label="Door") == {"ok": True}
    assert run("remove_label", item=1, label="window") == {"ok": True}
    assert labels(run) == ["door"]
    assert len(journal(run)) == 1


@pytest.mark.usefixtures("item")
@pytest.mark.parametrize("do", ["add_label", "remove_label"])
def test_empty_label_is_refused(run, do):
    assert run(do, item=1, label=" \t ") == refused("bad_value")


@pytest.mark.usefixtures("item")
def test_new_label_has_at_most_12_characters(run):
    assert run("add_label", item=1, label=" abcdefghijkl ") == {"ok": True}
    assert run("add_label", item=1, label="abcdefghijklm") == refused(
        "bad_value"
    )
    assert labels(run) == ["abcdefghijkl"]


@pytest.mark.usefixtures("item")
def test_removing_a_long_absent_label_is_accepted(run):
    assert run("remove_label", item=1, label="a" * 13) == {"ok": True}


@pytest.mark.parametrize("do, fields", [
    ("edit", {"title": " "}),
    ("add_label", {"label": " "}),
    ("add_label", {"label": "a" * 13}),
    ("remove_label", {"label": ""}),
    ("show", {"first": 0}),
])
def test_bad_value_comes_before_unknown_item(run, do, fields):
    assert run(do, item=9, **fields) == refused("bad_value")


@pytest.mark.parametrize("do, fields", [
    ("edit", {"title": "b"}),
    ("add_label", {"label": "b"}),
    ("remove_label", {"label": "b"}),
])
def test_unknown_item(run, do, fields):
    assert run(do, item=9, **fields) == refused("unknown_item")


@pytest.mark.usefixtures("item")
def test_first_shortens_the_labels_shown_and_nothing_else(run):
    run("add_label", item=1, label="b")
    run("add_label", item=1, label="a")
    whole = run("show", item=1)
    assert run("show", item=1, first=1) == {**whole, "labels": ["a"]}
    assert labels(run) == ["a", "b"]
