import pytest

import spans

START = "2024-05-02 09:30"
END = "2024-05-02 10:00"
# The dict of an entry added first, from START to END without a title.
FIRST = {"id": 1, "start": START, "end": END, "title": "", "tags": [],
         "tentative": False}


def test_new_calendar_is_empty():
    assert spans.Calendar().entries() == []


def test_add_returns_ids_counting_from_one():
    calendar = spans.Calendar()
    assert [calendar.add(START, END) for _ in range(3)] == [1, 2, 3]


def test_calendars_are_independent():
    first, second = spans.Calendar(), spans.Calendar()
    first.add(START, END)
    assert second.entries() == []
    assert second.add(START, END) == 1


def test_entry_has_id_start_end_title_tags_and_tentative():
    calendar = spans.Calendar()
    calendar.add(START, END)
    assert calendar.entries() == [FIRST]


def test_entries_are_sorted_by_start_then_end_then_id():
    calendar = spans.Calendar()
    calendar.add("2024-05-03 09:00", "2024-05-03 10:00")
    calendar.add("2024-05-02 09:00", "2024-05-02 11:00")
    calendar.add("2024-05-02 09:00", "2024-05-02 10:00")
    calendar.add("2024-05-02 09:00", "2024-05-02 10:00")
    assert [entry["id"] for entry in calendar.entries()] == [3, 4, 2, 1]


def test_changing_the_result_does_not_change_the_calendar():
    calendar = spans.Calendar()
    calendar.add(START, END)
    result = calendar.entries()
    result[0]["start"] = "changed"
    result.clear()
    assert calendar.entries() == [FIRST]


@pytest.mark.parametrize("start, end", [
    ("2000-01-01 00:00", "2099-12-31 23:59"),
    ("2024-02-29 23:59", "2024-03-01 00:00"),
    (START, "2024-05-02 09:31"),
])
def test_accepts_times_at_the_limits(start, end):
    assert spans.Calendar().add(start, end) == 1


@pytest.mark.parametrize("value", [
    None, 5, START.encode(), ["2024-05-02 09:30"], "",
    "2024-5-02 09:30", "2024-05-02 9:30", "2024-05-02T09:30",
    "2024-05-02  09:30", " 2024-05-02 09:30", "2024-05-02 09:30 ",
    "2024-05-02 09:30\n", "2024-05-02 09:30:00", "2024-05-02",
    "1999-12-31 23:59", "2100-01-01 00:00", "2023-02-29 09:30",
    "2024-04-31 09:30", "2024-00-01 09:30", "2024-13-01 09:30",
    "2024-05-00 09:30", "2024-05-02 24:00", "2024-05-02 09:60",
    "２０２４-05-02 09:30", "2024-05-0\u0662 09:30",
])
def test_rejects_what_is_not_a_time(value):
    calendar = spans.Calendar()
    with pytest.raises(spans.BadTime):
        calendar.add(value, END)
    with pytest.raises(spans.BadTime):
        calendar.add(START, value)
    assert calendar.entries() == []


@pytest.mark.parametrize("start, end", [(START, START), (END, START)])
def test_rejects_start_not_before_end(start, end):
    with pytest.raises(spans.BadSpan):
        spans.Calendar().add(start, end)


def test_rejected_add_uses_no_id():
    calendar = spans.Calendar()
    with pytest.raises(spans.BadSpan):
        calendar.add(END, START)
    assert calendar.add(START, END) == 1


@pytest.mark.parametrize("error", [
    spans.BadValue, spans.BadTime, spans.BadSpan, spans.BadName,
    spans.NotFound, spans.Locked])
def test_errors_are_direct_subclasses_of_spans_error(error):
    assert error.__bases__ == (spans.SpansError,)
    assert spans.SpansError.__bases__ == (Exception,)


def day(*clocks):
    return [f"2024-05-02 {clock}" for clock in clocks]


def calendar_with(*entries):
    calendar = spans.Calendar()
    for start, end in entries:
        calendar.add(start, end)
    return calendar


def test_busy_example_of_the_requirement():
    calendar = calendar_with(
        day("09:00", "10:00"), day("10:00", "11:00"), day("13:00", "15:00"))
    assert calendar.busy(*day("09:30", "14:00")) == [
        day("09:30", "11:00"), day("13:00", "14:00")]


@pytest.mark.parametrize("entries, expected", [
    ([], []),
    ([("08:00", "09:00"), ("12:00", "13:00")], []),
    ([("10:00", "11:00")], [("10:00", "11:00")]),
    ([("08:00", "13:00")], [("09:00", "12:00")]),
    ([("09:00", "12:00")], [("09:00", "12:00")]),
    ([("10:00", "11:00"), ("10:00", "11:00")], [("10:00", "11:00")]),
    ([("10:30", "11:30"), ("10:00", "11:00")], [("10:00", "11:30")]),
    ([("09:30", "11:30"), ("10:00", "10:30"), ("11:00", "11:45")],
     [("09:30", "11:45")]),
    ([("10:01", "11:00"), ("09:30", "10:00")],
     [("09:30", "10:00"), ("10:01", "11:00")]),
])
def test_busy_joins_and_cuts_entries(entries, expected):
    calendar = calendar_with(*(day(*entry) for entry in entries))
    assert calendar.busy(*day("09:00", "12:00")) == [
        day(*pair) for pair in expected]


def test_busy_joins_across_days():
    calendar = calendar_with(
        ("2024-05-02 23:00", "2024-05-03 00:00"),
        ("2024-05-03 00:00", "2024-05-03 01:00"))
    assert calendar.busy("2024-05-01 00:00", "2024-05-04 00:00") == [
        ["2024-05-02 23:00", "2024-05-03 01:00"]]


def test_busy_does_not_change_the_calendar():
    calendar = calendar_with(day("09:00", "10:00"), day("10:00", "11:00"))
    before = calendar.entries()
    calendar.busy(*day("09:30", "10:30"))[0][0] = "changed"
    assert calendar.entries() == before


@pytest.mark.parametrize("start, end", [
    ("bad", END), (START, None), (END, "bad"), ("bad", START),
])
def test_busy_rejects_a_bad_time_before_a_bad_span(start, end):
    with pytest.raises(spans.BadTime):
        spans.Calendar().busy(start, end)


@pytest.mark.parametrize("start, end", [(START, START), (END, START)])
def test_busy_rejects_start_not_before_end(start, end):
    with pytest.raises(spans.BadSpan):
        spans.Calendar().busy(start, end)


def nested_list():
    value = []
    for _ in range(100_000):
        value = [value]
    return value


@pytest.mark.parametrize("value", [
    True, False, 2.0, 10**5000, -(10**5000), nested_list(), [10**5000],
], ids=[
    "true", "false", "float", "huge", "huge-negative", "nested", "huge-in-list",
])
@pytest.mark.parametrize("call", ["add", "busy", "free"])
def test_any_wrong_type_is_a_bad_time(call, value):
    method = getattr(spans.Calendar(), call)
    with pytest.raises(spans.BadTime):
        method(value, END)
    with pytest.raises(spans.BadTime):
        method(START, value)


@pytest.mark.parametrize("call", ["add", "busy", "free"])
def test_first_argument_of_the_signature_is_checked_first(call):
    method = getattr(spans.Calendar(), call)
    with pytest.raises(spans.BadTime, match="first"):
        method(end="second", start="first")


@pytest.mark.parametrize("start, end, error", [
    (END, START, spans.BadSpan),
    (START, START, spans.BadSpan),
    ("bad", END, spans.BadTime),
    (START, 10**5000, spans.BadTime),
], ids=["reversed", "empty", "bad-start", "huge-end"])
def test_failed_calls_change_nothing(start, end, error):
    calendar = calendar_with((START, END))
    for call in (calendar.add, calendar.busy, calendar.free):
        with pytest.raises(error):
            call(start, end)
    assert calendar.entries() == [FIRST]
    assert calendar.add(START, END) == 2


def test_get_returns_the_entry_as_entries_shows_it():
    calendar = calendar_with(day("11:00", "12:00"), day("09:00", "10:00"))
    assert [calendar.get(2), calendar.get(1)] == calendar.entries()


def test_changing_what_get_returns_does_not_change_the_calendar():
    calendar = calendar_with((START, END))
    calendar.get(1)["start"] = "changed"
    assert calendar.get(1) == FIRST


def test_remove_deletes_and_returns_only_that_entry():
    calendar = calendar_with((START, END), day("11:00", "12:00"))
    assert calendar.remove(1) == FIRST
    assert calendar.entries() == [calendar.get(2)]
    assert calendar.busy(*day("00:00", "23:00")) == [day("11:00", "12:00")]


def test_id_of_a_removed_entry_is_not_given_again():
    calendar = calendar_with((START, END), (START, END))
    calendar.remove(2)
    assert calendar.add(START, END) == 3


@pytest.mark.parametrize("call", ["get", "remove"])
@pytest.mark.parametrize("entry_id", [
    0, -1, 2, 3, 10**5000, -(10**5000),
], ids=["zero", "negative", "removed", "never-given", "huge", "huge-negative"])
def test_unknown_id_is_not_found(call, entry_id):
    calendar = calendar_with((START, END), (START, END))
    calendar.remove(2)
    before = calendar.entries()
    with pytest.raises(spans.NotFound):
        getattr(calendar, call)(entry_id)
    assert calendar.entries() == before
    assert calendar.add(START, END) == 3


@pytest.mark.parametrize("call", ["get", "remove"])
@pytest.mark.parametrize("value", [
    None, True, False, 1.0, "1", [1], nested_list(),
], ids=["none", "true", "false", "float", "text", "list", "nested"])
def test_id_that_is_not_an_integer_is_a_bad_value(call, value):
    calendar = calendar_with((START, END))
    with pytest.raises(spans.BadValue):
        getattr(calendar, call)(value)
    assert calendar.entries() == [FIRST]


@pytest.mark.parametrize("title", [
    "", "Lunch", "  spaced \n", "Ünïcode \u0662", "\0", "\ud800", "x" * 10_000,
], ids=["empty", "word", "spaces", "unicode", "nul", "surrogate", "long"])
def test_title_is_kept_as_given(title):
    calendar = spans.Calendar()
    calendar.add(START, END, title)
    calendar.add(START, END, title="other")
    assert calendar.change(2, title=title)["title"] == title
    assert [entry["title"] for entry in calendar.entries()] == [title, title]
    assert calendar.get(1)["title"] == title
    assert calendar.remove(1)["title"] == title


NOT_TITLES = [5, True, b"text", ["text"], 10**5000, nested_list()]
NOT_TITLE_IDS = ["int", "bool", "bytes", "list", "huge", "nested"]


@pytest.mark.parametrize("title", [None, *NOT_TITLES],
                         ids=["none", *NOT_TITLE_IDS])
def test_add_rejects_a_title_that_is_not_a_string(title):
    calendar = spans.Calendar()
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, title)
    assert calendar.entries() == []
    assert calendar.add(START, END) == 1


@pytest.mark.parametrize("start, end, title, error", [
    ("bad", END, None, spans.BadTime),
    (START, "bad", 5, spans.BadTime),
    (END, START, 5, spans.BadValue),
])
def test_add_checks_each_argument_before_the_span(start, end, title, error):
    with pytest.raises(error):
        spans.Calendar().add(start, end, title)


def meeting():
    """A calendar with one entry from 09:00 to 10:00, and that entry."""
    calendar = spans.Calendar()
    calendar.add(*day("09:00", "10:00"), "Meeting")
    return calendar, calendar.get(1)


@pytest.mark.parametrize("changes", [
    {},
    {"start": "2024-05-02 08:00"},
    {"end": "2024-05-02 11:00"},
    {"title": "Review"},
    {"title": ""},
    {"start": "2024-05-02 10:00", "end": "2024-05-02 11:00"},
    {"start": "2024-05-01 08:00", "end": "2024-05-01 09:00", "title": "Old"},
])
def test_change_replaces_only_what_is_given(changes):
    calendar, before = meeting()
    assert calendar.change(1, **changes) == {**before, **changes}
    assert calendar.entries() == [{**before, **changes}]


def test_change_takes_none_as_leave_as_it_is():
    calendar, before = meeting()
    assert calendar.change(1, None, None, None, None, None) == before


def test_changing_what_change_returns_does_not_change_the_calendar():
    calendar, before = meeting()
    calendar.change(1)["title"] = "changed"
    assert calendar.get(1) == before


def test_change_uses_no_id_and_moves_the_entry_in_order_and_busy():
    calendar = calendar_with(day("09:00", "10:00"), day("11:00", "12:00"))
    calendar.change(1, *day("13:00", "14:00"))
    assert [entry["id"] for entry in calendar.entries()] == [2, 1]
    assert calendar.busy(*day("00:00", "23:00")) == [
        day("11:00", "12:00"), day("13:00", "14:00")]
    assert calendar.add(START, END) == 3


@pytest.mark.parametrize("args, error", [
    ((1, "2024-05-02 10:00"), spans.BadSpan),
    ((1, None, "2024-05-02 09:00"), spans.BadSpan),
    ((1, END, START, "new"), spans.BadSpan),
    ((1, "bad", None, "new"), spans.BadTime),
    ((1, START, 5, "new"), spans.BadTime),
    ((1, START, END, 5), spans.BadValue),
    ((True, "bad"), spans.BadValue),
    ((2, "bad"), spans.BadTime),
    ((2, None, None, 5), spans.BadValue),
    ((2, END, START), spans.BadSpan),
    ((2, END), spans.NotFound),
    ((2,), spans.NotFound),
])
def test_failed_change_changes_nothing(args, error):
    calendar, before = meeting()
    with pytest.raises(error):
        calendar.change(*args)
    assert calendar.entries() == [before]
    assert calendar.add(START, END) == 2


@pytest.mark.parametrize("title", NOT_TITLES, ids=NOT_TITLE_IDS)
def test_change_rejects_a_title_that_is_not_a_string(title):
    calendar, before = meeting()
    with pytest.raises(spans.BadValue):
        calendar.change(1, title=title)
    assert calendar.get(1) == before


def test_removed_entry_cannot_be_changed():
    calendar, _ = meeting()
    calendar.remove(1)
    with pytest.raises(spans.NotFound):
        calendar.change(1, title="back")
    assert calendar.entries() == []


@pytest.mark.parametrize("minutes, expected", [
    (15, [day("08:45", "09:00"), day("10:00", "12:00")]),
    (30, [day("10:00", "12:00")]),
])
def test_free_example_of_the_requirement(minutes, expected):
    calendar, _ = meeting()
    assert calendar.free(*day("08:45", "12:00"), minutes) == expected


@pytest.mark.parametrize("entries, expected", [
    ([], [("09:00", "12:00")]),
    ([("08:00", "09:00"), ("12:00", "13:00")], [("09:00", "12:00")]),
    ([("08:00", "13:00")], []),
    ([("09:00", "12:00")], []),
    ([("08:00", "10:00"), ("11:00", "13:00")], [("10:00", "11:00")]),
    ([("10:00", "11:00")], [("09:00", "10:00"), ("11:00", "12:00")]),
    ([("10:30", "11:30"), ("10:00", "11:00"), ("11:30", "11:45")],
     [("09:00", "10:00"), ("11:45", "12:00")]),
    ([("09:01", "11:59")], [("09:00", "09:01"), ("11:59", "12:00")]),
])
def test_free_is_what_is_not_busy(entries, expected):
    calendar = calendar_with(*(day(*entry) for entry in entries))
    assert calendar.free(*day("09:00", "12:00")) == [
        day(*pair) for pair in expected]


@pytest.mark.parametrize("minutes, expected", [
    (59, [day("09:00", "10:00"), day("11:00", "12:00")]),
    (60, [day("09:00", "10:00"), day("11:00", "12:00")]),
    (61, []),
    (10**5000, []),
], ids=["shorter", "equal", "longer", "huge"])
def test_free_leaves_out_what_is_shorter_than_minutes(minutes, expected):
    calendar = calendar_with(day("10:00", "11:00"))
    assert calendar.free(*day("09:00", "12:00"), minutes=minutes) == expected


@pytest.mark.parametrize("minutes, expected", [
    (30, [[START, END]]),
    (31, []),
])
def test_free_time_of_an_empty_calendar_may_be_too_short(minutes, expected):
    assert spans.Calendar().free(START, END, minutes) == expected


def test_free_measures_stretches_across_days():
    start, end = "2024-02-28 23:00", "2024-03-01 01:00"
    calendar = spans.Calendar()
    # 1 hour, the 24 hours of the leap day and 1 hour.
    assert calendar.free(start, end, 26 * 60) == [[start, end]]
    assert calendar.free(start, end, 26 * 60 + 1) == []


def test_free_does_not_change_the_calendar():
    calendar, before = meeting()
    calendar.free(*day("08:00", "12:00"))[0][0] = "changed"
    assert calendar.entries() == [before]


@pytest.mark.parametrize("minutes", [
    0, -1, -(10**5000), None, True, False, 1.0, "1", [1], nested_list(),
], ids=["zero", "negative", "huge-negative", "none", "true", "false",
        "float", "text", "list", "nested"])
def test_free_rejects_minutes_that_are_not_a_positive_integer(minutes):
    with pytest.raises(spans.BadValue):
        spans.Calendar().free(START, END, minutes)


@pytest.mark.parametrize("start, end, minutes, error", [
    ("bad", END, 0, spans.BadTime),
    (START, "bad", 0, spans.BadTime),
    (END, START, 0, spans.BadValue),
    (END, START, 1, spans.BadSpan),
    (START, START, 1, spans.BadSpan),
])
def test_free_checks_each_argument_before_the_span(start, end, minutes, error):
    with pytest.raises(error):
        spans.Calendar().free(start, end, minutes)


class Backwards(str):
    """A string that compares and shows itself unlike its characters."""

    def __lt__(self, other):
        return str.__gt__(self, other)

    def __gt__(self, other):
        return str.__lt__(self, other)

    def __le__(self, other):
        return str.__ge__(self, other)

    def __ge__(self, other):
        return str.__le__(self, other)

    def __str__(self):
        return "something else"


def backwards(*clocks):
    return [Backwards(time) for time in day(*clocks)]


def assert_plain(values, expected):
    assert values == expected
    assert [type(value) for value in values] == [str] * len(expected)


def test_order_ignores_how_a_str_subclass_compares():
    calendar = spans.Calendar()
    calendar.add(*backwards("13:00", "14:00"), Backwards("late"))
    calendar.add(*backwards("09:00", "10:00"))
    assert [entry["id"] for entry in calendar.entries()] == [2, 1]
    assert calendar.busy(*backwards("08:00", "15:00")) == [
        day("09:00", "10:00"), day("13:00", "14:00")]
    assert calendar.free(*backwards("08:00", "15:00")) == [
        day("08:00", "09:00"), day("10:00", "13:00"), day("14:00", "15:00")]


def test_strings_of_a_str_subclass_are_returned_as_plain_str():
    calendar = spans.Calendar()
    calendar.add(*backwards("09:00", "10:00"), Backwards("title"))
    fields = ("start", "end", "title")
    entry = calendar.get(1)
    assert_plain([entry[name] for name in fields],
                 [*day("09:00", "10:00"), "title"])
    entry = calendar.change(1, *backwards("11:00", "12:00"), Backwards("new"))
    assert_plain([entry[name] for name in fields],
                 [*day("11:00", "12:00"), "new"])
    assert_plain(calendar.busy(*backwards("11:30", "13:00"))[0],
                 day("11:30", "12:00"))
    assert_plain(calendar.free(*backwards("10:00", "11:00"))[0],
                 day("10:00", "11:00"))


@pytest.mark.parametrize("call", ["add", "change"])
def test_str_subclass_cannot_get_past_the_check_of_the_span(call):
    calendar, before = meeting()
    first = () if call == "add" else (1,)
    with pytest.raises(spans.BadSpan):
        getattr(calendar, call)(*first, *backwards("12:00", "11:00"))
    assert calendar.entries() == [before]


@pytest.mark.parametrize("call", [
    lambda calendar: calendar.entries(),
    lambda calendar: calendar.get(1),
    lambda calendar: calendar.change(1),
    lambda calendar: calendar.remove(1),
    lambda calendar: calendar.busy(*day("08:00", "12:00")),
    lambda calendar: calendar.free(*day("08:00", "12:00")),
], ids=["entries", "get", "change", "remove", "busy", "free"])
def test_every_result_belongs_to_the_caller(call):
    calendar, _ = meeting()
    untouched, _ = meeting()
    result = call(calendar)
    expected = call(untouched)
    for inner in result if isinstance(result, list) else []:
        inner.clear()
    result.clear()
    # After remove, both calendars must be empty, otherwise both unchanged.
    assert calendar.entries() == untouched.entries()
    if untouched.entries():
        assert call(calendar) == expected


def tags_of(tags):
    """The tags that an entry added with the given ones has."""
    calendar = spans.Calendar()
    calendar.add(START, END, tags=tags)
    return calendar.get(1)["tags"]


@pytest.mark.parametrize("tags, expected", [
    ([" Work", "work", "Home"], ["home", "work"]),
    (("b", "a", "B "), ["a", "b"]),
    ([], []),
    ((), []),
    (["   A-1   "], ["a-1"]),
    (["x" * 20], ["x" * 20]),
    ([" " * 5 + "X" * 20 + " " * 5], ["x" * 20]),
    (["-", "0", "AZaz09"], ["-", "0", "azaz09"]),
])
def test_tags_are_cleaned_sorted_and_without_repeats(tags, expected):
    assert tags_of(tags) == expected


NOT_NAMES = [
    "", " ", "x" * 21, "a b", "a_b", "a.b", "work\n", "\twork", "\xa0work",
    "w\0", "Ünï", "\u212a", "\u0130", "\u0662", "２", None, 5, b"work",
    ["work"], 10**5000, nested_list(),
]
NOT_NAME_IDS = [
    "empty", "space", "long", "inner-space", "underscore", "dot", "newline",
    "tab", "no-break-space", "nul", "umlaut", "kelvin", "dotted-i",
    "arabic-digit", "wide-digit", "none", "int", "bytes", "list", "huge",
    "nested",
]


@pytest.mark.parametrize("name", NOT_NAMES, ids=NOT_NAME_IDS)
def test_add_and_change_reject_a_tag_that_is_not_a_name(name):
    calendar, before = meeting()
    with pytest.raises(spans.BadName):
        calendar.add(START, END, tags=["good", name])
    with pytest.raises(spans.BadName):
        calendar.change(1, title="new", tags=[name])
    assert calendar.entries() == [before]
    assert calendar.add(START, END) == 2


# None means no tag to entries and busy, so it is left out here.
@pytest.mark.parametrize(
    "name",
    [name for name in NOT_NAMES if name is not None],
    ids=[i for i in NOT_NAME_IDS if i != "none"])
def test_entries_and_busy_reject_a_tag_that_is_not_a_name(name):
    calendar = spans.Calendar()
    with pytest.raises(spans.BadName):
        calendar.entries(name)
    with pytest.raises(spans.BadName):
        calendar.busy(START, END, name)


NOT_TAG_LISTS = ["work", b"work", 5, {"work"}, {"work": 1}, iter(["work"])]
NOT_TAG_LIST_IDS = ["text", "bytes", "int", "set", "dict", "iterator"]


@pytest.mark.parametrize("tags", [None, *NOT_TAG_LISTS],
                         ids=["none", *NOT_TAG_LIST_IDS])
def test_add_rejects_tags_that_are_not_a_list_or_tuple(tags):
    calendar = spans.Calendar()
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, tags=tags)
    assert calendar.add(START, END) == 1


@pytest.mark.parametrize("tags", NOT_TAG_LISTS, ids=NOT_TAG_LIST_IDS)
def test_change_rejects_tags_that_are_not_a_list_or_tuple(tags):
    calendar, before = meeting()
    with pytest.raises(spans.BadValue):
        calendar.change(1, tags=tags)
    assert calendar.get(1) == before


@pytest.mark.parametrize("call, error", [
    (lambda c: c.add("bad", END, tags=["?"]), spans.BadTime),
    (lambda c: c.add(START, END, 5, ["?"]), spans.BadValue),
    (lambda c: c.add(END, START, tags=["?"]), spans.BadName),
    (lambda c: c.change(1, title=5, tags=["?"]), spans.BadValue),
    (lambda c: c.change(1, END, START, tags=["?"]), spans.BadName),
    (lambda c: c.change(2, tags=["?"]), spans.BadName),
    (lambda c: c.busy(START, "bad", "?"), spans.BadTime),
    (lambda c: c.busy(END, START, "?"), spans.BadName),
])
def test_tags_are_checked_in_the_order_of_the_signature(call, error):
    with pytest.raises(error):
        call(meeting()[0])


def test_change_keeps_or_replaces_all_tags():
    calendar = spans.Calendar()
    calendar.add(START, END, "", ["a", "b"])
    assert calendar.change(1, title="new")["tags"] == ["a", "b"]
    assert calendar.change(1, START, END, "new", None)["tags"] == ["a", "b"]
    assert calendar.change(1, tags=("C ", "c"))["tags"] == ["c"]
    assert calendar.change(1, tags=[])["tags"] == []
    assert calendar.get(1)["tags"] == []


def tagged_calendar():
    calendar = spans.Calendar()
    calendar.add(*day("13:00", "14:00"), tags=["work"])
    calendar.add(*day("09:00", "10:00"), tags=["home", "work"])
    calendar.add(*day("10:00", "11:00"), tags=["home"])
    calendar.add(*day("15:00", "16:00"))
    return calendar


@pytest.mark.parametrize("tag, ids, busy", [
    (None, [2, 3, 1, 4],
     [("09:00", "11:00"), ("13:00", "14:00"), ("15:00", "16:00")]),
    (" WORK ", [2, 1], [("09:00", "10:00"), ("13:00", "14:00")]),
    ("home", [2, 3], [("09:00", "11:00")]),
    ("nobody", [], []),
])
def test_entries_and_busy_look_only_at_the_tag(tag, ids, busy):
    calendar = tagged_calendar()
    assert [entry["id"] for entry in calendar.entries(tag)] == ids
    assert calendar.busy(*day("08:00", "17:00"), tag=tag) == [
        day(*pair) for pair in busy]


@pytest.mark.parametrize("call", [
    lambda calendar: calendar.get(1),
    lambda calendar: calendar.change(1),
    lambda calendar: calendar.change(1, title="new"),
    lambda calendar: calendar.entries()[0],
    lambda calendar: calendar.entries("a")[0],
])
def test_tag_lists_belong_to_the_caller(call):
    calendar = spans.Calendar()
    calendar.add(START, END, tags=["a"])
    call(calendar)["tags"].append("b")
    assert calendar.get(1)["tags"] == ["a"]


def test_given_tag_list_is_neither_kept_nor_changed():
    given = ["B", "a"]
    calendar = spans.Calendar()
    calendar.add(START, END, tags=given)
    assert given == ["B", "a"]
    given.append("c")
    assert calendar.get(1)["tags"] == ["a", "b"]
    calendar.change(1, tags=given)
    given.clear()
    assert calendar.get(1)["tags"] == ["a", "b", "c"]


class Stubborn(Backwards):
    """A string that also strips and lowers unlike its characters."""

    def strip(self, chars=None):
        return "other"

    def lower(self):
        return "other"


def test_tags_of_a_str_subclass_are_cleaned_by_their_characters():
    calendar = spans.Calendar()
    calendar.add(START, END, tags=[Stubborn(" B "), Stubborn("a"), "b"])
    assert_plain(calendar.get(1)["tags"], ["a", "b"])
    assert len(calendar.entries(Stubborn("A "))) == 1
    assert calendar.busy(START, END, Stubborn("B")) == [[START, END]]


@pytest.mark.parametrize("tentative", [True, False])
def test_add_stores_tentative_as_the_last_argument(tentative):
    calendar = spans.Calendar()
    calendar.add(START, END, "", [], tentative)
    expected = {**FIRST, "tentative": tentative}
    assert calendar.get(1) == expected
    assert calendar.entries() == [expected]
    assert calendar.remove(1) == expected


@pytest.mark.parametrize("before", [True, False])
def test_change_keeps_or_replaces_tentative(before):
    calendar = spans.Calendar()
    calendar.add(START, END, tentative=before)
    assert calendar.change(1, title="new")["tentative"] is before
    assert calendar.change(1, tentative=None)["tentative"] is before
    other = not before
    assert calendar.change(1, None, None, None, None, other)[
        "tentative"] is other
    assert calendar.get(1)["tentative"] is other


NOT_BOOLS = [0, 1, 1.0, "True", "", [], [True], 10**5000, nested_list()]
NOT_BOOL_IDS = ["zero", "one", "float", "text", "empty-text", "empty-list",
                "list", "huge", "nested"]


@pytest.mark.parametrize("value", [None, *NOT_BOOLS],
                         ids=["none", *NOT_BOOL_IDS])
def test_add_rejects_tentative_that_is_not_a_bool(value):
    calendar = spans.Calendar()
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, tentative=value)
    assert calendar.entries() == []
    assert calendar.add(START, END) == 1


@pytest.mark.parametrize("value", NOT_BOOLS, ids=NOT_BOOL_IDS)
def test_change_rejects_tentative_that_is_not_a_bool(value):
    calendar, before = meeting()
    with pytest.raises(spans.BadValue):
        calendar.change(1, title="new", tentative=value)
    assert calendar.entries() == [before]


@pytest.mark.parametrize("call, error", [
    (lambda c: c.add("bad", END, tentative=1), spans.BadTime),
    (lambda c: c.add(START, END, tags=["?"], tentative=1), spans.BadName),
    (lambda c: c.add(END, START, tentative=1), spans.BadValue),
    (lambda c: c.change(1, tags=["?"], tentative=1), spans.BadName),
    (lambda c: c.change(1, END, START, tentative=1), spans.BadValue),
    (lambda c: c.change(2, tentative=1), spans.BadValue),
])
def test_tentative_is_checked_last_of_the_arguments(call, error):
    with pytest.raises(error):
        call(meeting()[0])


@pytest.mark.parametrize("certain, busy, free", [
    ([], [], [("09:00", "12:00")]),
    ([("10:00", "11:00")], [("10:00", "11:00")],
     [("09:00", "10:00"), ("11:00", "12:00")]),
    ([("09:30", "10:00"), ("10:30", "11:00")],
     [("09:30", "10:00"), ("10:30", "11:00")],
     [("09:00", "09:30"), ("10:00", "10:30"), ("11:00", "12:00")]),
])
def test_tentative_entry_can_be_ignored_by_busy_and_free(certain, busy, free):
    calendar = calendar_with(*(day(*entry) for entry in certain))
    calendar.add(*day("09:00", "12:00"), tags=["a"], tentative=True)
    span = day("09:00", "12:00")
    assert calendar.busy(*span, tentative=False) == [
        day(*pair) for pair in busy]
    assert calendar.free(*span, tentative=False) == [
        day(*pair) for pair in free]
    assert calendar.busy(*span, "a", False) == []
    assert calendar.busy(*span, "a") == [span]
    assert calendar.busy(*span) == [span]
    assert calendar.free(*span) == []
    assert len(calendar.entries("a")) == 1


def test_busy_and_free_follow_a_change_of_tentative():
    calendar, _ = meeting()
    span = day("09:00", "10:00")
    for tentative, busy, free in ((True, [], [span]), (False, [span], [])):
        calendar.change(1, tentative=tentative)
        assert calendar.busy(*span) == [span]
        assert calendar.free(*span) == []
        assert calendar.busy(*span, tentative=False) == busy
        assert calendar.free(*span, tentative=False) == free


def test_tentative_example_of_the_requirement():
    calendar = spans.Calendar()
    calendar.add(*day("09:00", "10:00"), tentative=True)
    span = ("2024-05-02 00:00", "2024-05-03 00:00")
    assert calendar.busy(*span) == [day("09:00", "10:00")]
    assert calendar.busy(*span, tentative=False) == []


@pytest.mark.parametrize("tentative, expected", [
    (True, [("09:00", "09:30"), ("11:30", "12:00")]),
    (False, [("09:00", "10:30"), ("11:30", "12:00")]),
])
def test_free_takes_tentative_after_minutes(tentative, expected):
    calendar = calendar_with(day("10:30", "11:30"))
    calendar.add(*day("09:30", "10:30"), tentative=True)
    assert calendar.free(*day("09:00", "12:00"), 30, tentative) == [
        day(*pair) for pair in expected]


def test_free_keeps_to_working_hours_without_tentative_entries():
    calendar = spans.Calendar()
    calendar.set_hours(4, "09:00", "11:00")
    calendar.add(*day("09:00", "10:00"), tentative=True)
    span = day("08:00", "12:00")
    assert calendar.free(*span) == [day("10:00", "11:00")]
    assert calendar.free(*span, tentative=False) == [day("09:00", "11:00")]


@pytest.mark.parametrize("value", [None, *NOT_BOOLS],
                         ids=["none", *NOT_BOOL_IDS])
@pytest.mark.parametrize("method", ["busy", "free"])
def test_busy_and_free_reject_tentative_that_is_not_a_bool(method, value):
    with pytest.raises(spans.BadValue):
        getattr(spans.Calendar(), method)(START, END, tentative=value)


@pytest.mark.parametrize("call, error", [
    (lambda c: c.busy("bad", END, tentative=1), spans.BadTime),
    (lambda c: c.busy(START, END, "?", 1), spans.BadName),
    (lambda c: c.busy(END, START, tentative=1), spans.BadValue),
    (lambda c: c.free(START, "bad", tentative=1), spans.BadTime),
    (lambda c: c.free(END, START, 0, 1), spans.BadValue),
    (lambda c: c.free(END, START, tentative=1), spans.BadValue),
    (lambda c: c.free(END, START, tentative=False), spans.BadSpan),
])
def test_tentative_of_busy_and_free_is_checked_in_order(call, error):
    with pytest.raises(error):
        call(spans.Calendar())


def locked_meeting():
    """The calendar of meeting, locked, and its entry."""
    calendar, entry = meeting()
    calendar.lock()
    return calendar, entry


def test_new_calendar_is_unlocked():
    assert spans.Calendar().locked() is False


def test_lock_and_unlock_always_work_and_return_none():
    calendar = spans.Calendar()
    assert calendar.unlock() is None
    assert calendar.locked() is False
    for _ in range(2):
        assert calendar.lock() is None
        assert calendar.locked() is True
    for _ in range(2):
        assert calendar.unlock() is None
        assert calendar.locked() is False


def test_lock_holds_for_one_calendar_only():
    locked_meeting()
    assert spans.Calendar().add(START, END) == 1


def test_locked_example_of_the_requirement():
    calendar = spans.Calendar()
    calendar.lock()
    with pytest.raises(spans.Locked):
        calendar.remove("x")
    assert calendar.entries() == []


# Good calls, calls that change nothing, and calls with every kind of error.
CHANGING_CALLS = {
    "add": lambda c: c.add(START, END),
    "add-bad-time": lambda c: c.add("bad", END),
    "add-bad-span": lambda c: c.add(END, START),
    "add-bad-rest": lambda c: c.add(START, END, 5, ["?"], 1),
    "add-no-arguments": lambda c: c.add(),
    "add-unknown-argument": lambda c: c.add(START, END, self=1),
    "change": lambda c: c.change(1, title="new"),
    "change-nothing": lambda c: c.change(1),
    "change-bad-id": lambda c: c.change("x", "bad"),
    "change-unknown-id": lambda c: c.change(2),
    "change-no-arguments": lambda c: c.change(),
    "remove": lambda c: c.remove(1),
    "remove-bad-id": lambda c: c.remove(nested_list()),
    "remove-unknown-id": lambda c: c.remove(2),
    "remove-too-many-arguments": lambda c: c.remove(1, 2),
    "repeat": lambda c: c.repeat(1, 7, 3),
    "repeat-bad-arguments": lambda c: c.repeat("x", 0, 0),
    "repeat-unknown-id": lambda c: c.repeat(2, 7, 3),
    "repeat-too-late": lambda c: c.repeat(1, 10**9, 1),
    "repeat-no-arguments": lambda c: c.repeat(),
    "set_hours": lambda c: c.set_hours(1, "09:00", "17:00"),
    "set_hours-bad-arguments": lambda c: c.set_hours(0, "bad", None),
    "set_hours-no-arguments": lambda c: c.set_hours(),
    "clear_hours": lambda c: c.clear_hours(1),
    "clear_hours-bad-weekday": lambda c: c.clear_hours("x"),
    "clear": lambda c: c.clear(START, END),
    "clear-nothing": lambda c: c.clear(*day("11:00", "12:00")),
    "clear-bad-arguments": lambda c: c.clear("bad", None, "?"),
    "clear-no-arguments": lambda c: c.clear(),
    "rename_tag": lambda c: c.rename_tag("a", "b"),
    "rename_tag-bad-arguments": lambda c: c.rename_tag("?", None),
    "rename_tag-unknown-tag": lambda c: c.rename_tag("a", "b"),
    "rename_tag-no-arguments": lambda c: c.rename_tag(),
    "undo": lambda c: c.undo(),
    "undo-too-many-arguments": lambda c: c.undo(1),
}


@pytest.mark.parametrize("call", CHANGING_CALLS.values(),
                         ids=CHANGING_CALLS.keys())
def test_locked_calendar_rejects_every_call_that_could_change_it(call):
    calendar, before = locked_meeting()
    with pytest.raises(spans.Locked):
        call(calendar)
    assert calendar.locked() is True
    assert calendar.entries() == [before]
    calendar.unlock()
    assert calendar.add(START, END) == 2


def test_locked_calendar_can_be_read():
    calendar, before = locked_meeting()
    assert calendar.get(1) == before
    assert calendar.entries() == [before]
    assert calendar.conflicts() == []
    assert calendar.busy(*day("09:00", "11:00")) == [day("09:00", "10:00")]
    assert calendar.free(*day("09:00", "11:00")) == [day("10:00", "11:00")]


def test_reading_a_locked_calendar_still_checks_the_arguments():
    calendar, _ = locked_meeting()
    with pytest.raises(spans.NotFound):
        calendar.get(2)
    with pytest.raises(spans.BadName):
        calendar.entries("?")


def test_unlocked_calendar_can_be_changed_again():
    calendar, _ = locked_meeting()
    calendar.unlock()
    assert calendar.change(1, title="new")["title"] == "new"
    assert calendar.remove(1)["title"] == "new"
    assert calendar.add(START, END) == 2


def test_every_method_is_known_to_change_the_contents_or_not():
    # A new method must be listed here, and in CHANGING_CALLS if it can change
    # the contents, so that it cannot miss the lock unnoticed.
    changing = {name.split("-")[0] for name in CHANGING_CALLS}
    others = {"get", "entries", "conflicts", "busy", "free", "lock", "unlock",
              "locked", "hours", "totals", "to_text",
              "tags"}
    public = {name for name in vars(spans.Calendar) if not name.startswith("_")}
    assert public == changing | others


def test_undo_of_a_new_calendar_returns_false():
    calendar = spans.Calendar()
    assert calendar.undo() is False
    assert calendar.undo() is False
    assert calendar.add(START, END) == 1


def test_undone_id_is_not_given_again():
    calendar = spans.Calendar()
    calendar.add(START, END)
    assert calendar.undo() is True
    assert calendar.entries() == []
    assert calendar.add(START, END) == 2


def test_undo_takes_back_every_step_in_turn():
    calendar = spans.Calendar()
    states = [calendar.entries()]
    for call in (
            lambda: calendar.add(START, END, "a", ["x"]),
            lambda: calendar.add(*day("11:00", "12:00"), tentative=True),
            lambda: calendar.change(1, *day("13:00", "14:00"), "b", ["y"]),
            lambda: calendar.remove(2),
            lambda: calendar.change(1, tentative=True),
            lambda: calendar.remove(1)):
        call()
        states.append(calendar.entries())
    for expected in reversed(states[:-1]):
        assert calendar.undo() is True
        assert calendar.entries() == expected
    assert calendar.undo() is False


def test_undo_has_no_limit():
    calendar = spans.Calendar()
    for _ in range(2000):
        calendar.add(START, END)
    assert all(calendar.undo() for _ in range(2000))
    assert calendar.entries() == []
    assert calendar.undo() is False


def test_an_undo_cannot_be_undone():
    calendar = calendar_with((START, END), (START, END))
    calendar.undo()
    calendar.undo()
    assert calendar.undo() is False
    assert calendar.entries() == []


def test_new_change_after_undo_is_the_next_to_take_back():
    calendar = calendar_with((START, END), (START, END))
    calendar.undo()
    calendar.add(START, END)
    calendar.undo()
    assert calendar.entries() == [FIRST]
    calendar.undo()
    assert calendar.entries() == []


@pytest.mark.parametrize("call", [
    lambda c: c.change(1),
    lambda c: c.change(1, title="Meeting", tags=[], tentative=False),
    lambda c: c.change(1, *day("09:00", "10:00")),
    lambda c: c.add(END, START),
    lambda c: c.change(1, title=5),
    lambda c: c.remove(2),
    lambda c: c.entries(),
    lambda c: c.lock() or c.unlock(),
], ids=["change-nothing", "change-same", "change-same-times", "bad-add",
        "bad-change", "bad-remove", "read", "lock"])
def test_what_changes_nothing_is_no_step(call):
    calendar, _ = meeting()
    try:
        call(calendar)
    except spans.SpansError:
        pass
    assert calendar.undo() is True
    assert calendar.entries() == []
    assert calendar.undo() is False


@pytest.mark.parametrize("call", [
    lambda c: c.get(1),
    lambda c: c.entries()[0],
    lambda c: c.change(1),
    lambda c: c.remove(1),
])
def test_changing_a_result_does_not_change_what_undo_brings_back(call):
    calendar = spans.Calendar()
    calendar.add(START, END, tags=["a"])
    calendar.change(1, title="new")
    result = call(calendar)
    result["tags"].append("b")
    result["start"] = "changed"
    if calendar.entries():
        calendar.remove(1)
    calendar.undo()
    assert calendar.get(1) == {**FIRST, "title": "new", "tags": ["a"]}


def test_changing_a_removed_result_does_not_change_what_undo_brings_back():
    calendar, before = meeting()
    calendar.remove(1).clear()
    calendar.undo()
    assert calendar.entries() == [before]


def test_undo_keeps_the_calendar_unlocked():
    calendar, _ = meeting()
    calendar.undo()
    assert calendar.locked() is False


def test_one_call_that_makes_many_changes_is_one_step():
    class Doubling(spans.Calendar):
        @spans._changes_contents
        def add_twice(self):
            self.add(START, END)
            self.add(START, END)

    calendar = Doubling()
    calendar.add(START, END)
    calendar.add_twice()
    assert calendar.undo() is True
    assert calendar.entries() == [FIRST]
    assert calendar.undo() is True
    assert calendar.undo() is False


def test_repeat_example_of_the_requirement():
    calendar = calendar_with((START, END))
    assert calendar.repeat(1, 7, 3) == [2, 3, 4]
    assert [(entry["start"], entry["end"]) for entry in calendar.entries()] == [
        (f"2024-05-{date} 09:30", f"2024-05-{date} 10:00")
        for date in ("02", "09", "16", "23")]


def test_repeat_copies_everything_but_id_and_date():
    calendar = spans.Calendar()
    calendar.add("2024-02-27 23:00", "2024-02-28 01:00", "Night", ["a"], True)
    original = calendar.get(1)
    assert calendar.repeat(1, 1, 2) == [2, 3]
    assert calendar.get(1) == original
    assert calendar.get(2) == {**original, "id": 2,
                               "start": "2024-02-28 23:00",
                               "end": "2024-02-29 01:00"}
    assert calendar.get(3) == {**original, "id": 3,
                               "start": "2024-02-29 23:00",
                               "end": "2024-03-01 01:00"}


def test_copies_are_not_linked_to_the_original():
    calendar = spans.Calendar()
    calendar.add(START, END, tags=["a"])
    calendar.repeat(1, 1, 2)
    calendar.change(1, title="new", tags=["b"])
    calendar.remove(2)
    assert calendar.get(3)["title"] == ""
    assert calendar.get(3)["tags"] == ["a"]


def test_repeat_is_one_step_and_its_ids_are_not_given_again():
    calendar = calendar_with((START, END))
    calendar.repeat(1, 1, 3)
    assert calendar.undo() is True
    assert calendar.entries() == [FIRST]
    assert calendar.add(START, END) == 5


@pytest.mark.parametrize("end, days, count", [
    ("2099-12-24 23:59", 7, 1),
    ("2099-12-01 10:00", 10, 3),
])
def test_repeat_up_to_the_end_of_2099(end, days, count):
    calendar = calendar_with((end[:10] + " 00:00", end))
    last = calendar.repeat(1, days, count)[-1]
    assert calendar.get(last)["end"] == "2099-12-31" + end[10:]


@pytest.mark.parametrize("start, end, days, count", [
    ("2099-12-24 10:00", "2099-12-24 11:00", 8, 1),
    ("2099-12-24 10:00", "2099-12-24 11:00", 1, 8),
    ("2099-12-30 23:00", "2099-12-31 01:00", 1, 1),
    (START, END, 10**5000, 1),
    (START, END, 1, 10**5000),
], ids=["days", "count", "only-end", "huge-days", "huge-count"])
def test_repeat_after_2099_changes_nothing(start, end, days, count):
    calendar = calendar_with((start, end))
    before = calendar.entries()
    with pytest.raises(spans.BadTime):
        calendar.repeat(1, days, count)
    assert calendar.entries() == before
    assert calendar.add(START, END) == 2


@pytest.mark.parametrize("args, error", [
    (("1", 1, 1), spans.BadValue),
    ((True, 1, 1), spans.BadValue),
    ((2, 0, 1), spans.BadValue),
    ((1, -1, 1), spans.BadValue),
    ((1, 1.0, 1), spans.BadValue),
    ((1, True, 1), spans.BadValue),
    ((1, None, 1), spans.BadValue),
    ((1, 1, 0), spans.BadValue),
    ((1, 1, "1"), spans.BadValue),
    ((2, 10**9, 1), spans.NotFound),
])
def test_failed_repeat_changes_nothing(args, error):
    calendar, before = meeting()
    with pytest.raises(error):
        calendar.repeat(*args)
    assert calendar.entries() == [before]
    assert calendar.add(START, END) == 2


def test_repeat_can_make_very_many_copies():
    calendar = calendar_with(("2000-01-01 09:00", "2000-01-01 10:00"))
    ids = calendar.repeat(1, 1, 36524)
    assert ids == list(range(2, 36526))
    assert calendar.get(ids[-1])["start"] == "2099-12-31 09:00"


def test_conflicts_example_of_the_requirement():
    calendar = calendar_with(day("09:00", "11:00"), day("10:00", "12:00"),
                             day("11:00", "13:00"))
    assert calendar.conflicts() == [[1, 2], [2, 3]]


@pytest.mark.parametrize("entries, expected", [
    ([], []),
    ([("09:00", "10:00")], []),
    ([("09:00", "10:00"), ("10:00", "11:00")], []),
    ([("10:00", "11:00"), ("09:00", "10:00")], []),
    ([("09:00", "10:01"), ("10:00", "11:00")], [[1, 2]]),
    ([("09:00", "10:00"), ("09:00", "10:00")], [[1, 2]]),
    ([("09:00", "10:00"), ("09:00", "11:00")], [[1, 2]]),
    ([("10:00", "11:00"), ("09:00", "12:00")], [[1, 2]]),
    ([("11:00", "13:00"), ("10:00", "12:00"), ("09:00", "11:00")],
     [[1, 2], [2, 3]]),
    ([("14:00", "15:00"), ("09:00", "17:00"), ("10:00", "11:00"),
      ("10:30", "14:30")], [[1, 2], [1, 4], [2, 3], [2, 4], [3, 4]]),
])
def test_conflicts_are_all_overlapping_pairs_in_order(entries, expected):
    calendar = calendar_with(*(day(*entry) for entry in entries))
    assert calendar.conflicts() == expected


def test_conflicts_across_days():
    calendar = calendar_with(
        ("2024-05-02 23:00", "2024-05-03 01:00"),
        ("2024-05-03 00:59", "2024-05-03 02:00"),
        ("2024-05-04 00:00", "2024-05-04 02:00"))
    assert calendar.conflicts() == [[1, 2]]


def test_conflicts_treats_tentative_entries_like_all_others():
    calendar = spans.Calendar()
    calendar.add(START, END, tentative=True)
    calendar.add(START, END, tentative=True)
    calendar.add(START, END)
    assert calendar.conflicts() == [[1, 2], [1, 3], [2, 3]]


def test_conflicts_follow_changes_and_undo():
    calendar = calendar_with((START, END), (START, END))
    calendar.change(2, *day("11:00", "12:00"))
    assert calendar.conflicts() == []
    calendar.undo()
    assert calendar.conflicts() == [[1, 2]]
    calendar.remove(1)
    assert calendar.conflicts() == []


def test_conflicts_result_belongs_to_the_caller_and_is_no_step():
    calendar = calendar_with((START, END), (START, END))
    result = calendar.conflicts()
    result[0].clear()
    result.clear()
    assert calendar.conflicts() == [[1, 2]]
    calendar.undo()
    assert calendar.entries() == [FIRST]


# 2024-05-02 is a Thursday, so weekday 4.
def working(*hours):
    """A calendar with the given (weekday, start, end) working hours."""
    calendar = spans.Calendar()
    for weekday, start, end in hours:
        calendar.set_hours(weekday, start, end)
    return calendar


def test_hours_are_set_replaced_cleared_and_sorted():
    calendar = spans.Calendar()
    assert calendar.hours() == []
    assert calendar.set_hours(7, "00:00", "24:00") is None
    calendar.set_hours(1, "08:00", "12:00")
    calendar.set_hours(1, "09:00", "17:00")
    assert calendar.hours() == [[1, "09:00", "17:00"], [7, "00:00", "24:00"]]
    assert calendar.clear_hours(7) is None
    assert calendar.clear_hours(7) is None
    assert calendar.hours() == [[1, "09:00", "17:00"]]


def test_hours_result_belongs_to_the_caller():
    calendar = working((1, "09:00", "17:00"))
    result = calendar.hours()
    result[0].clear()
    result.clear()
    assert calendar.hours() == [[1, "09:00", "17:00"]]


def test_hours_are_kept_as_plain_values():
    class Number(int):
        pass

    calendar = working((Number(2), Backwards("09:00"), Backwards("24:00")))
    [[weekday, *times]] = calendar.hours()
    assert type(weekday) is int
    assert_plain(times, ["09:00", "24:00"])


@pytest.mark.parametrize("value", [
    None, 900, b"09:00", "", "9:00", "09:0", "09.00", " 09:00", "09:00 ",
    "09:00\n", "09:60", "24:01", "25:00", "0\u0669:00", START, nested_list(),
])
def test_set_hours_rejects_what_is_not_a_time_of_day(value):
    calendar = spans.Calendar()
    with pytest.raises(spans.BadTime):
        calendar.set_hours(1, value, "24:00")
    with pytest.raises(spans.BadTime):
        calendar.set_hours(1, "00:00", value)
    assert calendar.hours() == []


@pytest.mark.parametrize("args, error", [
    ((1, "24:00", "24:00"), spans.BadTime),
    ((1, "10:00", "10:00"), spans.BadSpan),
    ((1, "10:00", "09:00"), spans.BadSpan),
    ((1, "23:00", "00:00"), spans.BadSpan),
    ((0, "bad", "bad"), spans.BadValue),
    ((8, "09:00", "10:00"), spans.BadValue),
    ((True, "09:00", "10:00"), spans.BadValue),
    ((1.0, "09:00", "10:00"), spans.BadValue),
    (("1", "09:00", "10:00"), spans.BadValue),
    ((10**5000, "09:00", "10:00"), spans.BadValue),
])
def test_failed_set_hours_changes_nothing_and_is_no_step(args, error):
    calendar = working((1, "08:00", "09:00"))
    with pytest.raises(error):
        calendar.set_hours(*args)
    assert calendar.hours() == [[1, "08:00", "09:00"]]
    assert calendar.undo() is True
    assert calendar.undo() is False


@pytest.mark.parametrize("weekday", [None, 0, 8, True, 1.0, "1", [1]])
def test_clear_hours_rejects_what_is_not_a_weekday(weekday):
    with pytest.raises(spans.BadValue):
        spans.Calendar().clear_hours(weekday)


def test_undo_takes_back_changes_of_hours_and_entries_in_turn():
    calendar = spans.Calendar()
    states = [([], [])]
    for call in (
            lambda: calendar.set_hours(1, "09:00", "17:00"),
            lambda: calendar.add(START, END),
            lambda: calendar.set_hours(1, "10:00", "11:00"),
            lambda: calendar.clear_hours(1)):
        call()
        states.append((calendar.hours(), calendar.entries()))
    for expected in reversed(states[:-1]):
        assert calendar.undo() is True
        assert (calendar.hours(), calendar.entries()) == expected
    assert calendar.undo() is False


@pytest.mark.parametrize("call", [
    lambda c: c.set_hours(1, "09:00", "17:00"),
    lambda c: c.clear_hours(2),
    lambda c: c.hours(),
], ids=["same-hours", "clear-none", "read"])
def test_what_changes_no_hours_is_no_step(call):
    calendar = working((1, "09:00", "17:00"))
    call(calendar)
    assert calendar.undo() is True
    assert calendar.undo() is False


def test_locked_calendar_still_shows_hours():
    calendar = working((1, "09:00", "17:00"))
    calendar.lock()
    assert calendar.hours() == [[1, "09:00", "17:00"]]


@pytest.mark.parametrize("minutes, expected", [
    (1, [day("09:00", "10:00"), day("11:00", "17:00")]),
    (61, [day("11:00", "17:00")]),
    (361, []),
])
def test_free_is_cut_to_the_hours_before_minutes(minutes, expected):
    calendar = working((4, "09:00", "17:00"))
    calendar.add(*day("10:00", "11:00"))
    assert calendar.free(*day("00:00", "23:59"), minutes) == expected


@pytest.mark.parametrize("start, end, expected", [
    ("08:00", "10:00", [day("09:00", "10:00")]),
    ("10:00", "11:00", [day("10:00", "11:00")]),
    ("06:00", "09:00", []),
    ("17:00", "18:00", []),
])
def test_free_stays_between_start_and_end(start, end, expected):
    calendar = working((4, "09:00", "17:00"))
    assert calendar.free(*day(start, end)) == expected


def test_free_has_nothing_on_days_without_hours():
    calendar = working((1, "09:00", "10:00"))
    assert calendar.free(*day("00:00", "23:59")) == []
    assert calendar.free("2024-05-01 00:00", "2024-05-15 00:00") == [
        ["2024-05-06 09:00", "2024-05-06 10:00"],
        ["2024-05-13 09:00", "2024-05-13 10:00"]]


def test_free_goes_on_across_midnight():
    calendar = working((4, "22:00", "24:00"), (5, "00:00", "02:00"))
    span = ("2024-05-02 00:00", "2024-05-04 00:00")
    stretch = ["2024-05-02 22:00", "2024-05-03 02:00"]
    assert calendar.free(*span, 240) == [stretch]
    assert calendar.free(*span, 241) == []


def test_free_up_to_the_end_of_2099():
    calendar = working((4, "00:00", "24:00"))
    span = ["2099-12-31 00:00", "2099-12-31 23:59"]
    assert calendar.free(*span) == [span]


def test_free_without_hours_again_and_busy_unchanged():
    calendar = working((1, "09:00", "10:00"))
    calendar.add(START, END)
    assert calendar.busy(*day("00:00", "23:00")) == [[START, END]]
    calendar.clear_hours(1)
    assert calendar.free(*day("09:00", "10:00")) == [day("09:00", "09:30")]


def spans_of(calendar):
    """The (id, start, end) of each entry, with times of day only."""
    return [(entry["id"], entry["start"][11:], entry["end"][11:])
            for entry in calendar.entries()]


def test_clear_example_of_the_requirement():
    calendar = calendar_with(day("09:00", "12:00"))
    assert calendar.clear(*day("10:00", "11:00")) == [1]
    assert spans_of(calendar) == [(1, "09:00", "10:00"), (2, "11:00", "12:00")]


@pytest.mark.parametrize("entry, left", [
    (("10:00", "11:00"), []),
    (("10:15", "10:45"), []),
    (("10:00", "10:30"), []),
    (("10:30", "11:00"), []),
    (("09:00", "10:30"), [(1, "09:00", "10:00")]),
    (("09:00", "11:00"), [(1, "09:00", "10:00")]),
    (("10:30", "12:00"), [(1, "11:00", "12:00")]),
    (("10:00", "12:00"), [(1, "11:00", "12:00")]),
    (("09:59", "11:01"), [(1, "09:59", "10:00"), (2, "11:00", "11:01")]),
])
def test_clear_keeps_only_what_is_outside(entry, left):
    calendar = calendar_with(day(*entry))
    assert calendar.clear(*day("10:00", "11:00")) == [1]
    assert spans_of(calendar) == left


@pytest.mark.parametrize("entry", [
    ("08:00", "09:00"), ("09:00", "10:00"), ("11:00", "12:00"),
    ("12:00", "13:00"),
])
def test_clear_leaves_what_only_touches_or_is_apart(entry):
    calendar = calendar_with(day(*entry))
    before = calendar.entries()
    assert calendar.clear(*day("10:00", "11:00")) == []
    assert calendar.entries() == before
    assert calendar.undo() is True
    assert calendar.entries() == []


def test_clear_across_days():
    calendar = calendar_with(("2024-05-01 09:00", "2024-05-04 09:00"))
    calendar.clear("2024-05-02 00:00", "2024-05-03 00:00")
    assert [(entry["start"], entry["end"]) for entry in calendar.entries()] == [
        ("2024-05-01 09:00", "2024-05-02 00:00"),
        ("2024-05-03 00:00", "2024-05-04 09:00")]


def test_clear_splits_with_the_same_title_tags_and_tentative():
    calendar = spans.Calendar()
    calendar.add(*day("09:00", "12:00"), "Work", ["a", "b"], True)
    original = calendar.get(1)
    calendar.clear(*day("10:00", "11:00"))
    assert calendar.get(1) == {**original, "end": day("10:00")[0]}
    assert calendar.get(2) == {**original, "id": 2, "start": day("11:00")[0]}


def test_clear_gives_new_ids_in_the_order_of_the_old_ones():
    calendar = calendar_with(
        day("09:30", "12:00"), day("09:00", "13:00"), day("08:00", "14:00"))
    # Brought back by undo, so that it is no longer stored in the order of ids.
    calendar.remove(1)
    calendar.undo()
    assert calendar.clear(*day("10:00", "11:00")) == [1, 2, 3]
    assert [calendar.get(i)["end"][11:] for i in (4, 5, 6)] == [
        "12:00", "13:00", "14:00"]


def test_clear_returns_sorted_ids_of_every_kind_without_new_ones():
    calendar = calendar_with(
        day("10:30", "12:00"), day("09:00", "14:00"), day("10:00", "11:00"),
        day("09:00", "10:30"), day("13:00", "14:00"))
    assert calendar.clear(*day("10:00", "11:00")) == [1, 2, 3, 4]
    assert spans_of(calendar) == [
        (2, "09:00", "10:00"), (4, "09:00", "10:00"), (1, "11:00", "12:00"),
        (6, "11:00", "14:00"), (5, "13:00", "14:00")]


@pytest.mark.parametrize("tag, ids", [
    (None, [1, 2, 3]), (Stubborn(" A "), [1, 3]), ("nobody", []),
])
def test_clear_touches_only_the_tag(tag, ids):
    calendar = spans.Calendar()
    for tags, tentative in ((["a"], False), (["b"], False), (["a", "b"], True)):
        calendar.add(START, END, tags=tags, tentative=tentative)
    assert calendar.clear(START, END, tag) == ids
    left = [entry["id"] for entry in calendar.entries()]
    assert left == sorted({1, 2, 3} - set(ids))


def test_clear_is_one_step_and_its_new_ids_are_not_given_again():
    calendar = calendar_with(
        day("09:00", "12:00"), day("10:00", "11:00"), day("09:00", "10:30"))
    before = calendar.entries()
    calendar.clear(*day("10:00", "11:00"))
    assert calendar.undo() is True
    assert calendar.entries() == before
    assert calendar.add(START, END) == 5


@pytest.mark.parametrize("args, error", [
    (("bad", END, "?"), spans.BadTime),
    ((START, "bad", "?"), spans.BadTime),
    ((END, START, "?"), spans.BadName),
    ((END, START), spans.BadSpan),
    ((START, START, "a"), spans.BadSpan),
])
def test_failed_clear_changes_nothing(args, error):
    calendar, before = meeting()
    with pytest.raises(error):
        calendar.clear(*args)
    assert calendar.entries() == [before]
    assert calendar.add(START, END) == 2


def test_clear_takes_plain_times_of_a_str_subclass():
    calendar = calendar_with(day("09:00", "12:00"))
    calendar.clear(*backwards("10:00", "11:00"))
    first, second = calendar.entries()
    assert_plain([first["end"], second["start"]], day("10:00", "11:00"))


def group_of(**calendars):
    """A group with the given calendars under their names."""
    group = spans.Group()
    for name, calendar in calendars.items():
        group.put(name, calendar)
    return group


def test_new_group_is_empty_and_independent():
    first, second = spans.Group(), spans.Group()
    assert first.put("a", spans.Calendar()) is None
    assert first.names() == ["a"]
    assert second.names() == []


def test_names_of_a_group_are_cleaned_and_sorted():
    group = spans.Group()
    for name in ("b", " C ", Stubborn(" A ")):
        group.put(name, spans.Calendar())
    assert_plain(group.names(), ["a", "b", "c"])
    assert_plain(group.available(START, END), ["a", "b", "c"])
    assert group.drop(" B ") is None
    assert group.names() == ["a", "c"]


def test_names_result_belongs_to_the_caller():
    group = group_of(a=spans.Calendar())
    group.names().clear()
    group.available(START, END).clear()
    assert group.names() == ["a"]


def test_put_replaces_the_calendar_of_the_same_name():
    group = group_of(a=calendar_with((START, END)))
    group.put(" A ", spans.Calendar())
    assert group.names() == ["a"]
    assert group.free(START, END) == [[START, END]]


def test_group_holds_the_calendar_itself_under_any_number_of_names():
    calendar = spans.Calendar()
    group = group_of(a=calendar, b=calendar)
    assert group.available(START, END) == ["a", "b"]
    calendar.add(START, END)
    assert group.available(START, END) == []
    assert group.free(START, END) == []
    group.drop("a")
    assert group.names() == ["b"]


def test_locked_calendar_can_be_in_a_group():
    calendar, _ = locked_meeting()
    group = group_of(a=calendar)
    assert group.free(*day("09:00", "11:00")) == [day("10:00", "11:00")]
    assert calendar.locked() is True


@pytest.mark.parametrize("name", NOT_NAMES, ids=NOT_NAME_IDS)
def test_put_and_drop_reject_what_is_not_a_name(name):
    group = group_of(a=spans.Calendar())
    with pytest.raises(spans.BadName):
        group.put(name, spans.Calendar())
    with pytest.raises(spans.BadName):
        group.put(name, None)
    with pytest.raises(spans.BadName):
        group.drop(name)
    assert group.names() == ["a"]


@pytest.mark.parametrize("value", [
    None, 5, "calendar", spans.Calendar, spans.Group(), 10**5000,
    nested_list(),
], ids=["none", "int", "text", "class", "group", "huge", "nested"])
def test_put_rejects_what_is_not_a_calendar(value):
    calendar, _ = meeting()
    group = group_of(a=calendar)
    with pytest.raises(spans.BadValue):
        group.put("a", value)
    assert group.names() == ["a"]
    assert group.available(*day("09:00", "10:00")) == []


def test_drop_of_an_unknown_name_is_not_found():
    group = group_of(a=spans.Calendar())
    with pytest.raises(spans.NotFound):
        group.drop("b")
    group.drop("a")
    with pytest.raises(spans.NotFound):
        group.drop("a")


@pytest.mark.parametrize("minutes, expected", [
    (1, [("08:00", "09:00"), ("10:00", "10:30"), ("12:00", "13:00")]),
    (31, [("08:00", "09:00"), ("12:00", "13:00")]),
    (61, []),
    (10**5000, []),
], ids=["all", "long", "longer", "huge"])
def test_group_free_is_when_all_are_free(minutes, expected):
    group = group_of(a=calendar_with(day("09:00", "10:00")),
                     b=calendar_with(day("10:30", "12:00")),
                     c=calendar_with(day("09:30", "10:00")))
    assert group.free(*day("08:00", "13:00"), minutes) == [
        day(*pair) for pair in expected]


@pytest.mark.parametrize("first, second, expected", [
    (("08:00", "10:00"), ("10:00", "12:00"), []),
    (("10:00", "12:00"), ("08:00", "11:00"), []),
    (("08:00", "09:00"), ("11:00", "12:00"), [("09:00", "11:00")]),
])
def test_group_free_with_busy_time_at_the_ends(first, second, expected):
    group = group_of(a=calendar_with(day(*first)),
                     b=calendar_with(day(*second)))
    assert group.free(*day("08:00", "12:00")) == [
        day(*pair) for pair in expected]


def test_group_keeps_to_hours_and_counts_tentative_entries():
    calendar = working((4, "09:00", "17:00"))
    calendar.add(*day("10:00", "11:00"), tentative=True)
    group = group_of(a=calendar, b=spans.Calendar())
    assert group.free(*day("08:00", "12:00")) == [
        day("09:00", "10:00"), day("11:00", "12:00")]
    assert group.available(*day("08:00", "09:00")) == ["b"]
    assert group.available(*day("09:00", "10:00")) == ["a", "b"]


@pytest.mark.parametrize("start, end, names", [
    ("08:00", "09:00", ["a"]),
    ("10:00", "11:00", ["a"]),
    ("08:59", "09:01", []),
    ("09:59", "10:01", []),
    ("09:15", "09:45", []),
])
def test_available_needs_the_whole_time_free(start, end, names):
    group = group_of(a=meeting()[0])
    assert group.available(*day(start, end)) == names


def test_all_time_is_free_in_an_empty_group():
    group = spans.Group()
    assert group.free(START, END) == [[START, END]]
    assert group.free(START, END, 30) == [[START, END]]
    assert group.free(START, END, 31) == []
    assert group.available(START, END) == []


def test_group_takes_plain_times_of_a_str_subclass():
    group = group_of(a=spans.Calendar())
    [pair] = group.free(*backwards("09:00", "10:00"))
    assert_plain(pair, day("09:00", "10:00"))
    assert group.available(*backwards("09:00", "10:00")) == ["a"]


@pytest.mark.parametrize("call, error", [
    (lambda g: g.free("bad", END, 0), spans.BadTime),
    (lambda g: g.free(START, None, 0), spans.BadTime),
    (lambda g: g.free(END, START, 0), spans.BadValue),
    (lambda g: g.free(START, END, True), spans.BadValue),
    (lambda g: g.free(END, START), spans.BadSpan),
    (lambda g: g.available("bad", START), spans.BadTime),
    (lambda g: g.available(START, "bad"), spans.BadTime),
    (lambda g: g.available(START, START), spans.BadSpan),
])
@pytest.mark.parametrize("names", [[], ["a"]], ids=["empty", "one"])
def test_group_checks_the_arguments(names, call, error):
    group = group_of(**{name: spans.Calendar() for name in names})
    with pytest.raises(error):
        call(group)


def calendar_of_tags(*entries):
    calendar = spans.Calendar()
    for start, end, tags in entries:
        calendar.add(*day(start, end), tags=tags)
    return calendar


def test_totals_example_of_the_requirement():
    calendar = calendar_of_tags(
        ("09:00", "10:00", ["a", "b"]), ("09:30", "11:00", ["a"]))
    assert calendar.totals(*day("00:00", "23:59")) == {"a": 120, "b": 60}


@pytest.mark.parametrize("entries, expected", [
    ([], {}),
    ([("10:00", "11:00", [])], {}),
    # Inside one another, the same, touching and apart.
    ([("09:00", "12:00", ["a"]), ("10:00", "11:00", ["a"])], {"a": 180}),
    ([("10:00", "11:00", ["a"]), ("10:00", "11:00", ["a"])], {"a": 60}),
    ([("10:00", "11:00", ["a"]), ("11:00", "11:30", ["a"])], {"a": 90}),
    ([("13:00", "13:01", ["a"]), ("09:00", "10:00", ["a"])], {"a": 61}),
    # Overlapping entries of different tags count for each.
    ([("09:00", "10:00", ["a"]), ("09:00", "10:00", ["b"])],
     {"a": 60, "b": 60}),
])
def test_totals_count_each_minute_once_for_a_tag(entries, expected):
    calendar = calendar_of_tags(*entries)
    assert calendar.totals(*day("00:00", "23:59")) == expected


@pytest.mark.parametrize("start, end, expected", [
    ("09:30", "10:30", {"a": 30, "b": 15}),
    ("09:15", "09:45", {"a": 30}),
    ("08:00", "09:00", {}),
    ("10:00", "10:15", {}),
    ("11:00", "12:00", {}),
])
def test_totals_count_only_between_start_and_end(start, end, expected):
    calendar = calendar_of_tags(
        ("09:00", "10:00", ["a"]), ("10:15", "11:00", ["b"]))
    assert calendar.totals(*day(start, end)) == expected


def test_totals_across_days():
    calendar = spans.Calendar()
    calendar.add("2024-05-01 23:00", "2024-05-03 01:00", tags=["a"])
    assert calendar.totals("2024-05-01 00:00", "2024-05-04 00:00") == {
        "a": 26 * 60}


def test_totals_include_tentative_entries_and_ignore_hours():
    calendar = spans.Calendar()
    calendar.add(START, END, tags=["a"], tentative=True)
    calendar.set_hours(1, "09:00", "17:00")  # START is on a Thursday
    assert calendar.totals(START, END) == {"a": 30}


def test_totals_of_a_locked_calendar_are_new_and_no_step():
    calendar = spans.Calendar()
    calendar.add(START, END, tags=[" A "])
    calendar.lock()
    calendar.totals(START, END).clear()
    assert calendar.totals(START, END) == {"a": 30}
    calendar.unlock()
    assert calendar.undo()
    assert calendar.totals(START, END) == {}
    assert not calendar.undo()


@pytest.mark.parametrize("start, end, error", [
    (None, END, spans.BadTime),
    (START, "2024-05-02", spans.BadTime),
    (END, "no time", spans.BadTime),
    (START, START, spans.BadSpan),
    (END, START, spans.BadSpan),
])
def test_totals_check_the_arguments(start, end, error):
    with pytest.raises(error):
        spans.Calendar().totals(start, end)


def saved_calendar():
    calendar = spans.Calendar()
    calendar.remove(calendar.add(*day("08:00", "09:00")))
    calendar.add(*day("09:00", "10:00"), "Tea", ["work", "home"])
    calendar.set_hours(1, "09:00", "17:00")
    return calendar


SAVED = ("spans|3\n"
         "hours|1|09:00|17:00\n"
         "entry|2|2024-05-02 09:00|2024-05-02 10:00|firm|home,work|Tea\n")


def test_to_text_example_of_the_requirement():
    assert saved_calendar().to_text() == SAVED


def test_text_of_an_empty_calendar():
    assert spans.Calendar().to_text() == "spans|1\n"
    assert spans.from_text("spans|1\n").to_text() == "spans|1\n"


def test_from_text_gives_the_contents_and_next_id():
    calendar = spans.from_text(SAVED)
    original = saved_calendar()
    assert calendar.entries() == original.entries()
    assert calendar.hours() == original.hours()
    assert not calendar.locked()
    assert not calendar.undo()
    assert calendar.add(START, END) == 3
    assert calendar.undo()
    assert calendar.to_text() == SAVED.replace("spans|3", "spans|4")


def test_to_text_orders_hours_and_entries():
    calendar = spans.Calendar()
    calendar.set_hours(7, "00:00", "24:00")
    calendar.set_hours(2, "09:00", "10:00")
    calendar.add(*day("11:00", "12:00"), tentative=True)
    calendar.add(*day("09:00", "10:00"))
    text = calendar.to_text()
    assert text == (
        "spans|3\n"
        "hours|2|09:00|10:00\n"
        "hours|7|00:00|24:00\n"
        "entry|2|2024-05-02 09:00|2024-05-02 10:00|firm||\n"
        "entry|1|2024-05-02 11:00|2024-05-02 12:00|tentative||\n")
    assert spans.from_text(text).to_text() == text


@pytest.mark.parametrize("title, written", [
    ("a|b", "a|b"),
    ("a\\b", r"a\\b"),
    ("a\nb\r", r"a\nb\r"),
    ("\\n", r"\\n"),
    ("\\\n", r"\\\n"),
    (" \t\x0b\x0c\x1c\x85\u2028\ud800, ", " \t\x0b\x0c\x1c\x85\u2028\ud800, "),
])
def test_titles_are_escaped_and_read_back(title, written):
    calendar = spans.Calendar()
    calendar.add(START, END, title)
    text = calendar.to_text()
    assert text == f"spans|2\nentry|1|{START}|{END}|firm||{written}\n"
    assert spans.from_text(text).get(1)["title"] == title


def test_to_text_works_while_locked_and_is_no_step():
    calendar = saved_calendar()
    calendar.lock()
    assert calendar.to_text() == SAVED
    calendar.unlock()
    assert calendar.undo()
    assert calendar.hours() == []


def test_from_text_takes_a_str_subclass():
    assert spans.from_text(Backwards(SAVED)).to_text() == SAVED


HOURS = "hours|1|09:00|17:00\n"
ENTRY = "entry|1|2024-05-02 09:00|2024-05-02 10:00|firm|a,b|T\n"
GOOD = "spans|3\n" + HOURS + ENTRY


def test_the_text_that_is_broken_below_is_good():
    assert spans.from_text(GOOD).to_text() == GOOD


@pytest.mark.parametrize("text", [
    None, 1, GOOD.encode(), "", "\n", "spans|1", GOOD[:-1], GOOD + "\n",
    "\n" + GOOD, GOOD.replace("\n", "\r\n"), HOURS, "span|1\n",
    "spans\n", "spans|\n", "spans|0\n", "spans|-1\n", "spans|01\n",
    "spans|+1\n", "spans| 1\n", "spans|1_0\n", "spans|\u0661\n",
    "spans|1|\n", f"spans|{'9' * 5000}\n", GOOD + "spans|3\n",
    GOOD + "note|1\n", "spans|3\n" + ENTRY + HOURS, GOOD + ENTRY,
    "spans|3\n" + HOURS + HOURS,
    "spans|3\n" + HOURS.replace("|1|", "|2|") + HOURS,
    "spans|3\n" + ENTRY.replace("|1|", "|2|") + ENTRY,
    "spans|3\n" + ENTRY + ENTRY.replace("09:00", "08:00"),
    "spans|1\n" + ENTRY,
    "spans|3\nhours|1|09:00\n", "spans|3\nentry|1\n",
    *(GOOD.replace(old, new) for old, new in [
        ("hours|1", "hours|0"), ("hours|1", "hours|8"),
        ("hours|1", "hours|x"), ("09:00|17:00", "9:00|17:00"),
        ("09:00|17:00", "17:00|09:00"), ("09:00|17:00", "24:00|24:00"),
        ("17:00\n", "17:00|\n"), ("entry|1", "entry|0"),
        ("entry|1", "entry|-1"), ("entry|1", "entry|3"),
        ("2024-05-02 09:00", "2024-02-30 09:00"),
        ("2024-05-02 10:00", "2024-05-02 09:00"), ("firm", "maybe"),
        ("a,b", "b,a"), ("a,b", "a,a"), ("a,b", "A,b"), ("a,b", "a, b"),
        ("a,b", "a,"), ("a,b", "a_b"), ("|T", ""), ("|T", "|\\"),
        ("|T", "|\\t"), ("|T", "|\r"),
    ]),
])
def test_from_text_rejects_what_to_text_cannot_return(text):
    with pytest.raises(spans.BadText):
        spans.from_text(text)


def test_bad_text_is_a_spans_error():
    assert spans.BadText.__bases__ == (spans.SpansError,)


def calendar_with_tags(*tag_lists):
    calendar = spans.Calendar()
    for tags in tag_lists:
        calendar.add(START, END, tags=tags)
    return calendar


def test_tags_lists_each_tag_once_in_order():
    assert spans.Calendar().tags() == []
    calendar = calendar_with_tags(["work", "b"], [], ["a", "work"])
    assert calendar.tags() == ["a", "b", "work"]


def test_tags_follows_removal_and_works_while_locked():
    calendar = calendar_with_tags(["a"], ["b"])
    calendar.remove(1)
    calendar.lock()
    assert calendar.tags() == ["b"]
    calendar.tags().clear()
    assert calendar.tags() == ["b"]


def test_rename_tag_example_of_the_requirement():
    calendar = calendar_with_tags(["job", "work"], ["job"])
    assert calendar.rename_tag("job", "work") == [1, 2]
    assert calendar.tags() == ["work"]
    assert [calendar.get(number)["tags"] for number in (1, 2)] == [
        ["work"], ["work"]]


def test_rename_tag_keeps_tags_sorted_and_the_rest_of_the_entries():
    calendar = spans.Calendar()
    calendar.add(*day("11:00", "12:00"), "late", ["a", "m"], True)
    calendar.add(*day("09:00", "10:00"), tags=["a"])
    calendar.add(START, END, tags=["m"])
    before = [calendar.get(number) for number in (1, 2, 3)]
    assert calendar.rename_tag("a", "z") == [1, 2]
    assert [calendar.get(number) for number in (1, 2, 3)] == [
        {**before[0], "tags": ["m", "z"]}, {**before[1], "tags": ["z"]},
        before[2]]


def test_rename_tag_cleans_both_names():
    calendar = calendar_with_tags(["job"])
    assert calendar.rename_tag(Stubborn(" JOB "), Stubborn(" Work ")) == [1]
    assert_plain(calendar.tags(), ["work"])


def test_rename_tag_is_one_step_and_uses_no_id():
    calendar = calendar_with_tags(["a"], ["a", "b"])
    before = calendar.entries()
    calendar.rename_tag("a", "b")
    assert calendar.undo()
    assert calendar.entries() == before
    assert calendar.add(START, END) == 3


def test_rename_tag_to_itself_returns_ids_and_is_no_step():
    calendar = calendar_with_tags(["a"])
    assert calendar.rename_tag("a", " A ") == [1]
    assert calendar.tags() == ["a"]
    assert calendar.undo()
    assert calendar.entries() == []
    assert not calendar.undo()


@pytest.mark.parametrize("old, new, error", [
    ("x", "b", spans.NotFound),
    ("x", "x", spans.NotFound),
    ("x", "?", spans.BadName),
    ("?", "b", spans.BadName),
    ("a", None, spans.BadName),
    (None, "b", spans.BadName),
])
def test_failed_rename_tag_changes_nothing(old, new, error):
    calendar = calendar_with_tags(["a"])
    before = calendar.entries()
    with pytest.raises(error):
        calendar.rename_tag(old, new)
    assert calendar.entries() == before
    assert calendar.undo()
    assert not calendar.undo()


def test_rename_tag_checks_old_before_new():
    with pytest.raises(spans.BadName, match="first"):
        spans.Calendar().rename_tag("first?", "second?")
