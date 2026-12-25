import pytest

import spans


def at(clock, day=2):
    """A time of May 2024; 2 May is a Thursday."""
    return f"2024-05-{day:02} {clock}"


def calendar_with(*entries):
    calendar = spans.Calendar()
    for start, end in entries:
        calendar.add(at(start), at(end))
    return calendar


@pytest.fixture
def group():
    group = spans.Group()
    group.put("bob", calendar_with(("10:00", "11:00")))
    group.put("ann", calendar_with(("09:00", "10:30"), ("13:00", "14:00")))
    return group


def test_new_groups_are_empty_and_independent(group):
    other = spans.Group()
    assert other.names() == []
    assert other.available(at("08:00"), at("09:00")) == []


def test_put_and_drop_return_none(group):
    assert group.put("cat", spans.Calendar()) is None
    assert group.drop("cat") is None
    assert group.names() == ["ann", "bob"]


def test_names_are_cleaned_and_sorted(group):
    group.put(" Zed ", spans.Calendar())
    group.put("10", spans.Calendar())
    assert group.names() == ["10", "ann", "bob", "zed"]
    group.drop("  ZED")
    assert group.names() == ["10", "ann", "bob"]


def test_names_belong_to_the_caller(group):
    group.names().clear()
    assert group.names() == ["ann", "bob"]


def test_put_replaces_the_calendar_of_the_same_name(group):
    group.put(" ANN", spans.Calendar())
    assert group.names() == ["ann", "bob"]
    assert group.available(at("09:00"), at("10:00")) == ["ann", "bob"]


def test_free_needs_all_calendars(group):
    assert group.free(at("08:00"), at("15:00")) == [
        [at("08:00"), at("09:00")],
        [at("11:00"), at("13:00")],
        [at("14:00"), at("15:00")],
    ]


def test_free_leaves_out_short_stretches(group):
    assert group.free(at("08:00"), at("15:00"), 61) == [[at("11:00"), at("13:00")]]
    assert group.free(at("08:00"), at("15:00"), minutes=10**30) == []


def test_empty_group_is_free_for_the_whole_time():
    group = spans.Group()
    assert group.free(at("08:00"), at("09:00")) == [[at("08:00"), at("09:00")]]
    assert group.free(at("08:00"), at("09:00"), 61) == []


def test_available_needs_the_whole_time(group):
    assert group.available(at("08:00"), at("09:00")) == ["ann", "bob"]
    assert group.available(at("08:00"), at("09:01")) == ["bob"]
    assert group.available(at("11:00"), at("13:00")) == ["ann", "bob"]
    assert group.available(at("10:29"), at("12:00")) == []


def test_later_changes_of_a_calendar_count():
    group, calendar = spans.Group(), spans.Calendar()
    group.put("a", calendar)
    group.put("b", calendar)
    calendar.add(at("09:00"), at("10:00"), tentative=True)
    assert group.available(at("09:00"), at("10:00")) == []
    calendar.undo()
    assert group.available(at("09:00"), at("10:00")) == ["a", "b"]


def test_working_hours_count(group):
    calendar = spans.Calendar()
    calendar.set_hours(4, "08:00", "12:00")
    group.put("cat", calendar)
    assert group.free(at("07:00"), at("15:00")) == [
        [at("08:00"), at("09:00")],
        [at("11:00"), at("12:00")],
    ]
    assert group.available(at("07:00"), at("08:00")) == ["ann", "bob"]


def test_locked_calendars_can_be_grouped():
    group, calendar = spans.Group(), spans.Calendar()
    calendar.lock()
    group.put("a", calendar)
    assert group.available(at("09:00"), at("10:00")) == ["a"]
    group.drop("a")
    assert calendar.locked()


@pytest.mark.parametrize(
    "method, arguments, error",
    [
        ("put", (None, None), spans.BadName),
        ("put", ("a_b", spans.Calendar()), spans.BadName),
        ("put", ("ann", None), spans.BadValue),
        ("put", ("ann", spans.Group()), spans.BadValue),
        ("drop", (7,), spans.BadName),
        ("drop", ("cat",), spans.NotFound),
        ("free", ("x", at("09:00"), 0), spans.BadTime),
        ("free", (at("09:00"), None, 0), spans.BadTime),
        ("free", (at("09:00"), at("09:00"), 0), spans.BadValue),
        ("free", (at("09:00"), at("10:00"), True), spans.BadValue),
        ("free", (at("09:00"), at("10:00"), 2.0), spans.BadValue),
        ("free", (at("09:00"), at("09:00")), spans.BadSpan),
        ("available", (None, at("09:00")), spans.BadTime),
        ("available", (at("09:00"), "x"), spans.BadTime),
        ("available", (at("09:00"), at("08:00")), spans.BadSpan),
    ],
)
def test_errors_change_nothing(group, method, arguments, error):
    before = group.names(), group.free(at("08:00"), at("15:00"))
    with pytest.raises(error):
        getattr(group, method)(*arguments)
    assert (group.names(), group.free(at("08:00"), at("15:00"))) == before
