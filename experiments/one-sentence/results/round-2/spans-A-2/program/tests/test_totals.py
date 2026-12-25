import pytest

import spans


def at(clock):
    return f"2024-05-02 {clock}"


FIRST = at("00:00")
LAST = at("23:59")


@pytest.fixture
def calendar():
    return spans.Calendar()


def add(calendar, start, end, *tags, tentative=False):
    return calendar.add(at(start), at(end), tags=tags, tentative=tentative)


def test_totals_example(calendar):
    add(calendar, "09:00", "10:00", "a", "b")
    add(calendar, "09:30", "11:00", "a")
    assert calendar.totals(FIRST, LAST) == {"a": 120, "b": 60}


@pytest.mark.parametrize("second, minutes", [
    (("09:00", "10:00"), 60),  # the same time
    (("09:15", "09:45"), 60),  # inside
    (("10:00", "10:30"), 90),  # touching
    (("11:00", "11:30"), 90),  # apart
])
def test_time_with_the_same_tag_counts_once(calendar, second, minutes):
    add(calendar, "09:00", "10:00", "a")
    add(calendar, *second, "a")
    assert calendar.totals(FIRST, LAST) == {"a": minutes}


def test_only_the_part_between_the_times_counts(calendar):
    add(calendar, "08:00", "12:00", "a")
    add(calendar, "08:00", "09:00", "before")
    add(calendar, "10:00", "11:00", "after")
    assert calendar.totals(at("09:00"), at("10:00")) == {"a": 60}


def test_totals_across_days(calendar):
    calendar.add("2024-05-01 23:00", "2024-05-04 01:00", tags=["a"])
    assert calendar.totals("2024-05-02 00:00", "2024-05-05 00:00") == {
        "a": 49 * 60}


def test_tentative_entries_count_and_untagged_do_not(calendar):
    add(calendar, "09:00", "09:01", "a", tentative=True)
    add(calendar, "10:00", "11:00")
    assert calendar.totals(FIRST, LAST) == {"a": 1}


def test_working_hours_do_not_matter_and_locked_is_allowed(calendar):
    calendar.set_hours(4, "09:00", "10:00")  # 2024-05-02 is a Thursday
    add(calendar, "12:00", "13:00", "a")
    calendar.lock()
    assert calendar.totals(FIRST, LAST) == {"a": 60}


def test_totals_of_empty_calendar(calendar):
    assert calendar.totals(FIRST, LAST) == {}


@pytest.mark.parametrize("start, end, error", [
    ("noon", LAST, spans.BadTime),
    (FIRST, None, spans.BadTime),
    (LAST, "noon", spans.BadTime),
    (LAST, FIRST, spans.BadSpan),
    (FIRST, FIRST, spans.BadSpan),
])
def test_totals_refuses_bad_times(calendar, start, end, error):
    with pytest.raises(error):
        calendar.totals(start, end)
