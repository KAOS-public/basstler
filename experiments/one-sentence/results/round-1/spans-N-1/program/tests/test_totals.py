import pytest

import spans

DAY = "2024-05-02"  # a Thursday


def at(clock):
    return f"{DAY} {clock}"


def add(calendar, start, end, *tags, tentative=False):
    calendar.add(at(start), at(end), tags=tags, tentative=tentative)


def totals(calendar, start="00:00", end="23:59"):
    return calendar.totals(at(start), at(end))


@pytest.fixture
def calendar():
    calendar = spans.Calendar()
    add(calendar, "09:00", "10:00", "a", "b")
    add(calendar, "09:30", "11:00", "a")
    return calendar


def test_example(calendar):
    assert totals(calendar) == {"a": 120, "b": 60}


@pytest.mark.parametrize(
    "start, end, expected",
    [
        ("09:45", "10:15", {"a": 30, "b": 15}),
        ("10:00", "12:00", {"a": 60}),
        ("08:00", "09:00", {}),
        ("11:00", "12:00", {}),
    ],
)
def test_only_the_part_between_start_and_end_counts(calendar, start, end, expected):
    assert totals(calendar, start, end) == expected


def test_separate_and_nested_entries():
    calendar = spans.Calendar()
    add(calendar, "09:00", "12:00", "a")
    add(calendar, "10:00", "11:00", "a")
    add(calendar, "13:00", "13:01", "a")
    assert totals(calendar) == {"a": 181}


def test_across_days():
    calendar = spans.Calendar()
    calendar.add("2024-05-02 23:00", "2024-05-04 01:00", tags=["a"])
    assert calendar.totals("2024-05-01 00:00", "2024-05-05 00:00") == {"a": 26 * 60}


def test_tentative_entries_count_and_untagged_ones_do_not():
    calendar = spans.Calendar()
    add(calendar, "09:00", "10:00", "a", tentative=True)
    add(calendar, "10:00", "11:00")
    assert totals(calendar) == {"a": 60}


def test_working_hours_do_not_matter(calendar):
    calendar.set_hours(1, "09:00", "17:00")
    assert totals(calendar) == {"a": 120, "b": 60}


def test_empty_calendar():
    assert totals(spans.Calendar()) == {}


def test_result_belongs_to_the_caller(calendar):
    totals(calendar).clear()
    assert totals(calendar) == {"a": 120, "b": 60}


@pytest.mark.parametrize(
    "start, end, error",
    [
        (None, at("10:00"), spans.BadTime),
        (at("10:00"), "10:00", spans.BadTime),
        (at("10:00"), at("10:00"), spans.BadSpan),
        (at("11:00"), at("10:00"), spans.BadSpan),
    ],
)
def test_errors(calendar, start, end, error):
    with pytest.raises(error):
        calendar.totals(start, end)
