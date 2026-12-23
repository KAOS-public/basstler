import pytest

import spans
from test_spans import at, pairs  # at() gives times on a Thursday


DAY_START, DAY_END = at("08:00"), at("18:00")


def calendar_with(*clocks):
    calendar = spans.Calendar()
    for start, end in clocks:
        calendar.add(at(start), at(end))
    return calendar


@pytest.fixture
def group():
    return spans.Group()


def test_new_group_is_empty_and_all_free(group):
    assert group.names() == []
    assert group.available(DAY_START, DAY_END) == []
    assert group.free(DAY_START, DAY_END) == [[DAY_START, DAY_END]]
    assert group.free(DAY_START, DAY_END, 600) == [[DAY_START, DAY_END]]
    assert group.free(DAY_START, DAY_END, 601) == []


def test_put_cleans_sorts_and_replaces(group):
    assert group.put(" Zoe ", calendar_with()) is None
    group.put("adam", calendar_with(("09:00", "10:00")))
    group.put("ADAM", calendar_with())
    assert group.names() == ["adam", "zoe"]
    assert group.available(DAY_START, DAY_END) == ["adam", "zoe"]


def test_returned_names_belong_to_caller(group):
    group.put("a", calendar_with())
    group.names().clear()
    assert group.names() == ["a"]


def test_drop(group):
    group.put("a", calendar_with())
    assert group.drop(" A ") is None
    assert group.names() == []
    with pytest.raises(spans.NotFound):
        group.drop("a")


@pytest.mark.parametrize("name", [None, 1, "", "a b", "x" * 21])
def test_bad_name(group, name):
    with pytest.raises(spans.BadName):
        group.put(name, None)  # the name is checked first
    with pytest.raises(spans.BadName):
        group.drop(name)
    assert group.names() == []


@pytest.mark.parametrize("value", [None, "calendar", spans.Calendar, spans.Group()])
def test_put_refuses_non_calendar(group, value):
    with pytest.raises(spans.BadValue):
        group.put("a", value)
    assert group.names() == []


def test_free_is_what_all_have_free(group):
    group.put("a", calendar_with(("09:00", "10:00"), ("12:00", "13:00")))
    group.put("b", calendar_with(("09:30", "11:00"), ("13:00", "14:00")))
    assert group.free(DAY_START, DAY_END) == pairs(
        ("08:00", "09:00"), ("11:00", "12:00"), ("14:00", "18:00")
    )
    assert group.free(DAY_START, DAY_END, minutes=61) == pairs(("14:00", "18:00"))


def test_working_hours_and_tentative_entries_are_not_free(group):
    early, late = calendar_with(), calendar_with()
    early.set_hours(4, "08:00", "16:00")
    late.set_hours(4, "10:00", "18:00")
    late.add(at("12:00"), at("13:00"), tentative=True)
    group.put("early", early)
    group.put("late", late)
    assert group.free(DAY_START, DAY_END) == pairs(
        ("10:00", "12:00"), ("13:00", "16:00")
    )
    assert group.available(at("08:00"), at("10:00")) == ["early"]
    assert group.available(at("12:00"), at("13:00")) == ["early"]
    # Exactly the working hours, so both edges of them are reached.
    assert group.available(at("13:00"), at("16:00")) == ["early", "late"]
    assert group.available(at("10:00"), at("12:00")) == ["early", "late"]


def test_available_needs_the_whole_time(group):
    group.put("a", calendar_with(("09:00", "10:00")))
    assert group.available(at("08:00"), at("09:00")) == ["a"]
    assert group.available(at("10:00"), at("11:00")) == ["a"]
    assert group.available(at("08:00"), at("09:01")) == []


def test_later_changes_count_and_one_calendar_may_have_names(group):
    calendar = calendar_with()
    group.put("b", calendar)
    group.put("a", calendar)
    calendar.add(at("09:00"), at("10:00"))
    calendar.lock()
    assert group.available(at("09:00"), at("10:00")) == []
    assert group.free(at("09:00"), at("11:00")) == pairs(("10:00", "11:00"))
    group.drop("a")
    assert group.names() == ["b"]


@pytest.mark.parametrize(
    "arguments, error",
    [
        (("x", DAY_END, 0), spans.BadTime),
        ((DAY_START, "x", 0), spans.BadTime),
        ((DAY_END, DAY_START, 0), spans.BadValue),
        ((DAY_START, DAY_END, True), spans.BadValue),
        ((DAY_START, DAY_END, 2.0), spans.BadValue),
        ((DAY_START, DAY_START), spans.BadSpan),
    ],
)
def test_free_errors(group, arguments, error):
    with pytest.raises(error):
        group.free(*arguments)


@pytest.mark.parametrize(
    "start, end, error",
    [
        ("x", DAY_END, spans.BadTime),
        (DAY_END, "x", spans.BadTime),
        (DAY_END, DAY_START, spans.BadSpan),
    ],
)
def test_available_errors(group, start, end, error):
    with pytest.raises(error):
        group.available(start, end)
