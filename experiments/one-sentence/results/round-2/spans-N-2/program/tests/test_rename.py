import pytest

import spans

START, END = "2024-05-02 09:00", "2024-05-02 10:00"


@pytest.fixture
def calendar():
    calendar = spans.Calendar()
    calendar.add(START, END, tags=["job", "work"])
    calendar.add(START, END, tags=["job"])
    calendar.add(START, END, tags=["home"])
    return calendar


def test_tags_are_sorted_and_listed_once(calendar):
    assert calendar.tags() == ["home", "job", "work"]
    assert spans.Calendar().tags() == []


def test_changing_the_returned_tags_changes_nothing(calendar):
    calendar.tags().clear()
    assert calendar.tags() == ["home", "job", "work"]


def test_rename_merges_with_a_tag_the_entry_has(calendar):
    assert calendar.rename_tag("job", "work") == [1, 2]
    assert calendar.tags() == ["home", "work"]
    assert [calendar.get(id)["tags"] for id in (1, 2, 3)] == [
        ["work"], ["work"], ["home"],
    ]


def test_rename_cleans_names_and_keeps_tags_sorted(calendar):
    assert calendar.rename_tag(" JOB ", " Zoo") == [1, 2]
    assert calendar.get(1)["tags"] == ["work", "zoo"]
    calendar.rename_tag("zoo", "abc")
    assert calendar.get(1)["tags"] == ["abc", "work"]


def test_ids_are_ascending_not_in_order_of_time():
    calendar = spans.Calendar()
    calendar.add("2024-05-03 09:00", "2024-05-03 10:00", tags=["a"])
    calendar.add(START, END, tags=["a"])
    assert calendar.rename_tag("a", "b") == [1, 2]


def test_rename_is_one_step_of_undo(calendar):
    before = calendar.to_text()
    calendar.rename_tag("job", "work")
    assert calendar.undo()
    assert calendar.to_text() == before


def test_rename_to_the_same_tag_is_no_step(calendar):
    before = calendar.to_text()
    assert calendar.rename_tag("job", " Job") == [1, 2]
    assert calendar.to_text() == before
    calendar.undo()  # takes back the last add, not the renaming
    assert calendar.tags() == ["job", "work"]


@pytest.mark.parametrize("new", ["other", "nobody"])
def test_unused_tag_is_not_found(calendar, new):
    before = calendar.to_text()
    with pytest.raises(spans.NotFound):
        calendar.rename_tag("nobody", new)
    assert calendar.to_text() == before


@pytest.mark.parametrize(
    "old, new", [(None, "a"), ("job", None), ("nobody", "a b"), ("", "a"), (5, "a")]
)
def test_bad_names_come_first(calendar, old, new):
    before = calendar.to_text()
    with pytest.raises(spans.BadName):
        calendar.rename_tag(old, new)
    assert calendar.to_text() == before


def test_lock_refuses_renaming_but_not_listing(calendar):
    calendar.lock()
    for old, new in [("job", "job"), ("nobody", "a"), (None, None)]:
        with pytest.raises(spans.Locked):
            calendar.rename_tag(old, new)
    assert calendar.tags() == ["home", "job", "work"]
