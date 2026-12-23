import pytest

import spans

START = "2024-05-02 09:30"
END = "2024-05-02 10:00"


@pytest.fixture
def calendar():
    return spans.Calendar()


def entry_dict(id, start=START, end=END, title="", tags=(), tentative=False):
    return {
        "id": id,
        "start": start,
        "end": end,
        "title": title,
        "tags": list(tags),
        "tentative": tentative,
    }


def assert_nothing_was_added(calendar):
    assert calendar.entries() == []
    assert calendar.add(START, END) == 1


def test_new_calendar_is_empty(calendar):
    assert calendar.entries() == []


def test_add_returns_counting_ids(calendar):
    assert [calendar.add(START, END) for _ in range(3)] == [1, 2, 3]


def test_entry_is_listed_as_a_dict(calendar):
    calendar.add(START, END)
    assert calendar.entries() == [entry_dict(1)]


def test_calendars_are_independent(calendar):
    other = spans.Calendar()
    calendar.add(START, END)
    assert other.entries() == []
    assert other.add(START, END) == 1


def test_entries_are_sorted_by_start_then_end_then_id(calendar):
    calendar.add("2025-01-01 00:00", "2025-01-02 00:00")
    calendar.add(START, "2024-05-02 11:00")
    calendar.add(START, END)
    calendar.add(START, END)
    calendar.add("2024-05-01 23:00", "2030-01-01 00:00")
    assert [entry["id"] for entry in calendar.entries()] == [5, 3, 4, 2, 1]


def test_changing_the_result_does_not_change_the_calendar(calendar):
    calendar.add(START, END)
    listed = calendar.entries()
    listed[0]["start"] = "changed"
    listed.clear()
    assert calendar.entries() == [entry_dict(1)]


@pytest.mark.parametrize(
    "start, end",
    [
        ("2000-01-01 00:00", "2099-12-31 23:59"),
        ("2024-02-29 00:00", "2024-02-29 00:01"),
    ],
)
def test_limits_are_accepted(calendar, start, end):
    assert calendar.add(start, end) == 1


NOT_TIMES = [
    None,
    20240502,
    START.encode(),
    "",
    "2024-05-02",
    "2024-05-02T09:30",
    "2024-05-02  09:30",
    "2024-5-02 09:30",
    "2024-05-02 9:30",
    "2024-05-02 09:30:00",
    " 2024-05-02 09:30",
    "2024-05-02 09:30 ",
    "2024-05-02 09:30\n",
    "２０２４-05-02 09:30",
    "20٢4-05-02 09:30",
    "1999-12-31 23:59",
    "2100-01-01 00:00",
    "2023-02-29 09:30",
    "2024-04-31 09:30",
    "2024-00-02 09:30",
    "2024-13-02 09:30",
    "2024-05-00 09:30",
    "2024-05-02 24:00",
    "2024-05-02 09:60",
]


@pytest.mark.parametrize("value", NOT_TIMES)
def test_bad_time_as_start_or_end(calendar, value):
    with pytest.raises(spans.BadTime):
        calendar.add(value, END)
    with pytest.raises(spans.BadTime):
        calendar.add(START, value)


def test_bad_time_wins_over_bad_span(calendar):
    with pytest.raises(spans.BadTime):
        calendar.add("2099-01-01 00:00", "nonsense")


@pytest.mark.parametrize("start, end", [(START, START), (END, START)])
def test_start_must_be_before_end(calendar, start, end):
    with pytest.raises(spans.BadSpan):
        calendar.add(start, end)


def test_failed_add_stores_nothing_and_uses_no_id(calendar):
    with pytest.raises(spans.BadSpan):
        calendar.add(END, START)
    assert_nothing_was_added(calendar)


@pytest.mark.parametrize(
    "error", [spans.BadValue, spans.BadTime, spans.BadSpan, spans.BadName,
              spans.NotFound, spans.Locked]
)
def test_errors_are_direct_subclasses(error):
    assert error.__bases__ == (spans.SpansError,)
    assert spans.SpansError.__bases__ == (Exception,)


def day(time):
    return f"2024-05-02 {time}"


def assert_bad_time_as_start_or_end(call, value):
    with pytest.raises(spans.BadTime):
        call(value, END)
    with pytest.raises(spans.BadTime):
        call(START, value)


def calendar_with(calendar, *times):
    for start, end in times:
        calendar.add(day(start), day(end))
    return calendar


def test_busy_example(calendar):
    calendar_with(
        calendar, ("09:00", "10:00"), ("10:00", "11:00"), ("13:00", "15:00")
    )
    assert calendar.busy(day("09:30"), day("14:00")) == [
        [day("09:30"), day("11:00")],
        [day("13:00"), day("14:00")],
    ]


@pytest.mark.parametrize(
    "entries, expected",
    [
        ([], []),
        ([("07:00", "08:00"), ("13:00", "14:00")], []),
        ([("08:00", "09:00"), ("12:00", "13:00")], []),
        ([("08:00", "13:00")], [("09:00", "12:00")]),
        ([("09:00", "12:00")], [("09:00", "12:00")]),
        ([("10:00", "11:00"), ("10:00", "11:00")], [("10:00", "11:00")]),
        ([("09:30", "11:30"), ("10:00", "10:30")], [("09:30", "11:30")]),
        ([("10:30", "11:30"), ("10:00", "11:00")], [("10:00", "11:30")]),
        ([("10:01", "11:00"), ("09:00", "10:00")],
         [("09:00", "10:00"), ("10:01", "11:00")]),
    ],
)
def test_busy_joins_and_cuts(calendar, entries, expected):
    calendar_with(calendar, *entries)
    assert calendar.busy(day("09:00"), day("12:00")) == [
        [day(start), day(end)] for start, end in expected
    ]


def test_busy_across_days(calendar):
    calendar.add("2024-05-01 23:00", "2024-05-03 01:00")
    assert calendar.busy(day("00:00"), "2024-05-03 00:00") == [
        [day("00:00"), "2024-05-03 00:00"]
    ]


def test_changing_busy_result_does_not_change_the_calendar(calendar):
    calendar_with(calendar, ("10:00", "11:00"))
    calendar.busy(day("09:00"), day("12:00"))[0][0] = "changed"
    assert calendar.busy(day("09:00"), day("12:00")) == [
        [day("10:00"), day("11:00")]
    ]


@pytest.mark.parametrize("value", NOT_TIMES)
@pytest.mark.parametrize("method", ["busy", "free", "totals"])
def test_query_bad_time(calendar, method, value):
    assert_bad_time_as_start_or_end(getattr(calendar, method), value)


def test_busy_bad_time_wins_over_bad_span(calendar):
    with pytest.raises(spans.BadTime):
        calendar.busy("2099-01-01 00:00", "nonsense")


@pytest.mark.parametrize("start, end", [(START, START), (END, START)])
def test_busy_start_must_be_before_end(calendar, start, end):
    with pytest.raises(spans.BadSpan):
        calendar.busy(start, end)


class BrokenRepr:
    def __repr__(self):
        raise RuntimeError("no repr")


@pytest.mark.parametrize(
    "value",
    [10**5000, BrokenRepr(), True, 2.0],
    ids=["huge int", "broken repr", "bool", "float"],
)
@pytest.mark.parametrize("method", ["add", "busy", "free", "totals"])
def test_any_value_that_is_no_time_raises_bad_time(calendar, method, value):
    assert_bad_time_as_start_or_end(getattr(calendar, method), value)


@pytest.mark.parametrize("method", ["add", "busy", "free", "totals"])
def test_arguments_are_checked_in_signature_order(calendar, method):
    with pytest.raises(spans.BadTime, match="first"):
        getattr(calendar, method)(end="second", start="first")


@pytest.mark.parametrize("method", ["add", "busy", "free"])
@pytest.mark.parametrize(
    "start, end, error",
    [("nonsense", END, spans.BadTime), (END, START, spans.BadSpan)],
)
def test_failed_call_changes_nothing(calendar, method, start, end, error):
    calendar.add(START, END)
    before = calendar.entries()
    with pytest.raises(error):
        getattr(calendar, method)(start, end)
    assert calendar.entries() == before
    assert calendar.add(START, END) == 2


@pytest.mark.parametrize("method", ["get", "remove"])
def test_get_and_remove_return_the_entry(calendar, method):
    calendar.add(START, END)
    calendar.add(day("11:00"), day("12:00"))
    expected = entry_dict(2, day("11:00"), day("12:00"))
    assert getattr(calendar, method)(2) == expected


def test_changing_the_got_entry_does_not_change_the_calendar(calendar):
    calendar.add(START, END)
    calendar.get(1)["start"] = "changed"
    assert calendar.get(1) == entry_dict(1)


def test_remove_deletes_only_that_entry(calendar):
    calendar_with(calendar, ("09:00", "10:00"), ("11:00", "12:00"))
    calendar.remove(1)
    assert [entry["id"] for entry in calendar.entries()] == [2]
    assert calendar.busy(day("08:00"), day("13:00")) == [
        [day("11:00"), day("12:00")]
    ]


@pytest.mark.parametrize("removed", [1, 2])
def test_removed_id_is_never_given_again(calendar, removed):
    calendar.add(START, END)
    calendar.add(START, END)
    calendar.remove(removed)
    assert calendar.add(START, END) == 3
    assert [entry["id"] for entry in calendar.entries()] == [3 - removed, 3]


def test_ids_go_on_after_removing_everything(calendar):
    calendar.add(START, END)
    calendar.remove(1)
    assert calendar.entries() == []
    assert calendar.add(START, END) == 2


@pytest.mark.parametrize("method", ["get", "remove"])
@pytest.mark.parametrize(
    "missing",
    [0, -1, 2, 10**5000, -(10**5000)],
    ids=["zero", "negative", "never given", "huge", "huge negative"],
)
def test_unknown_id_is_not_found(calendar, method, missing):
    calendar.add(START, END)
    with pytest.raises(spans.NotFound):
        getattr(calendar, method)(missing)
    assert calendar.entries() == [entry_dict(1)]
    assert calendar.add(START, END) == 2


@pytest.mark.parametrize("method", ["get", "remove"])
def test_removed_id_is_not_found(calendar, method):
    calendar.add(START, END)
    calendar.remove(1)
    with pytest.raises(spans.NotFound):
        getattr(calendar, method)(1)


@pytest.mark.parametrize("method", ["get", "remove"])
@pytest.mark.parametrize(
    "value",
    [None, True, False, 1.0, "1", [1], BrokenRepr()],
    ids=["none", "true", "false", "float", "str", "list", "broken repr"],
)
def test_id_that_is_no_integer_is_a_bad_value(calendar, method, value):
    calendar.add(START, END)
    with pytest.raises(spans.BadValue):
        getattr(calendar, method)(value)
    assert calendar.entries() == [entry_dict(1)]


TITLES = ["", "Lunch", "  padded \n", "\0", "Ünï ☕ \ud800", "None", "x" * 10000]
NOT_TITLES = [1, 1.5, True, b"title", ["title"], 10**5000, BrokenRepr()]
NOT_TITLE_IDS = ["int", "float", "bool", "bytes", "list", "huge", "broken repr"]


def assert_only_entry_is(calendar, expected):
    assert calendar.get(1) == expected
    assert calendar.entries() == [expected]
    assert calendar.remove(1) == expected


@pytest.mark.parametrize("title", TITLES)
def test_title_is_kept_exactly(calendar, title):
    calendar.add(START, END, title)
    expected = entry_dict(1, title=title)
    assert_only_entry_is(calendar, expected)


@pytest.mark.parametrize("title", [None, *NOT_TITLES], ids=["none", *NOT_TITLE_IDS])
def test_add_title_that_is_no_string_is_a_bad_value(calendar, title):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, title)
    assert_nothing_was_added(calendar)


@pytest.mark.parametrize(
    "start, end, error",
    [
        ("nonsense", END, spans.BadTime),
        (START, "nonsense", spans.BadTime),
        (END, START, spans.BadValue),
    ],
)
def test_add_checks_the_title_between_times_and_span(calendar, start, end, error):
    with pytest.raises(error):
        calendar.add(start, end, None)


def calendar_with_meeting(calendar):
    calendar.add(day("09:00"), day("10:00"), "meeting")
    return calendar


def meeting(start="09:00", end="10:00", title="meeting"):
    return entry_dict(1, day(start), day(end), title)


@pytest.mark.parametrize(
    "changes, expected",
    [
        ({}, meeting()),
        ({"start": None, "end": None, "title": None}, meeting()),
        ({"start": day("08:00")}, meeting(start="08:00")),
        ({"start": day("09:59")}, meeting(start="09:59")),
        ({"end": day("09:01")}, meeting(end="09:01")),
        ({"title": "call"}, meeting(title="call")),
        ({"title": ""}, meeting(title="")),
        ({"start": day("10:00"), "end": day("11:00")}, meeting("10:00", "11:00")),
        ({"start": day("07:00"), "end": day("08:00")}, meeting("07:00", "08:00")),
    ],
)
def test_change_returns_and_stores_the_new_entry(calendar, changes, expected):
    calendar_with_meeting(calendar)
    assert calendar.change(1, **changes) == expected
    assert calendar.entries() == [expected]
    assert calendar.add(START, END) == 2


def test_change_takes_arguments_by_position(calendar):
    calendar_with_meeting(calendar)
    changed = calendar.change(1, day("11:00"), day("12:00"), "call")
    assert changed == meeting("11:00", "12:00", "call")


def test_changing_the_changed_entry_does_not_change_the_calendar(calendar):
    calendar_with_meeting(calendar)
    calendar.change(1)["title"] = "changed"
    assert calendar.get(1) == meeting()


def test_change_moves_the_entry_in_the_listing_and_busy_times(calendar):
    calendar_with(calendar, ("09:00", "10:00"), ("11:00", "12:00"))
    calendar.change(1, day("13:00"), day("14:00"))
    assert [entry["id"] for entry in calendar.entries()] == [2, 1]
    later = [day("13:00"), day("14:00")]
    assert calendar.busy(day("08:00"), day("15:00")) == [
        [day("11:00"), day("12:00")],
        later,
    ]


@pytest.mark.parametrize(
    "arguments, error",
    [
        ({"id": 1, "start": day("10:00")}, spans.BadSpan),
        ({"id": 1, "start": day("11:00")}, spans.BadSpan),
        ({"id": 1, "end": day("09:00")}, spans.BadSpan),
        ({"id": 1, "end": day("08:00")}, spans.BadSpan),
        ({"id": 1, "start": END, "end": END, "title": "x"}, spans.BadSpan),
        ({"id": 1, "start": "nonsense", "title": "x"}, spans.BadTime),
        ({"id": 1, "end": 5}, spans.BadTime),
        ({"id": 1, "title": 5}, spans.BadValue),
        ({"id": 2}, spans.NotFound),
        ({"id": 2, "start": day("23:00")}, spans.NotFound),
        ({"id": 10**5000, "title": "x"}, spans.NotFound),
        ({"id": None}, spans.BadValue),
        ({"id": True}, spans.BadValue),
        ({"id": 1.0}, spans.BadValue),
        # The first failing check decides the error.
        ({"id": "1", "start": "nonsense"}, spans.BadValue),
        ({"id": 2, "start": "nonsense"}, spans.BadTime),
        ({"id": 2, "title": 5}, spans.BadValue),
        ({"id": 2, "start": END, "end": START}, spans.BadSpan),
        ({"id": 1, "start": END, "end": START, "title": 5}, spans.BadValue),
        ({"id": 1, "start": "nonsense", "title": 5}, spans.BadTime),
    ],
)
def test_failed_change_changes_nothing(calendar, arguments, error):
    calendar_with_meeting(calendar)
    with pytest.raises(error):
        calendar.change(**arguments)
    assert calendar.entries() == [meeting()]
    assert calendar.add(START, END) == 2


@pytest.mark.parametrize("title", NOT_TITLES, ids=NOT_TITLE_IDS)
def test_change_title_that_is_no_string_is_a_bad_value(calendar, title):
    calendar_with_meeting(calendar)
    with pytest.raises(spans.BadValue):
        calendar.change(1, title=title)
    assert calendar.entries() == [meeting()]


def test_removed_entry_cannot_be_changed(calendar):
    calendar_with_meeting(calendar)
    calendar.remove(1)
    with pytest.raises(spans.NotFound):
        calendar.change(1, title="x")
    assert calendar.entries() == []


def day_spans(*times):
    return [[day(start), day(end)] for start, end in times]


@pytest.mark.parametrize(
    "minutes, expected",
    [
        (30, [("10:00", "12:00")]),
        (15, [("08:45", "09:00"), ("10:00", "12:00")]),
    ],
)
def test_free_example(calendar, minutes, expected):
    calendar_with(calendar, ("09:00", "10:00"))
    free = calendar.free(day("08:45"), day("12:00"), minutes)
    assert free == day_spans(*expected)


@pytest.mark.parametrize(
    "entries, expected",
    [
        ([], [("09:00", "12:00")]),
        ([("07:00", "08:00"), ("13:00", "14:00")], [("09:00", "12:00")]),
        ([("08:00", "09:00"), ("12:00", "13:00")], [("09:00", "12:00")]),
        ([("08:00", "13:00")], []),
        ([("09:00", "12:00")], []),
        ([("08:00", "10:00")], [("10:00", "12:00")]),
        ([("11:00", "13:00")], [("09:00", "11:00")]),
        ([("09:00", "10:00"), ("10:00", "12:00")], []),
        ([("10:30", "11:30"), ("10:00", "11:00")],
         [("09:00", "10:00"), ("11:30", "12:00")]),
        ([("09:01", "11:59")], [("09:00", "09:01"), ("11:59", "12:00")]),
    ],
)
def test_free_is_what_is_not_busy(calendar, entries, expected):
    calendar_with(calendar, *entries)
    assert calendar.free(day("09:00"), day("12:00")) == day_spans(*expected)


@pytest.mark.parametrize(
    "minutes, expected",
    [
        (59, [("09:00", "10:00"), ("11:00", "12:00")]),
        (60, [("09:00", "10:00"), ("11:00", "12:00")]),
        (61, []),
        (10**5000, []),
    ],
    ids=["shorter", "as long", "longer", "huge"],
)
def test_free_leaves_out_short_stretches(calendar, minutes, expected):
    calendar_with(calendar, ("08:00", "09:00"), ("10:00", "11:00"))
    free = calendar.free(day("09:00"), day("12:00"), minutes)
    assert free == day_spans(*expected)


@pytest.mark.parametrize("minutes, found", [(180, True), (181, False)])
def test_free_empty_calendar_may_be_too_short(calendar, minutes, found):
    expected = day_spans(("09:00", "12:00")) if found else []
    assert calendar.free(day("09:00"), day("12:00"), minutes) == expected


def test_free_counts_minutes_across_days(calendar):
    start, end = "2024-02-28 23:00", "2024-03-01 01:00"
    assert calendar.free(start, end, 26 * 60) == [[start, end]]
    assert calendar.free(start, end, 26 * 60 + 1) == []


def test_changing_free_result_does_not_change_the_calendar(calendar):
    calendar.free(START, END)[0][0] = "changed"
    assert calendar.free(START, END) == [[START, END]]


@pytest.mark.parametrize(
    "minutes",
    [0, -1, -(10**5000), None, True, 1.0, "1", BrokenRepr()],
    ids=["zero", "negative", "huge negative", "none", "bool", "float", "str",
         "broken repr"],
)
def test_free_bad_minutes(calendar, minutes):
    with pytest.raises(spans.BadValue):
        calendar.free(START, END, minutes)


@pytest.mark.parametrize(
    "start, end, minutes, error",
    [
        ("nonsense", END, 0, spans.BadTime),
        (START, "nonsense", 0, spans.BadTime),
        (END, START, 0, spans.BadValue),
        (START, START, 0, spans.BadValue),
        (START, START, 1, spans.BadSpan),
    ],
)
def test_free_checks_in_order(calendar, start, end, minutes, error):
    with pytest.raises(error):
        calendar.free(start, end, minutes)


class Backwards(str):
    """A string that compares the wrong way round."""

    def __lt__(self, other):
        return str.__gt__(self, other)

    def __gt__(self, other):
        return str.__lt__(self, other)

    def __le__(self, other):
        return str.__ge__(self, other)

    def __ge__(self, other):
        return str.__le__(self, other)


def backwards_day(time):
    return Backwards(day(time))


def add_backwards(calendar):
    for start, end in [("11:00", "12:00"), ("09:00", "10:00")]:
        calendar.add(backwards_day(start), backwards_day(end), Backwards("t"))


def change_to_backwards(calendar):
    calendar_with(calendar, ("13:00", "14:00"), ("09:00", "10:00"))
    calendar.change(
        1, backwards_day("11:00"), backwards_day("12:00"), Backwards("t")
    )


@pytest.mark.parametrize("fill", [add_backwards, change_to_backwards])
def test_order_does_not_depend_on_how_given_strings_compare(calendar, fill):
    fill(calendar)
    listed = calendar.entries()
    assert [entry["id"] for entry in listed] == [2, 1]
    assert {type(value) for entry in listed for value in entry.values()} == {
        int,
        str,
        list,
        bool,
    }
    busy = day_spans(("09:00", "10:00"), ("11:00", "12:00"))
    assert calendar.busy(day("08:00"), day("13:00")) == busy


@pytest.mark.parametrize(
    "method, expected",
    [
        ("busy", [("09:00", "10:00"), ("11:00", "12:00")]),
        ("free", [("08:00", "09:00"), ("10:00", "11:00"), ("12:00", "13:00")]),
    ],
)
def test_query_order_with_strings_that_compare_wrongly(calendar, method, expected):
    calendar_with(calendar, ("11:00", "12:00"), ("09:00", "10:00"))
    query = getattr(calendar, method)
    result = query(backwards_day("08:00"), backwards_day("13:00"))
    assert result == day_spans(*expected)
    assert {type(time) for pair in result for time in pair} == {str}


@pytest.mark.parametrize("method", ["busy", "free"])
def test_every_query_returns_new_lists(calendar, method):
    calendar_with(calendar, ("10:00", "11:00"))
    query = getattr(calendar, method)
    first = query(day("09:00"), day("12:00"))
    expected = [list(pair) for pair in first]
    for pair in first:
        pair.clear()
    first.clear()
    assert query(day("09:00"), day("12:00")) == expected


@pytest.mark.parametrize(
    "given, stored",
    [
        ([], []),
        ((), []),
        ([" Work", "work", "Home"], ["home", "work"]),
        (("b", "a", "  B  "), ["a", "b"]),
        (["a" * 20], ["a" * 20]),
        ([" " * 30 + "A" * 20 + " " * 30], ["a" * 20]),
        (["-", "9", "a-1", "Z"], ["-", "9", "a-1", "z"]),
    ],
)
def test_add_stores_cleaned_tags(calendar, given, stored):
    calendar.add(START, END, "", given)
    expected = entry_dict(1, tags=stored)
    assert_only_entry_is(calendar, expected)


NOT_NAMES = [
    None,
    1,
    b"work",
    ["work"],
    BrokenRepr(),
    "",
    "   ",
    "a" * 21,
    "two words",
    "under_score",
    "work\n",
    "\twork",
    "\u00a0work",
    "caf\u00e9",
    "\u212a",  # the Kelvin sign, whose small letter is an ASCII k
    "\u0130",
    "\u017f",
    "\u0663",
]


@pytest.mark.parametrize("value", NOT_NAMES)
def test_add_and_change_reject_a_tag_that_is_no_name(calendar, value):
    with pytest.raises(spans.BadName):
        calendar.add(START, END, "", ["good", value])
    calendar_with_meeting(calendar)
    with pytest.raises(spans.BadName):
        calendar.change(1, title="x", tags=(value,))
    assert calendar.entries() == [meeting()]
    assert calendar.add(START, END) == 2


@pytest.mark.parametrize("value", [v for v in NOT_NAMES if v is not None])
def test_queries_reject_a_tag_that_is_no_name(calendar, value):
    with pytest.raises(spans.BadName):
        calendar.entries(value)
    with pytest.raises(spans.BadName):
        calendar.busy(START, END, value)


NOT_TAG_LISTS = ["work", {"work"}, {"work": 1}, 5, iter(["work"])]


@pytest.mark.parametrize("tags", [None, *NOT_TAG_LISTS])
def test_add_tags_that_are_no_list_or_tuple(calendar, tags):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, "", tags)
    assert_nothing_was_added(calendar)


@pytest.mark.parametrize("tags", NOT_TAG_LISTS)
def test_change_tags_that_are_no_list_or_tuple(calendar, tags):
    calendar_with_meeting(calendar)
    with pytest.raises(spans.BadValue):
        calendar.change(1, tags=tags)
    assert calendar.entries() == [meeting()]


@pytest.mark.parametrize(
    "changes, stored",
    [
        ({}, ["old"]),
        ({"tags": None}, ["old"]),
        ({"tags": []}, []),
        ({"tags": ()}, []),
        ({"tags": ["New", "new "]}, ["new"]),
    ],
)
def test_change_replaces_or_keeps_tags(calendar, changes, stored):
    calendar.add(START, END, tags=["old"])
    expected = entry_dict(1, tags=stored)
    assert calendar.change(1, **changes) == expected
    assert calendar.get(1) == expected


def test_change_takes_tags_as_the_fifth_argument(calendar):
    calendar.add(START, END)
    assert calendar.change(1, None, None, None, ["a"])["tags"] == ["a"]


ADD_TAG_ORDER = [
    ((START, END, 5, ["_"]), spans.BadValue),
    (("nonsense", END, "", ["_"]), spans.BadTime),
    ((END, START, "", ["_"]), spans.BadName),
    ((END, START, "", "a"), spans.BadValue),
    (("nonsense", END, "", [], 1), spans.BadTime),
    ((START, END, "", ["_"], 1), spans.BadName),
    ((END, START, "", [], 1), spans.BadValue),
]


@pytest.mark.parametrize("arguments, error", ADD_TAG_ORDER)
def test_add_checks_tags_and_tentative_in_order(calendar, arguments, error):
    with pytest.raises(error):
        calendar.add(*arguments)
    assert_nothing_was_added(calendar)


CHANGE_TAG_ORDER = [
    ({"id": "1", "tags": ["_"]}, spans.BadValue),
    ({"id": 1, "title": 5, "tags": ["_"]}, spans.BadValue),
    ({"id": 1, "start": END, "end": START, "tags": ["_"]}, spans.BadName),
    ({"id": 2, "tags": ["_"]}, spans.BadName),
    ({"id": 1, "tags": ["_"], "tentative": 1}, spans.BadName),
    ({"id": 1, "start": END, "end": START, "tentative": 1}, spans.BadValue),
    ({"id": 2, "tentative": 1}, spans.BadValue),
]


@pytest.mark.parametrize("arguments, error", CHANGE_TAG_ORDER)
def test_change_checks_tags_and_tentative_in_order(calendar, arguments, error):
    calendar_with_meeting(calendar)
    with pytest.raises(error):
        calendar.change(**arguments)
    assert calendar.entries() == [meeting()]


@pytest.mark.parametrize(
    "start, end, error",
    [("nonsense", END, spans.BadTime), (END, START, spans.BadName)],
)
def test_busy_checks_tag_between_times_and_span(calendar, start, end, error):
    with pytest.raises(error):
        calendar.busy(start, end, "_")


def tagged_calendar(calendar):
    calendar.add(day("11:00"), day("12:00"), tags=["work"])
    calendar.add(day("09:00"), day("10:00"), tags=["home", "work"])
    calendar.add(day("10:00"), day("11:00"))
    return calendar


@pytest.mark.parametrize(
    "tag, ids, busy",
    [
        (None, [2, 3, 1], [("09:00", "12:00")]),
        (" WORK ", [2, 1], [("09:00", "10:00"), ("11:00", "12:00")]),
        ("home", [2], [("09:00", "10:00")]),
        ("unused", [], []),
    ],
)
def test_entries_and_busy_by_tag(calendar, tag, ids, busy):
    tagged_calendar(calendar)
    assert [entry["id"] for entry in calendar.entries(tag=tag)] == ids
    assert calendar.busy(day("08:00"), day("13:00"), tag=tag) == day_spans(*busy)


class Disguised(str):
    """A string whose own methods hide what it holds."""

    def strip(self, characters=None):
        return "other"

    def lower(self):
        return "other"

    def __eq__(self, other):
        return False

    def __hash__(self):
        return id(self)


def test_names_are_copied_to_plain_strings(calendar):
    calendar.add(START, END, tags=[Disguised(" Work"), Disguised("work")])
    tags = calendar.get(1)["tags"]
    assert tags == ["work"]
    assert type(tags[0]) is str
    assert len(calendar.entries(Disguised("WORK"))) == 1


def test_no_tag_list_is_shared_with_the_caller(calendar):
    given = ["a"]
    calendar.add(START, END, tags=given)
    given.append("b")
    calendar.get(1)["tags"].append("c")
    calendar.entries()[0]["tags"].clear()
    assert calendar.get(1) == entry_dict(1, tags=["a"])


@pytest.mark.parametrize("tentative", [True, False])
def test_add_stores_tentative(calendar, tentative):
    calendar.add(START, END, "", [], tentative)
    assert_only_entry_is(calendar, entry_dict(1, tentative=tentative))


@pytest.mark.parametrize("before", [True, False])
@pytest.mark.parametrize("given", [True, False, None])
def test_change_sets_or_keeps_tentative(calendar, before, given):
    calendar.add(START, END, tentative=before)
    expected = entry_dict(1, tentative=before if given is None else given)
    assert calendar.change(1, None, None, None, None, given) == expected
    assert calendar.get(1) == expected


def test_change_of_other_parts_keeps_tentative(calendar):
    calendar.add(START, END, tentative=True)
    assert calendar.change(1, title="x")["tentative"] is True


NOT_BOOLS = [0, 1, 1.0, "True", "", [], BrokenRepr(), 10**5000]
NOT_BOOL_IDS = ["zero", "one", "float", "str", "empty", "list", "broken", "huge"]


@pytest.mark.parametrize("value", [None, *NOT_BOOLS], ids=["none", *NOT_BOOL_IDS])
def test_add_tentative_that_is_no_bool_is_a_bad_value(calendar, value):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, tentative=value)
    assert_nothing_was_added(calendar)


@pytest.mark.parametrize("value", NOT_BOOLS, ids=NOT_BOOL_IDS)
def test_change_tentative_that_is_no_bool_is_a_bad_value(calendar, value):
    calendar_with_meeting(calendar)
    with pytest.raises(spans.BadValue):
        calendar.change(1, title="x", tentative=value)
    assert calendar.entries() == [meeting()]


def test_tentative_entry_blocks_time_unless_left_out(calendar):
    calendar.add(day("09:00"), day("10:00"), tentative=True)
    start, end = day("00:00"), day("23:59")
    hour = day_spans(("09:00", "10:00"))
    around = day_spans(("00:00", "09:00"), ("10:00", "23:59"))
    assert calendar.busy(start, end) == hour
    assert calendar.busy(start, end, None, True) == hour
    assert calendar.busy(start, end, tentative=False) == []
    assert calendar.free(start, end) == around
    assert calendar.free(start, end, 1, True) == around
    assert calendar.free(start, end, 1, False) == [[start, end]]


def test_tentative_entries_count_by_tag_too(calendar):
    calendar.add(START, END, tags=["a"], tentative=True)
    assert calendar.busy(START, END, "a") == [[START, END]]
    assert calendar.busy(START, END, "a", False) == []
    assert calendar.busy(START, END, "b") == []


def test_leaving_out_tentative_entries_keeps_the_firm_ones(calendar):
    calendar.add(day("09:00"), day("12:00"), tentative=True)
    calendar.add(day("10:00"), day("11:00"))
    start, end = day("08:00"), day("13:00")
    assert calendar.busy(start, end) == day_spans(("09:00", "12:00"))
    assert calendar.busy(start, end, tentative=False) == day_spans(("10:00", "11:00"))
    free = day_spans(("08:00", "10:00"), ("11:00", "13:00"))
    assert calendar.free(start, end, tentative=False) == free


def test_free_with_working_hours_and_tentative_entries(calendar):
    calendar.set_hours(4, "09:00", "12:00")
    calendar.add(day("10:00"), day("11:00"), tentative=True)
    start, end = day("08:00"), day("13:00")
    around = day_spans(("09:00", "10:00"), ("11:00", "12:00"))
    assert calendar.free(start, end) == around
    assert calendar.free(start, end, tentative=False) == day_spans(("09:00", "12:00"))


@pytest.mark.parametrize("method", ["busy", "free"])
@pytest.mark.parametrize("value", [None, 0, 1, "True", []])
def test_query_tentative_that_is_no_bool_is_a_bad_value(calendar, method, value):
    with pytest.raises(spans.BadValue):
        getattr(calendar, method)(START, END, tentative=value)


@pytest.mark.parametrize(
    "method, bad_arguments, error",
    [
        ("busy", ("nonsense", END, None, 1), spans.BadTime),
        ("busy", (START, END, "_", 1), spans.BadName),
        ("busy", (END, START, None, 1), spans.BadValue),
        ("free", ("nonsense", END, 1, 1), spans.BadTime),
        ("free", (END, START, 1, 1), spans.BadValue),
    ],
)
def test_query_checks_tentative_in_order(calendar, method, bad_arguments, error):
    with pytest.raises(error):
        getattr(calendar, method)(*bad_arguments)


@pytest.mark.parametrize("tentative", [True, False])
def test_changing_tentative_changes_busy(calendar, tentative):
    calendar.add(START, END, tentative=not tentative)
    calendar.change(1, tentative=tentative)
    assert calendar.busy(START, END) == [[START, END]]
    expected = [] if tentative else [[START, END]]
    assert calendar.busy(START, END, tentative=False) == expected


def test_new_calendar_is_unlocked(calendar):
    assert calendar.locked() is False


def test_lock_and_unlock_always_work(calendar):
    for method, locked in [("unlock", False), ("lock", True), ("unlock", False)]:
        for _ in range(2):
            assert getattr(calendar, method)() is None
            assert calendar.locked() is locked


def test_locking_one_calendar_leaves_others_unlocked(calendar):
    other = spans.Calendar()
    calendar.lock()
    assert other.locked() is False
    assert other.add(START, END) == 1


# Calls of each method that can change contents: good ones, ones that would
# change nothing and ones that would fail another check.
CHANGING_CALLS = {
    "add": [
        ((START, END), {}),
        (("nonsense", END), {}),
        ((END, START, 5, ["_"], 1), {}),
        ((), {}),
        ((), {"unknown": 1, "self": 2}),
    ],
    "change": [
        ((1,), {"title": "x"}),
        ((1,), {}),
        ((2,), {}),
        ((BrokenRepr(), "nonsense"), {}),
        ((), {}),
    ],
    "remove": [
        ((1,), {}),
        ((2,), {}),
        (("x",), {}),
        ((), {}),
        ((1, 2), {}),
    ],
    "repeat": [
        ((1, 1, 1), {}),
        ((2, 1, 1), {}),
        (("x", 0, 0), {}),
        ((), {}),
    ],
    "clear": [
        ((START, END), {}),
        ((day("20:00"), day("21:00")), {}),
        (("nonsense", END, "_"), {}),
        ((), {}),
    ],
    "undo": [
        ((), {}),
        ((1,), {}),
    ],
    "set_hours": [
        ((1, "09:00", "17:00"), {}),
        ((0, "x", "x"), {}),
        ((), {}),
    ],
    "rename_tag": [
        (("work", "job"), {}),
        (("none", "none"), {}),
        (("_", 5), {}),
        ((), {}),
    ],
    "clear_hours": [
        ((1,), {}),
        ((0,), {}),
        ((), {}),
    ],
}
OTHER_METHODS = {
    "get",
    "entries",
    "busy",
    "free",
    "conflicts",
    "totals",
    "hours",
    "tags",
    "to_text",
    "lock",
    "unlock",
    "locked",
}


def test_every_method_is_known_to_change_contents_or_not():
    # A new method must be listed, and tested, as one of the two kinds.
    public = {name for name in vars(spans.Calendar) if not name.startswith("_")}
    assert public == OTHER_METHODS | set(CHANGING_CALLS)


@pytest.mark.parametrize(
    "method, args, kwargs",
    [(method, *call) for method, calls in CHANGING_CALLS.items() for call in calls],
)
def test_locked_calendar_refuses_every_change(calendar, method, args, kwargs):
    calendar_with_meeting(calendar)
    calendar.lock()
    with pytest.raises(spans.Locked):
        getattr(calendar, method)(*args, **kwargs)
    assert calendar.entries() == [meeting()]
    calendar.unlock()
    assert calendar.add(START, END) == 2


def test_locked_empty_calendar_example(calendar):
    calendar.lock()
    with pytest.raises(spans.Locked):
        calendar.remove("x")
    assert calendar.entries() == []


def test_reading_works_while_locked(calendar):
    calendar_with_meeting(calendar)
    calendar.lock()
    assert calendar.get(1) == meeting()
    assert calendar.entries() == [meeting()]
    assert calendar.busy(day("08:00"), day("11:00")) == day_spans(("09:00", "10:00"))
    free = day_spans(("08:00", "09:00"), ("10:00", "11:00"))
    assert calendar.free(day("08:00"), day("11:00")) == free
    assert calendar.conflicts() == []
    assert calendar.totals(day("08:00"), day("11:00")) == {}
    with pytest.raises(spans.NotFound):
        calendar.get(2)


def test_changes_work_again_after_unlock(calendar):
    calendar_with_meeting(calendar)
    calendar.lock()
    calendar.lock()
    calendar.unlock()
    assert calendar.change(1, title="x") == meeting(title="x")
    assert calendar.remove(1) == meeting(title="x")


def test_locked_calendar_cannot_be_initialised_again(calendar):
    calendar_with_meeting(calendar)
    calendar.lock()
    with pytest.raises(spans.Locked):
        calendar.__init__()
    assert calendar.locked() is True
    assert calendar.entries() == [meeting()]


def test_undo_of_new_calendar_returns_false(calendar):
    assert calendar.undo() is False
    assert calendar.undo() is False
    assert_nothing_was_added(calendar)


def test_undo_takes_back_one_step_at_a_time(calendar):
    calendar.add(START, END)
    calendar.add(day("11:00"), day("12:00"), "call", ["a"], True)
    calendar.change(1, title="x")
    calendar.remove(2)
    second = entry_dict(2, day("11:00"), day("12:00"), "call", ["a"], True)
    for expected in [
        [entry_dict(1, title="x"), second],
        [entry_dict(1), second],
        [entry_dict(1)],
        [],
    ]:
        assert calendar.undo() is True
        assert calendar.entries() == expected
    assert calendar.undo() is False
    assert calendar.entries() == []


def test_undo_has_no_limit(calendar):
    for _ in range(1500):
        calendar.add(START, END)
    assert all(calendar.undo() for _ in range(1500))
    assert calendar.undo() is False
    assert calendar.entries() == []


def test_undone_id_is_not_given_again(calendar):
    calendar.add(START, END)
    calendar.undo()
    assert calendar.add(START, END) == 2
    assert calendar.undo() is True
    assert calendar.undo() is False


def test_new_change_after_undo_is_the_next_to_be_undone(calendar):
    calendar.add(START, END)
    calendar.add(START, END)
    calendar.undo()
    calendar.change(1, title="x")
    calendar.undo()
    assert calendar.entries() == [entry_dict(1)]
    calendar.undo()
    assert calendar.entries() == []


@pytest.mark.parametrize(
    "method, arguments, error",
    [
        ("add", (END, START), spans.BadSpan),
        ("change", (1, END), spans.BadSpan),
        ("remove", (2,), spans.NotFound),
        ("change", (1,), None),
        ("change", (1, day("09:00"), day("10:00"), " meeting"), None),
    ],
)
def test_call_that_changes_nothing_is_no_step(calendar, method, arguments, error):
    calendar.add(day("09:00"), day("10:00"), " meeting")
    if error is None:
        getattr(calendar, method)(*arguments)
    else:
        with pytest.raises(error):
            getattr(calendar, method)(*arguments)
    assert calendar.undo() is True
    assert calendar.entries() == []
    assert calendar.undo() is False


def test_lock_and_unlock_are_no_steps(calendar):
    calendar.add(START, END)
    calendar.lock()
    with pytest.raises(spans.Locked):
        calendar.undo()
    assert calendar.locked() is True
    calendar.unlock()
    assert calendar.undo() is True
    assert calendar.locked() is False
    assert calendar.undo() is False


def test_initialising_again_is_one_step_and_keeps_ids(calendar):
    calendar_with(calendar, ("09:00", "10:00"), ("11:00", "12:00"))
    before = calendar.entries()
    calendar.__init__()
    assert calendar.entries() == []
    assert calendar.add(START, END) == 3
    calendar.undo()
    assert calendar.undo() is True
    assert calendar.entries() == before
    assert calendar.add(START, END) == 4


def test_a_method_that_calls_others_is_one_step():
    class Doubling(spans.Calendar):
        @spans._changes_contents
        def add_twice(self):
            self.add(START, END)
            self.add(START, END)

    calendar = Doubling()
    calendar.add_twice()
    assert calendar.undo() is True
    assert calendar.entries() == []
    assert calendar.undo() is False


def test_repeat_makes_copies_at_later_days(calendar):
    calendar.add(START, END, "Gym", ["sport"], True)
    assert calendar.repeat(1, 7, 3) == [2, 3, 4]
    assert calendar.entries() == [
        entry_dict(
            id,
            f"2024-05-{day} 09:30",
            f"2024-05-{day} 10:00",
            "Gym",
            ["sport"],
            True,
        )
        for id, day in ((1, "02"), (2, "09"), (3, "16"), (4, "23"))
    ]


def test_repeat_crosses_years_and_leap_days(calendar):
    calendar.add("2027-12-31 23:00", "2028-01-01 01:00")
    calendar.repeat(1, 60, 1)
    assert calendar.get(2) == entry_dict(2, "2028-02-29 23:00", "2028-03-01 01:00")


def test_repeat_copies_have_no_link_to_the_original(calendar):
    calendar.add(START, END)
    calendar.repeat(1, 1, 2)
    calendar.change(1, title="new")
    calendar.remove(2)
    assert calendar.get(3) == entry_dict(3, "2024-05-04 09:30", "2024-05-04 10:00")


def test_repeat_is_one_step_and_ids_are_not_given_again(calendar):
    calendar.add(START, END)
    calendar.repeat(1, 1, 3)
    assert calendar.undo() is True
    assert calendar.entries() == [entry_dict(1)]
    assert calendar.add(START, END) == 5


@pytest.mark.parametrize(
    "repeat_arguments, error",
    [
        (("1", 0, 0), spans.BadValue),
        ((True, 1, 1), spans.BadValue),
        ((9, 0, 1), spans.BadValue),
        ((9, 1, 0), spans.BadValue),
        ((1, -1, 1), spans.BadValue),
        ((1, 1.0, 1), spans.BadValue),
        ((1, 1, True), spans.BadValue),
        ((1, None, 1), spans.BadValue),
        ((9, 10**100, 1), spans.NotFound),
        ((1, 10**100, 1), spans.BadTime),
        ((1, 1, 10**100), spans.BadTime),
        ((1, 10000, 3), spans.BadTime),
    ],
)
def test_repeat_that_fails_changes_nothing(calendar, repeat_arguments, error):
    calendar.add(START, END)
    with pytest.raises(error):
        calendar.repeat(*repeat_arguments)
    assert calendar.entries() == [entry_dict(1)]
    assert calendar.add(START, END) == 2
    calendar.undo()
    calendar.undo()
    assert calendar.undo() is False


def test_repeat_may_reach_the_last_minute_of_2099(calendar):
    calendar.add("2099-12-29 23:00", "2099-12-29 23:59")
    assert calendar.repeat(1, 1, 2) == [2, 3]
    assert calendar.get(3)["end"] == "2099-12-31 23:59"


@pytest.mark.parametrize(
    "original_start, original_end",
    [
        ("2099-12-30 10:00", "2099-12-30 11:00"),
        ("2099-12-29 23:00", "2099-12-30 00:00"),
    ],
)
def test_repeat_past_2099_is_a_bad_time(calendar, original_start, original_end):
    calendar.add(original_start, original_end)
    with pytest.raises(spans.BadTime):
        calendar.repeat(1, 1, 2)
    assert len(calendar.entries()) == 1


def test_repeat_of_a_locked_calendar_checks_the_lock_first(calendar):
    calendar.lock()
    with pytest.raises(spans.Locked):
        calendar.repeat("x", 0, 0)
    with pytest.raises(spans.Locked):
        calendar.repeat()


def test_conflicts_example(calendar):
    calendar_with(
        calendar, ("09:00", "11:00"), ("10:00", "12:00"), ("11:00", "13:00")
    )
    assert calendar.conflicts() == [[1, 2], [2, 3]]


@pytest.mark.parametrize(
    "times, expected",
    [
        ([], []),
        ([("09:00", "10:00")], []),
        ([("09:00", "10:00"), ("10:00", "11:00")], []),
        ([("10:00", "11:00"), ("09:00", "10:00")], []),
        ([("09:00", "10:01"), ("10:00", "11:00")], [[1, 2]]),
        ([("09:00", "10:00"), ("09:00", "10:00")], [[1, 2]]),
        ([("09:00", "12:00"), ("10:00", "11:00")], [[1, 2]]),
        ([("10:00", "11:00"), ("09:00", "12:00")], [[1, 2]]),
        ([("09:00", "10:00"), ("09:00", "11:00")], [[1, 2]]),
        ([("09:00", "11:00"), ("10:00", "11:00")], [[1, 2]]),
    ],
)
def test_conflicts_are_entries_that_share_a_minute(calendar, times, expected):
    calendar_with(calendar, *times)
    assert calendar.conflicts() == expected


def test_conflicts_are_ordered_by_ids_not_by_time(calendar):
    calendar_with(
        calendar, ("13:00", "14:00"), ("09:00", "10:00"), ("09:00", "14:00")
    )
    calendar.add(day("09:30"), day("13:30"))
    assert calendar.conflicts() == [[1, 3], [1, 4], [2, 3], [2, 4], [3, 4]]


def test_conflicts_order_ids_as_numbers(calendar):
    calendar_with(calendar, *[("09:00", "10:00")] * 11)
    pairs = [[one, other] for one in range(1, 12) for other in range(one + 1, 12)]
    assert calendar.conflicts() == pairs


def test_conflicts_across_days(calendar):
    calendar.add("2024-05-01 23:00", "2024-05-03 01:00")
    calendar.add("2024-05-03 00:59", "2024-05-04 00:00")
    calendar.add("2024-05-04 00:00", "2024-05-05 00:00")
    assert calendar.conflicts() == [[1, 2]]


def test_conflicts_include_tentative_entries(calendar):
    calendar.add(START, END, tentative=True)
    calendar.add(START, END, tags=["a"], tentative=True)
    calendar.add(START, END, tags=["b"])
    assert calendar.conflicts() == [[1, 2], [1, 3], [2, 3]]


def test_conflicts_follow_changes(calendar):
    calendar_with(calendar, ("09:00", "11:00"), ("10:00", "12:00"))
    calendar.change(2, start=day("11:00"))
    assert calendar.conflicts() == []
    calendar.undo()
    assert calendar.conflicts() == [[1, 2]]
    calendar.remove(1)
    assert calendar.conflicts() == []


def test_conflicts_works_while_locked_and_returns_new_lists(calendar):
    calendar_with(calendar, ("09:00", "11:00"), ("10:00", "12:00"))
    calendar.lock()
    found = calendar.conflicts()
    found[0].clear()
    found.clear()
    assert calendar.conflicts() == [[1, 2]]


def test_set_hours_replaces_and_lists_by_weekday(calendar):
    assert calendar.hours() == []
    assert calendar.set_hours(7, "00:00", "24:00") is None
    calendar.set_hours(1, "08:00", "12:00")
    calendar.set_hours(1, "09:00", "17:00")
    assert calendar.hours() == [[1, "09:00", "17:00"], [7, "00:00", "24:00"]]
    calendar.hours()[0].clear()
    assert calendar.hours()[0] == [1, "09:00", "17:00"]


def test_clear_hours(calendar):
    calendar.set_hours(2, "23:59", "24:00")
    assert calendar.clear_hours(3) is None
    assert calendar.clear_hours(2) is None
    assert calendar.hours() == []


NOT_WEEKDAYS = [0, 8, -1, 10**5000, True, 1.0, "1", None]
NOT_WEEKDAY_IDS = ["0", "8", "-1", "huge", "bool", "float", "str", "none"]


@pytest.mark.parametrize("weekday", NOT_WEEKDAYS, ids=NOT_WEEKDAY_IDS)
def test_bad_weekday(calendar, weekday):
    with pytest.raises(spans.BadValue):
        calendar.set_hours(weekday, "x", "x")
    with pytest.raises(spans.BadValue):
        calendar.clear_hours(weekday)
    assert calendar.hours() == []


NOT_DAY_TIMES = [
    None,
    900,
    b"09:00",
    "",
    "9:00",
    "09:60",
    "24:01",
    "25:00",
    " 09:00",
    "09:00\n",
    "０9:00",
    START,
]


@pytest.mark.parametrize("value", NOT_DAY_TIMES)
def test_bad_time_of_day(calendar, value):
    with pytest.raises(spans.BadTime):
        calendar.set_hours(1, value, "10:00")
    with pytest.raises(spans.BadTime):
        calendar.set_hours(1, "10:00", value)
    assert calendar.hours() == []


@pytest.mark.parametrize(
    "start, end, error",
    [
        ("24:00", "24:00", spans.BadTime),
        ("10:00", "10:00", spans.BadSpan),
        ("11:00", "10:00", spans.BadSpan),
        ("11:00", "x", spans.BadTime),
    ],
)
def test_set_hours_checks_in_order(calendar, start, end, error):
    with pytest.raises(error):
        calendar.set_hours(1, start, end)
    assert calendar.undo() is False


class Weekday(int):
    def __hash__(self):
        return 0


def test_hours_are_stored_as_plain_values(calendar):
    calendar.set_hours(Weekday(4), Disguised("09:00"), Disguised("24:00"))
    [listed] = calendar.hours()
    assert [type(part) for part in listed] == [int, str, str]
    # 2024-05-02 is a Thursday.
    assert calendar.free(day("00:00"), day("23:59")) == day_spans(("09:00", "23:59"))


def test_hours_are_undone(calendar):
    calendar.set_hours(1, "09:00", "17:00")
    calendar.set_hours(1, "09:00", "17:00")
    calendar.clear_hours(2)
    calendar.set_hours(1, "10:00", "17:00")
    calendar.clear_hours(1)
    for expected in [[[1, "10:00", "17:00"]], [[1, "09:00", "17:00"]], []]:
        assert calendar.undo() is True
        assert calendar.hours() == expected
    assert calendar.undo() is False


def test_initialising_again_takes_hours_away_in_one_step(calendar):
    calendar.set_hours(1, "09:00", "17:00")
    calendar.add(START, END)
    calendar.__init__()
    assert calendar.hours() == []
    assert calendar.entries() == []
    calendar.undo()
    assert calendar.hours() == [[1, "09:00", "17:00"]]
    assert calendar.entries() == [entry_dict(1)]


def test_free_is_cut_to_working_hours(calendar):
    calendar.set_hours(4, "09:00", "17:00")
    calendar_with(calendar, ("08:00", "10:00"), ("12:00", "13:00"))
    start, end = "2024-05-01 00:00", "2024-05-04 00:00"
    expected = day_spans(("10:00", "12:00"), ("13:00", "17:00"))
    assert calendar.free(start, end) == expected
    assert calendar.free(start, end, 121) == expected[1:]
    assert calendar.busy(start, end) == day_spans(
        ("08:00", "10:00"), ("12:00", "13:00")
    )


@pytest.mark.parametrize(
    "start, end",
    [("07:00", "08:00"), ("08:00", "09:00"), ("17:00", "18:00")],
)
def test_free_outside_working_hours_is_empty(calendar, start, end):
    calendar.set_hours(4, "09:00", "17:00")
    assert calendar.free(day(start), day(end)) == []


def test_free_without_hours_on_these_days_is_empty(calendar):
    calendar.set_hours(1, "00:00", "24:00")
    assert calendar.free(START, END) == []
    calendar.clear_hours(1)
    assert calendar.free(START, END) == [[START, END]]


def test_free_stays_one_stretch_across_midnight(calendar):
    calendar.set_hours(4, "22:00", "24:00")
    calendar.set_hours(5, "00:00", "02:00")
    expected = [["2024-05-02 22:00", "2024-05-03 02:00"]]
    week = ("2024-05-01 00:00", "2024-05-05 00:00")
    assert calendar.free(*week, 240) == expected
    assert calendar.free(*week, 241) == []


def test_free_in_the_last_minutes_of_2099(calendar):
    for weekday in range(1, 8):
        calendar.set_hours(weekday, "00:00", "24:00")
    start, end = "2099-12-30 12:00", "2099-12-31 23:59"
    assert calendar.free(start, end) == [[start, end]]
    whole = ("2000-01-01 00:00", "2099-12-31 23:59")
    assert calendar.free(*whole) == [list(whole)]


def test_clear_example(calendar):
    calendar_with(calendar, ("09:00", "12:00"))
    assert calendar.clear(day("10:00"), day("11:00")) == [1]
    assert calendar.entries() == [
        entry_dict(1, day("09:00"), day("10:00")),
        entry_dict(2, day("11:00"), day("12:00")),
    ]


@pytest.mark.parametrize(
    "times, left",
    [
        (("10:00", "11:00"), []),
        (("10:01", "10:59"), []),
        (("10:00", "10:30"), []),
        (("10:30", "11:00"), []),
        (("09:00", "10:30"), [("09:00", "10:00")]),
        (("09:00", "11:00"), [("09:00", "10:00")]),
        (("10:30", "12:00"), [("11:00", "12:00")]),
        (("10:00", "12:00"), [("11:00", "12:00")]),
    ],
)
def test_clear_removes_or_shortens(calendar, times, left):
    calendar_with(calendar, times)
    assert calendar.clear(day("10:00"), day("11:00")) == [1]
    assert calendar.entries() == [
        entry_dict(1, day(start), day(end)) for start, end in left
    ]
    assert calendar.add(START, END) == 2


@pytest.mark.parametrize(
    "times",
    [("08:00", "09:00"), ("09:00", "10:00"), ("11:00", "12:00"), ("13:00", "14:00")],
)
def test_clear_leaves_entries_outside_and_is_no_step(calendar, times):
    calendar_with(calendar, times)
    assert calendar.clear(day("10:00"), day("11:00")) == []
    assert calendar.entries() == [entry_dict(1, day(times[0]), day(times[1]))]
    assert calendar.undo() is True
    assert calendar.undo() is False


def test_clear_gives_new_ids_in_the_order_of_the_split_ids(calendar):
    calendar.add(day("09:00"), day("13:00"), "late", ["a"], True)
    calendar.add(day("10:15"), day("10:45"))
    calendar.add(day("08:00"), day("12:00"), "early", ["b", "a"])
    assert calendar.clear(day("10:00"), day("11:00")) == [1, 2, 3]
    assert calendar.entries() == [
        entry_dict(3, day("08:00"), day("10:00"), "early", ["a", "b"]),
        entry_dict(1, day("09:00"), day("10:00"), "late", ["a"], True),
        entry_dict(5, day("11:00"), day("12:00"), "early", ["a", "b"]),
        entry_dict(4, day("11:00"), day("13:00"), "late", ["a"], True),
    ]


def test_clear_by_tag_touches_only_those_entries(calendar):
    calendar.add(day("09:00"), day("12:00"), tags=["work"])
    calendar.add(day("09:00"), day("12:00"), tags=["home"])
    calendar.add(day("10:00"), day("11:00"))
    assert calendar.clear(day("08:00"), day("13:00"), " WORK ") == [1]
    assert [entry["id"] for entry in calendar.entries()] == [2, 3]
    assert calendar.clear(day("08:00"), day("13:00"), tag="unused") == []


def test_clear_is_one_step_and_ids_are_not_given_again(calendar):
    calendar_with(calendar, ("09:00", "12:00"), ("10:00", "11:00"))
    uncleared = calendar.entries()
    calendar.clear(day("10:00"), day("11:00"))
    assert calendar.undo() is True
    assert calendar.entries() == uncleared
    assert calendar.add(START, END) == 4


@pytest.mark.parametrize(
    "bad_arguments, error",
    [
        (("nonsense", END, "_"), spans.BadTime),
        ((START, "nonsense", "_"), spans.BadTime),
        ((END, START, "_"), spans.BadName),
        ((END, START), spans.BadSpan),
        ((START, START), spans.BadSpan),
    ],
)
def test_clear_that_fails_changes_nothing(calendar, bad_arguments, error):
    calendar_with_meeting(calendar)
    with pytest.raises(error):
        calendar.clear(*bad_arguments)
    assert calendar.entries() == [meeting()]
    assert calendar.add(START, END) == 2


@pytest.fixture
def group():
    return spans.Group()


def busy_calendar(*times):
    return calendar_with(spans.Calendar(), *times)


def test_new_group_is_empty_and_groups_are_independent(group):
    assert group.put("ann", spans.Calendar()) is None
    assert spans.Group().names() == []


def test_names_are_cleaned_and_sorted(group):
    for name in (" Bob ", "ann", "10", "9"):
        group.put(name, spans.Calendar())
    assert group.names() == ["10", "9", "ann", "bob"]
    group.names().clear()
    assert len(group.names()) == 4


def test_put_replaces_the_calendar_of_the_same_name(group):
    group.put("ann", busy_calendar(("09:00", "10:00")))
    group.put(" ANN", spans.Calendar())
    assert group.names() == ["ann"]
    assert group.available(day("09:00"), day("10:00")) == ["ann"]


def test_drop_takes_out_one_name_only(group):
    calendar = spans.Calendar()
    group.put("ann", calendar)
    group.put("bob", calendar)
    assert group.drop(" Ann ") is None
    assert group.names() == ["bob"]
    with pytest.raises(spans.NotFound):
        group.drop("ann")


@pytest.mark.parametrize("name", ["", "a b", "a" * 21, None, 1])
def test_group_bad_name(group, name):
    with pytest.raises(spans.BadName):
        group.put(name, "no calendar")
    with pytest.raises(spans.BadName):
        group.drop(name)
    assert group.names() == []


@pytest.mark.parametrize("value", [None, 1, "ann", spans.Calendar, spans.Group()])
def test_put_needs_a_calendar(group, value):
    calendar = spans.Calendar()
    group.put("ann", calendar)
    with pytest.raises(spans.BadValue):
        group.put("ann", value)
    calendar.add(day("09:00"), day("10:00"))
    assert group.available(day("09:00"), day("10:00")) == []


def test_group_free_is_when_all_are_free(group):
    group.put("ann", busy_calendar(("09:00", "10:00"), ("12:00", "13:00")))
    group.put("bob", busy_calendar(("09:30", "11:00"), ("13:00", "14:00")))
    start, end = day("08:00"), day("15:00")
    expected = day_spans(("08:00", "09:00"), ("11:00", "12:00"), ("14:00", "15:00"))
    assert group.free(start, end) == expected
    assert group.free(start, end, 60) == expected
    assert group.free(start, end, 61) == []
    assert group.free(start, end, 10**100) == []


def test_group_free_follows_later_changes_and_hours(group):
    calendar = spans.Calendar()
    group.put("ann", calendar)
    group.put("bob", calendar)
    for weekday in range(1, 8):
        calendar.set_hours(weekday, "09:00", "17:00")
    calendar.add(day("10:00"), day("11:00"), tentative=True)
    calendar.lock()
    assert group.free(day("09:00"), day("18:00")) == day_spans(
        ("09:00", "10:00"), ("11:00", "17:00")
    )


def test_group_free_and_available_ask_the_calendar(group):
    class Never(spans.Calendar):
        def free(self, start, end, minutes=1, tentative=True):
            return []

    group.put("never", Never())
    assert group.free(START, END) == []
    assert group.available(START, END) == []


def test_empty_group_is_free_all_the_time(group):
    assert group.free(day("09:00"), day("10:00")) == day_spans(("09:00", "10:00"))
    assert group.free(day("09:00"), day("10:00"), 61) == []
    assert group.available(day("09:00"), day("10:00")) == []


def test_available_needs_the_whole_time(group):
    group.put("late", busy_calendar(("10:59", "12:00")))
    group.put("early", busy_calendar(("08:00", "09:01")))
    group.put("touching", busy_calendar(("08:00", "09:00"), ("11:00", "12:00")))
    group.put("inside", busy_calendar(("10:00", "10:01")))
    assert group.available(day("09:00"), day("11:00")) == ["touching"]


@pytest.mark.parametrize("method", ["free", "available"])
@pytest.mark.parametrize(
    "start, end, error",
    [
        ("nonsense", END, spans.BadTime),
        (END, "nonsense", spans.BadTime),
        (END, START, spans.BadSpan),
        (START, START, spans.BadSpan),
    ],
)
def test_group_query_bad_times(group, method, start, end, error):
    with pytest.raises(error):
        getattr(group, method)(start, end)


@pytest.mark.parametrize("minutes", [0, -1, 1.0, True, None])
def test_group_free_bad_minutes_wins_over_bad_span(group, minutes):
    with pytest.raises(spans.BadValue):
        group.free(END, START, minutes)
    with pytest.raises(spans.BadTime):
        group.free("nonsense", END, minutes)


def test_totals_example(calendar):
    calendar.add(day("09:00"), day("10:00"), tags=["a", "b"])
    calendar.add(day("09:30"), day("11:00"), tags=["a"])
    assert calendar.totals(day("00:00"), "2024-05-03 00:00") == {"a": 120, "b": 60}


@pytest.mark.parametrize(
    "entries, totals",
    [
        ([], {}),
        ([("07:00", "09:00"), ("12:00", "13:00")], {}),
        ([("08:00", "09:01"), ("11:59", "13:00")], {"a": 2}),
        ([("08:00", "13:00")], {"a": 180}),
        ([("09:00", "10:00"), ("09:00", "10:00")], {"a": 60}),
        ([("09:00", "11:00"), ("09:30", "10:00")], {"a": 120}),
        ([("09:00", "09:10"), ("09:10", "09:20"), ("10:00", "10:05")], {"a": 25}),
    ],
)
def test_totals_counts_each_minute_once_inside_the_times(calendar, entries, totals):
    for start, end in entries:
        calendar.add(day(start), day(end), tags=["a"])
    assert calendar.totals(day("09:00"), day("12:00")) == totals


def test_totals_includes_tentative_and_skips_untagged_entries(calendar):
    calendar.add(day("09:00"), day("10:00"), tags=["a"], tentative=True)
    calendar.add(day("10:00"), day("11:00"))
    assert calendar.totals(day("00:00"), day("23:00")) == {"a": 60}


def test_totals_across_days_ignores_working_hours(calendar):
    calendar.set_hours(4, "09:00", "10:00")
    calendar.add("2024-05-01 23:00", "2024-05-03 01:00", tags=["a"])
    assert calendar.totals("2024-05-01 00:00", "2024-05-04 00:00") == {"a": 26 * 60}


def test_totals_result_belongs_to_the_caller(calendar):
    calendar.add(START, END, tags=["a"])
    calendar.totals(START, END).clear()
    assert calendar.totals(START, END) == {"a": 30}


@pytest.mark.parametrize(
    "start, end, expected_error",
    [
        (END, "nonsense", spans.BadTime),
        (START, START, spans.BadSpan),
        (END, START, spans.BadSpan),
    ],
)
def test_totals_bad_times(calendar, start, end, expected_error):
    with pytest.raises(expected_error):
        calendar.totals(start, end)


SAVED = (
    "spans|3\n"
    "hours|1|09:00|17:00\n"
    "entry|2|2024-05-02 09:00|2024-05-02 10:00|firm|home,work|Tea\n"
)


def saved_entry(id=1, start=START, end=END, kind="firm", tags="", title=""):
    return f"entry|{id}|{start}|{end}|{kind}|{tags}|{title}\n"


def test_to_text_example(calendar):
    calendar.add(START, END)
    calendar.remove(1)
    calendar.set_hours(1, "09:00", "17:00")
    calendar.add("2024-05-02 09:00", END, "Tea", ["work", "home"])
    assert calendar.to_text() == SAVED


def test_to_text_of_an_empty_calendar(calendar):
    assert calendar.to_text() == "spans|1\n"


def test_to_text_orders_hours_and_entries(calendar):
    calendar.set_hours(7, "00:00", "24:00")
    calendar.set_hours(2, "09:00", "17:00")
    calendar.add("2025-01-01 00:00", "2025-01-02 00:00", tentative=True)
    calendar.add(START, END)
    assert calendar.to_text() == (
        "spans|3\nhours|2|09:00|17:00\nhours|7|00:00|24:00\n"
        + saved_entry(2)
        + saved_entry(1, "2025-01-01 00:00", "2025-01-02 00:00", "tentative")
    )


@pytest.mark.parametrize(
    "title, written",
    [
        ("a|b", "a|b"),
        ("a\\b", "a\\\\b"),
        ("a\nb\rc", "a\\nb\\rc"),
        ("\\n", "\\\\n"),
        ("\\\n", "\\\\\\n"),
        (" \t\x0b\x0c\x1c\x85\u2028\x00 ", " \t\x0b\x0c\x1c\x85\u2028\x00 "),
    ],
)
def test_titles_are_saved_and_read_back(calendar, title, written):
    calendar.add(START, END, title)
    text = "spans|2\n" + saved_entry(title=written)
    assert calendar.to_text() == text
    assert spans.from_text(text).get(1)["title"] == title


def test_from_text_returns_a_new_unlocked_calendar_without_steps():
    calendar = spans.from_text(SAVED)
    assert not calendar.locked()
    assert calendar.undo() is False
    assert calendar.hours() == [[1, "09:00", "17:00"]]
    assert calendar.entries() == [
        entry_dict(2, "2024-05-02 09:00", title="Tea", tags=["home", "work"])
    ]
    assert calendar.add(START, END) == 3


def test_to_text_works_while_locked_and_the_lock_is_not_saved():
    calendar = spans.from_text(SAVED)
    calendar.lock()
    assert calendar.to_text() == SAVED
    assert not spans.from_text(calendar.to_text()).locked()


def test_from_text_takes_a_str_subclass_as_its_characters():
    class Odd(str):
        def split(self, *args):
            return []

        def __ne__(self, other):
            return True

    assert spans.from_text(Odd(SAVED)).to_text() == SAVED


@pytest.mark.parametrize("value", [None, 1, SAVED.encode()])
def test_from_text_needs_a_string(value):
    with pytest.raises(spans.BadValue):
        spans.from_text(value)


HOURS = "hours|1|09:00|17:00\n"

BAD_TEXTS = [
    "",
    "\n",
    "3\n",
    "spans|\n",
    "spans|0\n",
    "spans|-1\n",
    "spans|03\n",
    "spans|+3\n",
    "spans| 3\n",
    "spans|３\n",
    "spans|1_0\n",
    "spans|" + "9" * 5000 + "\n",
    "other|3\n",
    "spans|3",
    "spans|3\n\n",
    "\nspans|3\n",
    "spans|3\r\n",
    SAVED[:-1],
    SAVED + "\n",
    "spans|3\nspans|3\n",
    "spans|3\nnote|x\n",
    "spans|3\nhours\n",
    "spans|3\n" + HOURS + HOURS,
    "spans|3\nhours|2|09:00|17:00\n" + HOURS,
    "spans|3\n" + saved_entry() + HOURS,
    "spans|3\nhours|0|09:00|17:00\n",
    "spans|3\nhours|8|09:00|17:00\n",
    "spans|3\nhours|01|09:00|17:00\n",
    "spans|3\nhours|1|17:00|09:00\n",
    "spans|3\nhours|1|09:00|09:00\n",
    "spans|3\nhours|1|24:00|24:00\n",
    "spans|3\nhours|1|9:00|17:00\n",
    "spans|3\nhours|1|09:00|17:00|\n",
    "spans|3\n" + saved_entry(0),
    "spans|3\n" + saved_entry(3),
    "spans|3\n" + saved_entry("01"),
    "spans|3\n" + saved_entry() + saved_entry(),
    "spans|3\n" + saved_entry(2) + saved_entry(1),
    "spans|3\n" + saved_entry(1) + saved_entry(1, end="2024-05-02 11:00"),
    "spans|3\n" + saved_entry(start=END, end=START),
    "spans|3\n" + saved_entry(start=END),
    "spans|3\n" + saved_entry(start="2023-02-29 09:00"),
    "spans|3\n" + saved_entry(kind="Firm"),
    "spans|3\n" + saved_entry(kind=""),
    "spans|3\n" + saved_entry(tags="work,home"),
    "spans|3\n" + saved_entry(tags="a,a"),
    "spans|3\n" + saved_entry(tags="Work"),
    "spans|3\n" + saved_entry(tags=" work"),
    "spans|3\n" + saved_entry(tags="a,"),
    "spans|3\n" + saved_entry(tags="a_b"),
    "spans|3\n" + saved_entry(title="a\\"),
    "spans|3\n" + saved_entry(title="a\\t"),
    "spans|3\n" + saved_entry(title="a\rb"),
    "spans|3\n" + saved_entry(title="a\nb"),
    f"spans|3\nentry|1|{START}|{END}|firm|\n",
]


@pytest.mark.parametrize("text", BAD_TEXTS)
def test_from_text_rejects_what_to_text_cannot_return(text):
    with pytest.raises(spans.BadText):
        spans.from_text(text)


def test_tags_lists_each_tag_once_in_order(calendar):
    assert calendar.tags() == []
    calendar.add(START, END, tags=["work", "home"])
    calendar.add(START, END, tags=["work", "a"], tentative=True)
    calendar.add(START, END)
    assert calendar.tags() == ["a", "home", "work"]
    calendar.tags().clear()
    calendar.lock()
    assert calendar.tags() == ["a", "home", "work"]


def test_tags_forgets_those_of_removed_entries(calendar):
    calendar.add(START, END, tags=["a"])
    calendar.remove(1)
    assert calendar.tags() == []


def test_rename_tag_example(calendar):
    calendar.add(START, END, tags=["job", "work"])
    calendar.add(START, END, tags=["job"])
    assert calendar.rename_tag("job", "work") == [1, 2]
    assert calendar.tags() == ["work"]
    assert calendar.get(1) == entry_dict(1, tags=["work"])
    assert calendar.get(2) == entry_dict(2, tags=["work"])


def test_rename_tag_returns_ids_ascending_and_keeps_tags_in_order(calendar):
    calendar.add(day("11:00"), day("12:00"), "late", ["b", "m"], True)
    calendar.add(day("09:00"), day("10:00"), tags=["b"])
    calendar.add(day("09:00"), day("10:00"), tags=["other"])
    assert calendar.rename_tag(" B ", "Z") == [1, 2]
    late = entry_dict(1, day("11:00"), day("12:00"), "late", ["m", "z"], True)
    assert calendar.get(1) == late
    assert calendar.get(3)["tags"] == ["other"]
    assert calendar.tags() == ["m", "other", "z"]


def test_rename_tag_is_one_step(calendar):
    calendar.add(START, END, tags=["job", "work"])
    calendar.add(START, END, tags=["job"])
    before = calendar.to_text()
    calendar.rename_tag("job", "work")
    assert calendar.undo() is True
    assert calendar.to_text() == before


def test_rename_tag_to_itself_changes_nothing_and_is_no_step(calendar):
    calendar.add(START, END, tags=["a"])
    assert calendar.rename_tag("a", " A") == [1]
    assert calendar.get(1) == entry_dict(1, tags=["a"])
    assert calendar.undo() is True
    assert calendar.undo() is False


@pytest.mark.parametrize(
    "old, new, error",
    [
        ("none", "a", spans.NotFound),
        ("none", "none", spans.NotFound),
        ("_", "a", spans.BadName),
        ("none", "_", spans.BadName),
        ("a", None, spans.BadName),
        (None, "a", spans.BadName),
    ],
)
def test_failed_rename_tag_changes_nothing(calendar, old, new, error):
    calendar.add(START, END, tags=["a"])
    with pytest.raises(error):
        calendar.rename_tag(old, new)
    assert calendar.get(1) == entry_dict(1, tags=["a"])
    assert calendar.undo() is True
    assert calendar.undo() is False


def test_rename_tag_names_the_first_bad_argument(calendar):
    with pytest.raises(spans.BadName, match="first_"):
        calendar.rename_tag("first_", "second_")
