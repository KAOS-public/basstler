import pytest

import spans

DAY = "2024-05-02"  # a Thursday


def at(clock):
    return f"{DAY} {clock}"


def span(start, end):
    return [at(start), at(end)]


def calendar_with(*hours):
    calendar = spans.Calendar()
    for start, end in hours:
        calendar.add(at(start), at(end))
    return calendar


@pytest.fixture
def group():
    group = spans.Group()
    group.put("bob", calendar_with(("10:00", "11:00")))
    group.put("ann", calendar_with(("09:00", "10:00"), ("12:00", "13:00")))
    return group


def test_empty_group():
    group = spans.Group()
    assert group.names() == []
    assert group.available(at("09:00"), at("10:00")) == []
    assert group.free(at("09:00"), at("10:00")) == [span("09:00", "10:00")]
    assert group.free(at("09:00"), at("10:00"), 61) == []


def test_put_and_drop_return_none_and_names_are_cleaned_and_sorted(group):
    assert group.put(" Carl ", spans.Calendar()) is None
    assert group.names() == ["ann", "bob", "carl"]
    assert group.drop("CARL") is None
    assert group.names() == ["ann", "bob"]


def test_put_replaces(group):
    group.put("ANN", spans.Calendar())
    assert group.names() == ["ann", "bob"]
    assert group.available(at("09:00"), at("10:00")) == ["ann", "bob"]


def test_names_belong_to_the_caller(group):
    group.names().clear()
    assert group.names() == ["ann", "bob"]


def test_free_of_all_at_once(group):
    assert group.free(at("08:00"), at("14:00")) == [
        span("08:00", "09:00"),
        span("11:00", "12:00"),
        span("13:00", "14:00"),
    ]


def test_minutes_count_for_the_common_stretch(group):
    assert group.free(at("08:30"), at("14:00"), minutes=60) == [
        span("11:00", "12:00"),
        span("13:00", "14:00"),
    ]


def test_hours_and_tentative_entries_count(group):
    other = spans.Calendar()
    other.set_hours(4, "08:00", "12:00")
    other.add(at("08:00"), at("08:30"), tentative=True)
    group.put("carl", other)
    assert group.free(at("07:00"), at("14:00")) == [
        span("08:30", "09:00"),
        span("11:00", "12:00"),
    ]


def test_available_needs_the_whole_time(group):
    assert group.available(at("11:00"), at("12:00")) == ["ann", "bob"]
    assert group.available(at("10:00"), at("10:01")) == ["ann"]
    assert group.available(at("11:00"), at("12:01")) == ["bob"]


def test_later_changes_count_and_one_calendar_may_have_two_names():
    group, calendar = spans.Group(), spans.Calendar()
    group.put("a", calendar)
    group.put("b", calendar)
    calendar.add(at("09:00"), at("10:00"))
    assert group.available(at("09:00"), at("10:00")) == []
    assert group.free(at("09:00"), at("11:00")) == [span("10:00", "11:00")]


def test_locked_calendars_can_be_put_and_asked():
    group, calendar = spans.Group(), spans.Calendar()
    calendar.lock()
    group.put("a", calendar)
    assert group.available(at("09:00"), at("10:00")) == ["a"]


@pytest.mark.parametrize(
    "method, args, error",
    [
        ("put", ("?", None), spans.BadName),
        ("put", ("a", None), spans.BadValue),
        ("put", ("a", spans.Group()), spans.BadValue),
        ("drop", (None,), spans.BadName),
        ("drop", ("carl",), spans.NotFound),
        ("free", ("x", at("09:00"), 0), spans.BadTime),
        ("free", (at("09:00"), "x", 0), spans.BadTime),
        ("free", (at("09:00"), at("09:00"), 0), spans.BadValue),
        ("free", (at("09:00"), at("10:00"), True), spans.BadValue),
        ("free", (at("09:00"), at("09:00")), spans.BadSpan),
        ("available", (at("09:00"), None), spans.BadTime),
        ("available", (at("10:00"), at("09:00")), spans.BadSpan),
    ],
)
def test_errors_change_nothing(group, method, args, error):
    with pytest.raises(error):
        getattr(group, method)(*args)
    assert group.names() == ["ann", "bob"]
    assert group.available(at("09:00"), at("10:00")) == ["bob"]
