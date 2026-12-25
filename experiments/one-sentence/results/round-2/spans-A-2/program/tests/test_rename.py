import pytest

import spans

START = "2024-05-02 09:00"
END = "2024-05-02 10:00"


def calendar_with(*tag_lists):
    calendar = spans.Calendar()
    for tags in tag_lists:
        calendar.add(START, END, tags=tags)
    return calendar


@pytest.fixture
def calendar():
    return calendar_with(["job", "work"], ["job"], ["home"])


def test_tags_lists_each_tag_once_in_order(calendar):
    assert calendar.tags() == ["home", "job", "work"]


def test_tags_without_any_tag():
    assert spans.Calendar().tags() == []
    assert calendar_with([]).tags() == []


def test_example():
    calendar = calendar_with(["job", "work"], ["job"])
    assert calendar.rename_tag("job", "work") == [1, 2]
    assert calendar.tags() == ["work"]
    assert [calendar.get(id)["tags"] for id in (1, 2)] == [["work"], ["work"]]


def test_rename_keeps_other_entries_and_parts(calendar):
    before = calendar.get(2)
    other = calendar.get(3)
    assert calendar.rename_tag("job", "zoo") == [1, 2]
    assert calendar.get(1)["tags"] == ["work", "zoo"]
    assert calendar.get(2) == {**before, "tags": ["zoo"]}
    assert calendar.get(3) == other
    assert spans.from_text(calendar.to_text()).tags() == [
        "home", "work", "zoo"]


def test_ids_are_ascending_not_in_listing_order():
    calendar = spans.Calendar()
    calendar.add("2024-05-03 09:00", "2024-05-03 10:00", tags=["a"])
    calendar.add(START, END, tags=["a"])
    assert calendar.rename_tag("a", "b") == [1, 2]


def test_names_are_cleaned(calendar):
    assert calendar.rename_tag(" JOB ", " Office") == [1, 2]
    assert calendar.tags() == ["home", "office", "work"]


def test_same_tag_changes_nothing_and_is_no_step(calendar):
    text = calendar.to_text()
    assert calendar.rename_tag("job", "JOB") == [1, 2]
    assert calendar.to_text() == text
    calendar.undo()
    assert [entry["id"] for entry in calendar.entries()] == [1, 2]


@pytest.mark.parametrize("new", ["none", "work"])
def test_unused_tag_is_not_found(calendar, new):
    text = calendar.to_text()
    with pytest.raises(spans.NotFound):
        calendar.rename_tag("none", new)
    assert calendar.to_text() == text


@pytest.mark.parametrize("value", [None, 5, "", "a b", "x" * 21])
@pytest.mark.parametrize("arguments", [
    lambda value: (value, "work"),
    lambda value: ("job", value),
    lambda value: ("none", value),
])
def test_bad_name(calendar, value, arguments):
    text = calendar.to_text()
    with pytest.raises(spans.BadName):
        calendar.rename_tag(*arguments(value))
    assert calendar.to_text() == text


def test_undo_takes_back_the_whole_rename(calendar):
    text = calendar.to_text()
    calendar.rename_tag("job", "work")
    assert calendar.undo() is True
    assert calendar.to_text() == text


def test_locked_calendar(calendar):
    calendar.lock()
    text = calendar.to_text()
    for arguments in [("job", "work"), ("job", "job"), ("none", "x"), ()]:
        with pytest.raises(spans.Locked):
            calendar.rename_tag(*arguments)
    assert calendar.tags() == ["home", "job", "work"]
    assert calendar.to_text() == text
