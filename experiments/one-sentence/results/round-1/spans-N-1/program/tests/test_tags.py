import pytest

import spans

START, END = "2024-05-02 09:00", "2024-05-02 10:00"


@pytest.fixture
def calendar():
    made = spans.Calendar()
    made.add(START, END, "a", ["job", "work"])
    made.add(START, END, "b", ["job"])
    made.add(START, END, "c", ["home"])
    return made


def tags_by_id(calendar):
    return {entry["id"]: entry["tags"] for entry in calendar.entries()}


def test_tags_are_sorted_and_listed_once(calendar):
    assert calendar.tags() == ["home", "job", "work"]


def test_tags_without_any(calendar):
    assert spans.Calendar().tags() == []


def test_changing_the_returned_tags_changes_nothing(calendar):
    calendar.tags().clear()
    assert calendar.tags() == ["home", "job", "work"]


def test_rename_to_a_tag_that_some_entries_have(calendar):
    assert calendar.rename_tag("job", "work") == [1, 2]
    assert tags_by_id(calendar) == {1: ["work"], 2: ["work"], 3: ["home"]}
    assert calendar.tags() == ["home", "work"]


def test_rename_keeps_tags_sorted_and_other_parts(calendar):
    before = calendar.get(1)
    assert calendar.rename_tag("job", "zoo") == [1, 2]
    assert calendar.get(1) == {**before, "tags": ["work", "zoo"]}


def test_rename_cleans_both_names(calendar):
    assert calendar.rename_tag(" JOB ", " New ") == [1, 2]
    assert calendar.tags() == ["home", "new", "work"]


def test_ids_are_ascending_whatever_the_order_of_times(calendar):
    calendar.change(2, "2024-05-01 09:00", "2024-05-01 10:00")
    assert calendar.rename_tag("job", "x") == [1, 2]


def test_rename_is_one_step_of_undo(calendar):
    before = calendar.entries()
    calendar.rename_tag("job", "work")
    assert calendar.undo() is True
    assert calendar.entries() == before


def test_rename_to_the_same_tag_is_no_step(calendar):
    before = calendar.entries()
    assert calendar.rename_tag("job", " Job") == [1, 2]
    assert calendar.entries() == before
    calendar.undo()
    assert len(calendar.entries()) == 2  # the latest add was taken back


@pytest.mark.parametrize("new", ["none", "work"])
def test_rename_unknown_tag(calendar, new):
    before = calendar.entries()
    with pytest.raises(spans.NotFound):
        calendar.rename_tag("none", new)
    assert calendar.entries() == before


@pytest.mark.parametrize(
    "old, new", [("_", "work"), ("job", "_"), ("none", None), (1, "work")]
)
def test_rename_bad_name(calendar, old, new):
    before = calendar.entries()
    with pytest.raises(spans.BadName):
        calendar.rename_tag(old, new)
    assert calendar.entries() == before
