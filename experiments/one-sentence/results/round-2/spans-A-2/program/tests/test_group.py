import pytest

import spans

FIRST = "2024-05-02 08:00"
LAST = "2024-05-02 18:00"


def at(clock):
    return f"2024-05-02 {clock}"


def calendar_with(*entries):
    calendar = spans.Calendar()
    for start, end in entries:
        calendar.add(at(start), at(end))
    return calendar


@pytest.fixture
def group():
    return spans.Group()


@pytest.fixture
def team(group):
    group.put("bob", calendar_with(("09:00", "11:00"), ("15:00", "16:00")))
    group.put("ann", calendar_with(("10:00", "12:00"), ("16:00", "17:00")))
    return group


def test_empty_group(group):
    assert group.names() == []
    assert group.free(FIRST, LAST) == [[FIRST, LAST]]
    assert group.available(FIRST, LAST) == []


def test_put_and_drop_return_none(group):
    assert group.put("ann", spans.Calendar()) is None
    assert group.drop("ann") is None
    assert group.names() == []


def test_names_are_cleaned_and_sorted(group):
    group.put("bob", spans.Calendar())
    group.put(" Ann ", spans.Calendar())
    assert group.names() == ["ann", "bob"]
    group.drop("ANN")
    assert group.names() == ["bob"]


def test_put_replaces_the_calendar_of_the_name(team):
    team.put("Bob", spans.Calendar())
    assert team.names() == ["ann", "bob"]
    assert team.available(at("09:00"), at("10:00")) == ["ann", "bob"]


def test_drop_of_unknown_name(team):
    with pytest.raises(spans.NotFound):
        team.drop("eve")
    assert team.names() == ["ann", "bob"]


@pytest.mark.parametrize("name", [None, 5, "", "a b", "x" * 21])
def test_bad_name(group, name):
    with pytest.raises(spans.BadName):
        group.put(name, spans.Calendar())
    with pytest.raises(spans.BadName):
        group.drop(name)
    assert group.names() == []


@pytest.mark.parametrize("value", [None, "calendar", spans.Group()])
def test_put_of_something_else_than_a_calendar(group, value):
    with pytest.raises(spans.BadValue):
        group.put("ann", value)
    assert group.names() == []


def test_free_is_when_all_are_free(team):
    assert team.free(FIRST, LAST) == [
        [FIRST, at("09:00")], [at("12:00"), at("15:00")],
        [at("17:00"), LAST]]


@pytest.mark.parametrize("minutes, count", [(60, 3), (61, 1), (10**30, 0)])
def test_free_leaves_out_short_stretches(team, minutes, count):
    assert len(team.free(FIRST, LAST, minutes)) == count


def test_free_within_busy_time(team):
    assert team.free(at("09:30"), at("11:30")) == []


def test_later_changes_of_a_calendar_count(group):
    calendar = spans.Calendar()
    group.put("ann", calendar)
    group.put("also-ann", calendar)
    calendar.add(FIRST, at("09:00"))
    assert group.free(FIRST, LAST) == [[at("09:00"), LAST]]
    assert group.available(FIRST, at("09:00")) == []
    assert group.available(at("09:00"), LAST) == ["also-ann", "ann"]


def test_working_hours_and_tentative_entries_count(group):
    calendar = spans.Calendar()
    calendar.set_hours(4, "09:00", "17:00")  # 2024-05-02 is a Thursday
    calendar.add(at("12:00"), at("13:00"), tentative=True)
    calendar.lock()
    group.put("ann", calendar)
    assert group.free(FIRST, LAST) == [
        [at("09:00"), at("12:00")], [at("13:00"), at("17:00")]]
    assert group.available(FIRST, at("10:00")) == []


def test_available_needs_the_whole_time(team):
    assert team.available(at("09:00"), at("10:00")) == ["ann"]
    assert team.available(at("11:00"), at("12:00")) == ["bob"]
    assert team.available(at("12:00"), at("15:00")) == ["ann", "bob"]
    assert team.available(at("12:00"), at("15:01")) == ["ann"]


@pytest.mark.parametrize("method", ["free", "available"])
@pytest.mark.parametrize("start, end, error", [
    ("noon", LAST, spans.BadTime),
    (FIRST, None, spans.BadTime),
    (LAST, FIRST, spans.BadSpan),
    (FIRST, FIRST, spans.BadSpan),
])
def test_bad_times(group, method, start, end, error):
    with pytest.raises(error):
        getattr(group, method)(start, end)


@pytest.mark.parametrize("minutes", [0, -1, 1.5, True, None])
def test_bad_minutes(group, minutes):
    with pytest.raises(spans.BadValue):
        group.free(FIRST, LAST, minutes)
