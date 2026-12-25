import pytest

import spans

START = "2024-05-02 09:30"
END = "2024-05-02 10:00"


@pytest.fixture
def calendar():
    return spans.Calendar()


def test_new_calendar_is_empty(calendar):
    assert calendar.entries() == []


def test_add_returns_ids_counting_from_one(calendar):
    assert [calendar.add(START, END) for _ in range(3)] == [1, 2, 3]


def test_entry_is_listed_as_dict(calendar):
    calendar.add(START, END)
    assert calendar.entries() == [
        {"id": 1, "start": START, "end": END, "title": "", "tags": [],
         "tentative": False}]


def test_calendars_are_independent(calendar):
    other = spans.Calendar()
    calendar.add(START, END)
    assert other.entries() == []
    assert other.add(START, END) == 1


def test_entries_are_sorted_by_start_then_end_then_id(calendar):
    calendar.add("2024-05-03 09:00", "2024-05-03 10:00")
    calendar.add("2024-05-02 09:00", "2024-05-02 12:00")
    calendar.add("2024-05-02 09:00", "2024-05-02 11:00")
    calendar.add("2024-05-02 09:00", "2024-05-02 11:00")
    assert [entry["id"] for entry in calendar.entries()] == [3, 4, 2, 1]


def test_changing_the_result_does_not_change_the_calendar(calendar):
    calendar.add(START, END)
    calendar.entries()[0]["start"] = "changed"
    assert calendar.entries()[0]["start"] == START


@pytest.mark.parametrize("start, end", [
    ("2000-01-01 00:00", "2099-12-31 23:59"),
    ("2024-02-29 00:00", "2024-02-29 00:01"),
])
def test_limits_are_accepted(calendar, start, end):
    assert calendar.add(start, end) == 1


@pytest.mark.parametrize("value", [
    None, 5, b"2024-05-02 09:30", "", "2024-05-02", "2024-5-2 9:30",
    "2024-05-02T09:30", " 2024-05-02 09:30", "2024-05-02 09:30\n",
    "2024-05-02 09:30:00", "２０２４-05-02 09:30", "2023-02-29 09:30",
    "2024-13-01 09:30", "2024-04-31 09:30", "2024-05-02 24:00",
    "2024-05-02 09:60", "1999-12-31 23:59", "2100-01-01 00:00",
])
@pytest.mark.parametrize("position", [0, 1])
def test_bad_time_is_refused(calendar, value, position):
    arguments = [START, END]
    arguments[position] = value
    with pytest.raises(spans.BadTime):
        calendar.add(*arguments)
    assert calendar.entries() == []


@pytest.mark.parametrize("start, end", [(START, START), (END, START)])
def test_start_not_before_end_is_refused(calendar, start, end):
    with pytest.raises(spans.BadSpan):
        calendar.add(start, end)
    assert calendar.add(START, END) == 1


@pytest.mark.parametrize(
    "error",
    [spans.BadValue, spans.BadTime, spans.BadSpan, spans.NotFound])
def test_error_hierarchy(error):
    assert error.__bases__ == (spans.SpansError,)
    assert spans.SpansError.__bases__ == (Exception,)


def day(*times):
    return [f"2024-05-02 {time}" for time in times]


def busy_on_day(calendar, entries, start, end):
    for entry in entries:
        calendar.add(*day(*entry))
    return calendar.busy(*day(start, end))


def test_busy_example(calendar):
    entries = [("09:00", "10:00"), ("10:00", "11:00"), ("13:00", "15:00")]
    result = busy_on_day(calendar, entries, "09:30", "14:00")
    assert result == [day("09:30", "11:00"), day("13:00", "14:00")]


@pytest.mark.parametrize("entries, expected", [
    ([], []),
    ([("07:00", "08:00"), ("18:00", "19:00")], []),
    ([("08:00", "09:00"), ("17:00", "18:00")], []),
    ([("08:00", "18:00")], [("09:00", "17:00")]),
    ([("10:00", "12:00"), ("11:00", "13:00")], [("10:00", "13:00")]),
    ([("10:00", "15:00"), ("11:00", "12:00"), ("14:00", "16:00")],
     [("10:00", "16:00")]),
    ([("10:00", "11:00"), ("10:00", "11:00")], [("10:00", "11:00")]),
    ([("12:00", "13:00"), ("10:00", "11:59")],
     [("10:00", "11:59"), ("12:00", "13:00")]),
])
def test_busy_joins_cuts_and_orders(calendar, entries, expected):
    result = busy_on_day(calendar, entries, "09:00", "17:00")
    assert result == [day(*pair) for pair in expected]


def test_busy_across_days(calendar):
    calendar.add("2024-05-02 23:00", "2024-05-03 00:00")
    calendar.add("2024-05-03 00:00", "2024-05-03 01:00")
    assert calendar.busy("2024-05-01 00:00", "2024-05-04 00:00") == [
        ["2024-05-02 23:00", "2024-05-03 01:00"]
    ]


BAD_TIME_CASES = [
    ("bad", END, spans.BadTime),
    (START, "bad", spans.BadTime),
]


@pytest.mark.parametrize("start, end, error", [
    *BAD_TIME_CASES,
    (END, "bad", spans.BadTime),
    (START, START, spans.BadSpan),
    (END, START, spans.BadSpan),
])
def test_busy_refuses_bad_arguments(calendar, start, end, error):
    with pytest.raises(error):
        calendar.busy(start, end)


def nested_list():
    value = []
    for _ in range(100_000):
        value = [value]
    return value


@pytest.mark.parametrize("value", [
    True, 2.0, 10**5000, [10**5000], nested_list(),
], ids=["bool", "float", "huge int", "list of huge int", "deep list"])
@pytest.mark.parametrize("method", ["add", "busy", "free"])
def test_value_of_any_type_is_a_bad_time(calendar, method, value):
    with pytest.raises(spans.BadTime):
        getattr(calendar, method)(value, END)


@pytest.mark.parametrize("method", ["add", "busy", "free"])
def test_first_argument_of_the_signature_is_reported(calendar, method):
    with pytest.raises(spans.BadTime, match="first"):
        getattr(calendar, method)(end="second", start="first")


@pytest.mark.parametrize("method", ["add", "busy", "free"])
def test_each_argument_is_checked_before_they_are_compared(calendar, method):
    with pytest.raises(spans.BadTime):
        getattr(calendar, method)(END, "bad")


@pytest.mark.parametrize("start, end, error", [
    *BAD_TIME_CASES,
    (END, START, spans.BadSpan),
])
def test_failed_call_changes_nothing(calendar, start, end, error):
    calendar.add(START, END)
    before = calendar.entries()
    for method in (calendar.add, calendar.busy, calendar.free):
        with pytest.raises(error):
            method(start, end)
    assert calendar.entries() == before
    assert calendar.add(START, END) == 2


@pytest.mark.parametrize("method", ["get", "remove"])
def test_get_and_remove_return_the_listed_dict(calendar, method):
    calendar.add(START, END)
    calendar.add(*day("11:00", "12:00"))
    listed = calendar.entries()[1]
    assert getattr(calendar, method)(id=2) == listed


def test_changing_a_got_entry_does_not_change_the_calendar(calendar):
    calendar.add(START, END)
    calendar.get(1)["start"] = "changed"
    assert calendar.get(1)["start"] == START


def test_remove_deletes_only_that_entry(calendar):
    calendar.add(*day("09:00", "10:00"))
    calendar.add(*day("11:00", "12:00"))
    calendar.add(*day("13:00", "14:00"))
    calendar.remove(2)
    assert [entry["id"] for entry in calendar.entries()] == [1, 3]
    assert calendar.busy(*day("08:00", "15:00")) == [
        day("09:00", "10:00"), day("13:00", "14:00")]


@pytest.mark.parametrize("removed, next_id", [([2], 3), ([1], 3), ([1, 2], 3)])
def test_removed_id_is_not_given_again(calendar, removed, next_id):
    calendar.add(START, END)
    calendar.add(START, END)
    for number in removed:
        calendar.remove(number)
    assert calendar.add(START, END) == next_id


@pytest.mark.parametrize("number", [0, -1, 2, 10**5000, -10**5000],
                         ids=["zero", "negative", "never given", "huge",
                              "huge negative"])
@pytest.mark.parametrize("method", ["get", "remove"])
def test_unknown_id_is_not_found(calendar, method, number):
    calendar.add(START, END)
    before = calendar.entries()
    with pytest.raises(spans.NotFound):
        getattr(calendar, method)(number)
    assert calendar.entries() == before


@pytest.mark.parametrize("method", ["get", "remove"])
def test_removed_id_is_not_found(calendar, method):
    calendar.add(START, END)
    calendar.remove(1)
    with pytest.raises(spans.NotFound):
        getattr(calendar, method)(1)


@pytest.mark.parametrize("value", [
    None, True, False, 1.0, "1", [1], nested_list(),
], ids=["none", "true", "false", "float", "string", "list", "deep list"])
@pytest.mark.parametrize("method", ["get", "remove"])
def test_id_of_wrong_type_is_a_bad_value(calendar, method, value):
    calendar.add(START, END)
    with pytest.raises(spans.BadValue):
        getattr(calendar, method)(value)
    assert len(calendar.entries()) == 1


@pytest.mark.parametrize("title", [
    "", "Lunch", "  spaced \n", "Caf\u00e9 \U0001f600", "\0", "x" * 10_000,
], ids=["empty", "plain", "whitespace", "unicode", "nul", "long"])
def test_title_is_kept_as_given(calendar, title):
    calendar.add(START, END, title)
    assert calendar.get(1)["title"] == title
    assert calendar.entries()[0]["title"] == title
    assert calendar.remove(1)["title"] == title


@pytest.mark.parametrize("value", [5, b"Lunch", ["Lunch"], nested_list()],
                         ids=["int", "bytes", "list", "deep list"])
def test_title_of_wrong_type_is_a_bad_value(calendar, value):
    calendar.add(START, END, "old")
    before = calendar.entries()
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, value)
    with pytest.raises(spans.BadValue):
        calendar.change(1, title=value)
    assert calendar.entries() == before
    assert calendar.add(START, END) == 2


def test_add_does_not_accept_none_as_title(calendar):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, None)
    assert calendar.entries() == []


def test_title_is_checked_before_times_are_compared(calendar):
    with pytest.raises(spans.BadValue):
        calendar.add(END, START, None)
    calendar.add(START, END)
    with pytest.raises(spans.BadValue):
        calendar.change(1, END, START, 5)


@pytest.fixture
def meeting(calendar):
    calendar.add(*day("09:00", "10:00"), "meeting")
    return calendar


def as_entry(start, end, title):
    first, last = day(start, end)
    return {"id": 1, "start": first, "end": last, "title": title, "tags": [],
            "tentative": False}


@pytest.mark.parametrize("changes, expected", [
    ({}, ("09:00", "10:00", "meeting")),
    ({"start": "08:00"}, ("08:00", "10:00", "meeting")),
    ({"end": "11:00"}, ("09:00", "11:00", "meeting")),
    ({"title": "lunch"}, ("09:00", "10:00", "lunch")),
    ({"title": ""}, ("09:00", "10:00", "")),
    ({"start": "10:00", "end": "11:00"}, ("10:00", "11:00", "meeting")),
    ({"start": "07:00", "end": "08:00", "title": "run"},
     ("07:00", "08:00", "run")),
])
def test_change_replaces_only_the_given_parts(meeting, changes, expected):
    for part in changes.keys() & {"start", "end"}:
        changes = {**changes, part: day(changes[part])[0]}
    result = meeting.change(1, **changes)
    assert result == as_entry(*expected)
    assert meeting.entries() == [result]


@pytest.mark.parametrize("arguments, error", [
    ({"start": "2024-05-02 10:00"}, spans.BadSpan),
    ({"end": "2024-05-02 09:00"}, spans.BadSpan),
    ({"start": END, "end": START, "title": "new"}, spans.BadSpan),
    ({"start": "bad", "title": "new"}, spans.BadTime),
    ({"end": ""}, spans.BadTime),
    ({"start": 5}, spans.BadTime),
    ({"start": END, "end": "bad"}, spans.BadTime),
])
def test_failed_change_changes_nothing(meeting, arguments, error):
    before = meeting.entries()
    with pytest.raises(error):
        meeting.change(1, **arguments)
    assert meeting.entries() == before


@pytest.mark.parametrize("number, error", [
    (2, spans.NotFound), (10**5000, spans.NotFound),
    (None, spans.BadValue), (True, spans.BadValue),
], ids=["unknown", "huge", "none", "bool"])
def test_change_checks_the_id_first(meeting, number, error):
    with pytest.raises(error):
        meeting.change(number, "bad")


def test_change_does_not_use_up_an_id(meeting):
    meeting.change(1, title="new")
    assert meeting.add(START, END) == 2


def test_changed_entry_is_sorted_and_busy_at_its_new_time(meeting):
    meeting.add(*day("11:00", "12:00"))
    meeting.change(1, *day("13:00", "14:00"))
    assert [entry["id"] for entry in meeting.entries()] == [2, 1]
    assert meeting.busy(*day("08:00", "15:00")) == [
        day("11:00", "12:00"), day("13:00", "14:00")]


@pytest.mark.parametrize("minutes, expected", [
    (15, [("08:45", "09:00"), ("10:00", "12:00")]),
    (30, [("10:00", "12:00")]),
])
def test_free_example(calendar, minutes, expected):
    calendar.add(*day("09:00", "10:00"))
    result = calendar.free(*day("08:45", "12:00"), minutes)
    assert result == [day(*pair) for pair in expected]


@pytest.mark.parametrize("entries, expected", [
    ([], [("09:00", "17:00")]),
    ([("07:00", "08:00"), ("18:00", "19:00")], [("09:00", "17:00")]),
    ([("08:00", "09:00"), ("17:00", "18:00")], [("09:00", "17:00")]),
    ([("08:00", "18:00")], []),
    ([("09:00", "17:00")], []),
    ([("08:00", "10:00"), ("16:00", "18:00")], [("10:00", "16:00")]),
    ([("10:00", "11:00"), ("11:00", "12:00")],
     [("09:00", "10:00"), ("12:00", "17:00")]),
    ([("10:00", "15:00"), ("11:00", "12:00"), ("14:00", "16:00")],
     [("09:00", "10:00"), ("16:00", "17:00")]),
    ([("12:00", "13:00"), ("10:00", "11:59")],
     [("09:00", "10:00"), ("11:59", "12:00"), ("13:00", "17:00")]),
])
def test_free_is_what_is_not_busy(calendar, entries, expected):
    for entry in entries:
        calendar.add(*day(*entry))
    result = calendar.free(*day("09:00", "17:00"))
    assert result == [day(*pair) for pair in expected]


@pytest.mark.parametrize("minutes, expected", [
    (1, [day("09:30", "10:00")]),
    (30, [day("09:30", "10:00")]),
    (31, []),
    (10**5000, []),
], ids=["one", "exact", "too long", "huge"])
def test_free_of_empty_calendar_obeys_minutes(calendar, minutes, expected):
    assert calendar.free(START, END, minutes) == expected


def test_free_across_days(calendar):
    calendar.add("2024-05-02 23:00", "2024-05-03 01:00")
    assert calendar.free("2024-05-02 00:00", "2024-05-04 00:00", 23 * 60) == [
        ["2024-05-02 00:00", "2024-05-02 23:00"],
        ["2024-05-03 01:00", "2024-05-04 00:00"],
    ]


@pytest.mark.parametrize("value", [
    None, True, False, 0, -1, -10**5000, 1.0, "1", nested_list(),
], ids=["none", "true", "false", "zero", "negative", "huge negative",
        "float", "string", "deep list"])
def test_bad_minutes_is_a_bad_value(calendar, value):
    with pytest.raises(spans.BadValue):
        calendar.free(START, END, value)


def test_free_checks_minutes_before_times_are_compared(calendar):
    with pytest.raises(spans.BadValue):
        calendar.free(END, START, 0)
    with pytest.raises(spans.BadTime):
        calendar.free("bad", END, 0)


@pytest.mark.parametrize("start, end", [(START, START), (END, START)])
def test_free_refuses_start_not_before_end(calendar, start, end):
    with pytest.raises(spans.BadSpan):
        calendar.free(start, end)


SHUFFLED = [("13:00", "14:00"), ("09:00", "11:00"), ("15:00", "16:00"),
            ("09:00", "10:00"), ("11:00", "12:00")]


@pytest.fixture
def shuffled(calendar):
    for times in SHUFFLED:
        calendar.add(*day(*times))
    return calendar


def test_every_list_is_ordered_whatever_the_order_of_adding(shuffled):
    window = day("08:00", "17:00")
    assert [entry["id"] for entry in shuffled.entries()] == [4, 2, 5, 1, 3]
    for pairs in (shuffled.busy(*window), shuffled.free(*window)):
        assert len(pairs) > 1
        assert pairs == sorted(pairs)


def spoil(result):
    """Change every list and dict in a result, the inner ones first."""
    if isinstance(result, dict):
        for value in result.values():
            spoil(value)
        result.clear()
    elif isinstance(result, list):
        for item in result:
            spoil(item)
        result.clear()


def everything(calendar):
    window = day("08:00", "17:00")
    return [calendar.entries(), calendar.busy(*window), calendar.free(*window),
            calendar.conflicts()]


@pytest.mark.parametrize("call", [
    lambda calendar: calendar.entries(),
    lambda calendar: calendar.busy(*day("08:00", "17:00")),
    lambda calendar: calendar.free(*day("08:00", "17:00")),
    lambda calendar: calendar.get(1),
    lambda calendar: calendar.change(1),
    lambda calendar: calendar.conflicts(),
], ids=["entries", "busy", "free", "get", "change", "conflicts"])
def test_returned_lists_and_dicts_belong_to_the_caller(shuffled, call):
    before = everything(shuffled)
    result = call(shuffled)
    spoil(result)
    assert everything(shuffled) == before
    assert call(shuffled) is not result


def test_changing_a_removed_entry_changes_nothing(shuffled):
    removed = shuffled.remove(1)
    before = everything(shuffled)
    spoil(removed)
    assert everything(shuffled) == before


def test_tags_example(calendar):
    calendar.add(START, END, tags=[" Work", "work", "Home"])
    assert calendar.get(1)["tags"] == ["home", "work"]


@pytest.mark.parametrize("tags, expected", [
    ((), []),
    ([], []),
    (("b", "a"), ["a", "b"]),
    (["  A-9  "], ["a-9"]),
    (["-"], ["-"]),
    ([" " + "X" * 20 + " "], ["x" * 20]),
])
def test_tags_are_cleaned(calendar, tags, expected):
    calendar.add(START, END, "", tags)
    assert calendar.entries()[0]["tags"] == expected


BAD_NAMES = [
    None, 5, b"work", ["work"], nested_list(), "", "   ", "x" * 21,
    "a b", "a_b", "work\n", "\twork", "\u00a0work", "caf\u00e9", "\u212a",
    "\uff11",
]
BAD_NAME_IDS = [
    "none", "int", "bytes", "list", "deep list", "empty", "spaces", "long",
    "inner space", "underscore", "newline", "tab", "no-break space",
    "accent", "kelvin sign", "wide digit",
]


@pytest.mark.parametrize("value", BAD_NAMES, ids=BAD_NAME_IDS)
def test_bad_tag_is_a_bad_name_and_changes_nothing(meeting, value):
    before = meeting.entries()
    with pytest.raises(spans.BadName):
        meeting.add(START, END, tags=["fine", value])
    with pytest.raises(spans.BadName):
        meeting.change(1, title="new", tags=[value])
    assert meeting.entries() == before
    assert meeting.add(START, END) == 2


@pytest.mark.parametrize("value", BAD_NAMES[1:], ids=BAD_NAME_IDS[1:])
def test_bad_tag_filter_is_a_bad_name(calendar, value):
    with pytest.raises(spans.BadName):
        calendar.entries(value)
    with pytest.raises(spans.BadName):
        calendar.busy(START, END, value)


def test_bad_name_is_an_error_of_the_module():
    assert spans.BadName.__bases__ == (spans.SpansError,)


@pytest.mark.parametrize("value", ["work", {"work"}, {"work": 1}, 5],
                         ids=["string", "set", "dict", "int"])
def test_tags_not_in_a_list_or_tuple_are_a_bad_value(meeting, value):
    before = meeting.entries()
    with pytest.raises(spans.BadValue):
        meeting.add(START, END, tags=value)
    with pytest.raises(spans.BadValue):
        meeting.change(1, tags=value)
    assert meeting.entries() == before


def test_add_does_not_accept_none_as_tags(calendar):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, tags=None)
    assert calendar.entries() == []


def test_tags_are_checked_before_times_are_compared(meeting):
    with pytest.raises(spans.BadName):
        meeting.add(END, START, tags=[""])
    with pytest.raises(spans.BadName):
        meeting.change(1, END, START, tags=[""])
    with pytest.raises(spans.BadName):
        meeting.busy(END, START, "")


@pytest.mark.parametrize("changes, expected", [
    ({}, ["old"]),
    ({"tags": None}, ["old"]),
    ({"tags": ["New"]}, ["new"]),
    ({"tags": []}, []),
    ({"tags": ()}, []),
])
def test_change_keeps_or_replaces_tags(calendar, changes, expected):
    calendar.add(START, END, tags=["old"])
    assert calendar.change(1, **changes)["tags"] == expected
    assert calendar.get(1)["tags"] == expected


def test_tags_do_not_share_lists_with_the_caller(calendar):
    tags = ["work"]
    calendar.add(START, END, tags=tags)
    tags.append("home")
    calendar.get(1)["tags"].append("other")
    calendar.entries()[0]["tags"].clear()
    assert calendar.remove(1)["tags"] == ["work"]


@pytest.fixture
def tagged(calendar):
    calendar.add(*day("11:00", "12:00"), tags=["work"])
    calendar.add(*day("09:00", "10:00"), tags=["home", "work"])
    calendar.add(*day("10:00", "11:00"), tags=["home"])
    calendar.add(*day("13:00", "14:00"))
    return calendar


@pytest.mark.parametrize("tag, ids, busy", [
    (None, [2, 3, 1, 4], [("09:00", "12:00"), ("13:00", "14:00")]),
    ("work", [2, 1], [("09:00", "10:00"), ("11:00", "12:00")]),
    (" HOME ", [2, 3], [("09:00", "11:00")]),
    ("unused", [], []),
])
def test_entries_and_busy_by_tag(tagged, tag, ids, busy):
    assert [entry["id"] for entry in tagged.entries(tag=tag)] == ids
    result = tagged.busy(*day("08:00", "15:00"), tag=tag)
    assert result == [day(*pair) for pair in busy]


@pytest.mark.parametrize("arguments, expected", [
    ({}, False),
    ({"tentative": False}, False),
    ({"tentative": True}, True),
])
def test_add_stores_tentative(calendar, arguments, expected):
    calendar.add(START, END, **arguments)
    assert calendar.get(1)["tentative"] is expected
    assert calendar.entries()[0]["tentative"] is expected
    assert calendar.remove(1)["tentative"] is expected


def test_tentative_is_the_last_argument_of_add_and_change(calendar):
    calendar.add(START, END, "", [], True)
    assert calendar.get(1)["tentative"] is True
    result = calendar.change(1, None, None, None, None, False)
    assert result["tentative"] is False


@pytest.mark.parametrize("before, changes, expected", [
    (False, {}, False),
    (True, {}, True),
    (True, {"tentative": None}, True),
    (True, {"title": "new"}, True),
    (False, {"tentative": True}, True),
    (True, {"tentative": False}, False),
])
def test_change_keeps_or_replaces_tentative(calendar, before, changes,
                                            expected):
    calendar.add(START, END, tentative=before)
    assert calendar.change(1, **changes)["tentative"] is expected
    assert calendar.get(1)["tentative"] is expected


NOT_BOOLS = [0, 1, "", "True", 1.0, [], 10**5000, nested_list()]
NOT_BOOL_IDS = ["zero", "one", "empty", "string", "float", "list", "huge int",
                "deep list"]


@pytest.mark.parametrize("value", NOT_BOOLS, ids=NOT_BOOL_IDS)
def test_bad_tentative_is_a_bad_value_and_changes_nothing(meeting, value):
    before = meeting.entries()
    with pytest.raises(spans.BadValue):
        meeting.add(START, END, tentative=value)
    with pytest.raises(spans.BadValue):
        meeting.change(1, title="new", tentative=value)
    assert meeting.entries() == before
    assert meeting.add(START, END) == 2


def test_add_does_not_accept_none_as_tentative(calendar):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, tentative=None)
    assert calendar.entries() == []


def test_tentative_is_checked_before_times_are_compared(meeting):
    with pytest.raises(spans.BadValue):
        meeting.add(END, START, tentative=1)
    with pytest.raises(spans.BadValue):
        meeting.change(1, END, START, tentative=1)


@pytest.mark.parametrize("entries, busy, free", [
    ([("10:00", "11:00", True)], [], [("09:00", "12:00")]),
    ([("10:00", "11:00", True), ("10:00", "11:00", False)],
     [("10:00", "11:00")], [("09:00", "10:00"), ("11:00", "12:00")]),
    ([("09:00", "12:00", True), ("10:00", "11:00", False)],
     [("10:00", "11:00")], [("09:00", "10:00"), ("11:00", "12:00")]),
    ([("09:00", "10:00", False), ("10:00", "11:00", True),
      ("11:00", "12:00", False)],
     [("09:00", "10:00"), ("11:00", "12:00")], [("10:00", "11:00")]),
])
def test_tentative_entries_can_be_left_out(calendar, entries, busy, free):
    for start, end, tentative in entries:
        calendar.add(*day(start, end), tags=["work"], tentative=tentative)
    window = day("09:00", "12:00")
    expected = [day(*pair) for pair in busy]
    assert calendar.busy(*window, tentative=False) == expected
    assert calendar.busy(*window, tag="work", tentative=False) == expected
    assert calendar.free(*window, tentative=False) == [
        day(*pair) for pair in free]
    assert len(calendar.entries("work")) == len(entries)


def test_changing_tentative_changes_what_is_busy(meeting):
    window = day("09:00", "10:00")
    meeting.change(1, tentative=True)
    assert meeting.busy(*window, tentative=False) == []
    meeting.change(1, tentative=False)
    assert meeting.busy(*window, tentative=False) == [window]


@pytest.mark.parametrize("arguments", [{}, {"tentative": True}])
def test_tentative_entries_count_as_busy(calendar, arguments):
    calendar.add(*day("09:00", "10:00"), tags=["work"], tentative=True)
    window = day("08:00", "11:00")
    hour = [day("09:00", "10:00")]
    assert calendar.busy(*window, **arguments) == hour
    assert calendar.busy(*window, tag="work", **arguments) == hour
    assert calendar.free(*window, **arguments) == [
        day("08:00", "09:00"), day("10:00", "11:00")]


def test_tentative_is_the_last_argument_of_busy_and_free(calendar):
    calendar.add(*day("09:00", "10:00"), tentative=True)
    window = day("09:00", "10:00")
    assert calendar.busy(*window, None, False) == []
    assert calendar.free(*window, 1, False) == [window]
    assert calendar.busy(*window, None, True) == [window]
    assert calendar.free(*window, 1, True) == []


@pytest.mark.parametrize("value", [None, *NOT_BOOLS],
                         ids=["none", *NOT_BOOL_IDS])
@pytest.mark.parametrize("method", ["busy", "free"])
def test_busy_and_free_refuse_bad_tentative(calendar, method, value):
    for start, end in [(START, END), (END, START)]:
        with pytest.raises(spans.BadValue):
            getattr(calendar, method)(start, end, tentative=value)
    with pytest.raises(spans.BadTime):
        getattr(calendar, method)("bad", END, tentative=value)


CHANGING_CALLS = {
    "add": [(START, END), (END, START), ("x", None), (), (1, 2, 3, 4, 5, 6)],
    "change": [(1,), (1, START, END), (99,), ("x",), (1, END, START), ()],
    "remove": [(1,), (99,), ("x",), (), (1, 2)],
    "repeat": [(1, 7, 3), (99, 1, 1), ("x", 0, 0), (1, 10**9, 1), ()],
    "undo": [(), (1,)],
    "clear": [("2024-05-02 00:00", "2024-05-03 00:00"), ("x", None), ()],
    "set_hours": [(1, "09:00", "17:00"), (0, "x", None), ()],
    "clear_hours": [(1,), ("x",), ()],
    "rename_tag": [("job", "work"), ("x", None), ()],
}
OTHER_METHODS = {"get", "entries", "busy", "free", "conflicts", "hours",
                 "lock", "unlock", "locked", "totals", "to_text", "tags"}


def test_every_public_method_is_known_to_change_or_not():
    # A new method must be listed above; if it is able to change the contents,
    # it belongs in CHANGING_CALLS and needs the _changes_contents decorator
    # (undo is only refused while locked, as it is not a step itself).
    public = {name for name in dir(spans.Calendar) if not name.startswith("_")}
    assert public == set(CHANGING_CALLS) | OTHER_METHODS


def test_lock_and_unlock_always_work(calendar):
    assert calendar.locked() is False
    assert calendar.unlock() is None
    assert calendar.locked() is False
    for _ in range(2):
        assert calendar.lock() is None
        assert calendar.locked() is True
    assert calendar.unlock() is None
    assert calendar.locked() is False


@pytest.mark.parametrize("method, arguments", [
    (method, arguments)
    for method, calls in CHANGING_CALLS.items() for arguments in calls
])
def test_locked_calendar_refuses_every_change(meeting, method, arguments):
    before = meeting.entries()
    meeting.lock()
    with pytest.raises(spans.Locked):
        getattr(meeting, method)(*arguments)
    assert meeting.entries() == before
    meeting.unlock()
    assert meeting.add(START, END) == 2


@pytest.mark.parametrize("method", CHANGING_CALLS)
def test_locked_comes_before_unknown_keywords(calendar, method):
    calendar.lock()
    with pytest.raises(spans.Locked):
        getattr(calendar, method)(self=1, unknown=2)


def test_locked_empty_calendar_example(calendar):
    calendar.lock()
    with pytest.raises(spans.Locked):
        calendar.remove("x")
    assert calendar.entries() == []
    assert issubclass(spans.Locked, spans.SpansError)


def test_reading_works_while_locked(meeting):
    window = day("08:00", "12:00")

    def read():
        return (meeting.get(1), meeting.entries(), meeting.busy(*window),
                meeting.free(*window), meeting.conflicts())

    before = read()
    meeting.lock()
    assert read() == before
    with pytest.raises(spans.NotFound):
        meeting.get(99)


def test_lock_of_one_calendar_leaves_others_unlocked(calendar):
    calendar.lock()
    assert spans.Calendar().add(START, END) == 1


def test_undo_of_new_calendar_returns_false(calendar):
    assert calendar.undo() is False
    assert calendar.entries() == []


def test_undo_takes_back_one_step_after_another(calendar):
    states = [calendar.entries()]
    for method, arguments in (
        (calendar.add, (*day("09:00", "10:00"), "a", ["x"])),
        (calendar.add, (*day("11:00", "12:00"), "", [], True)),
        (calendar.change, (1, *day("13:00", "14:00"), "b", [], True)),
        (calendar.remove, (2,)),
        (calendar.remove, (1,)),
    ):
        method(*arguments)
        states.append(calendar.entries())
    for expected in reversed(states[:-1]):
        assert calendar.undo() is True
        assert calendar.entries() == expected
    assert calendar.undo() is False
    assert calendar.undo() is False


def test_undone_id_is_not_given_again(calendar):
    calendar.add(START, END)
    calendar.undo()
    assert calendar.add(START, END) == 2


def test_history_has_no_limit(calendar):
    for _ in range(2000):
        calendar.add(START, END)
    assert all(calendar.undo() for _ in range(2000))
    assert calendar.entries() == []
    assert calendar.undo() is False


def only_the_first_add_is_left_to_undo(meeting):
    assert meeting.undo() is True
    assert meeting.entries() == []
    assert meeting.undo() is False


@pytest.mark.parametrize("arguments", [
    (1,),
    (1, None, None, "meeting"),
    (1, *day("09:00", "10:00")),
])
def test_call_that_leaves_contents_equal_is_no_step(meeting, arguments):
    meeting.change(*arguments)
    only_the_first_add_is_left_to_undo(meeting)


@pytest.mark.parametrize("method, arguments, error", [
    ("add", (END, START), spans.BadSpan),
    ("change", (1, "bad"), spans.BadTime),
    ("remove", (99,), spans.NotFound),
])
def test_call_that_raised_is_no_step(meeting, method, arguments, error):
    with pytest.raises(error):
        getattr(meeting, method)(*arguments)
    only_the_first_add_is_left_to_undo(meeting)


def test_lock_and_unlock_are_no_steps(meeting):
    meeting.lock()
    with pytest.raises(spans.Locked):
        meeting.undo()
    assert meeting.locked() is True
    meeting.unlock()
    only_the_first_add_is_left_to_undo(meeting)
    assert meeting.locked() is False


class ReplacingCalendar(spans.Calendar):
    """A calendar with a further method that changes much in one call."""

    @spans._changes_contents
    def replace_all(self):
        self.remove(1)
        self.add(START, END)
        self.add(START, END)


def test_one_call_is_one_step_however_much_it_changes():
    calendar = ReplacingCalendar()
    calendar.add(START, END, "old")
    before = calendar.entries()
    calendar.replace_all()
    assert calendar.undo() is True
    assert calendar.entries() == before
    only_the_first_add_is_left_to_undo(calendar)


def test_repeat_example(calendar):
    calendar.add(START, END)
    assert calendar.repeat(1, 7, 3) == [2, 3, 4]
    assert [(entry["id"], entry["start"], entry["end"])
            for entry in calendar.entries()] == [
        (1, START, END),
        (2, "2024-05-09 09:30", "2024-05-09 10:00"),
        (3, "2024-05-16 09:30", "2024-05-16 10:00"),
        (4, "2024-05-23 09:30", "2024-05-23 10:00"),
    ]


def test_repeat_copies_all_but_id_and_date(calendar):
    calendar.add("2024-02-28 23:00", "2024-03-01 01:00", "trip", ["a", "b"],
                 True)
    original = calendar.get(1)
    assert calendar.repeat(id=1, days=1, count=1) == [2]
    assert calendar.get(2) == {
        **original, "id": 2,
        "start": "2024-02-29 23:00", "end": "2024-03-02 01:00"}
    assert calendar.get(1) == original


def test_repeated_entries_have_no_link(meeting):
    meeting.repeat(1, 1, 2)
    second = meeting.get(3)
    meeting.change(1, title="new")
    meeting.remove(2)
    assert meeting.get(3) == second
    meeting.change(3, title="other")
    assert meeting.get(1)["title"] == "new"


def test_repeat_gives_ids_never_given_before(meeting):
    meeting.add(START, END)
    meeting.remove(2)
    assert meeting.repeat(1, 1, 2) == [3, 4]
    assert meeting.add(START, END) == 5


def test_repeat_is_one_step(meeting):
    meeting.repeat(1, 1, 3)
    assert meeting.undo() is True
    assert [entry["id"] for entry in meeting.entries()] == [1]
    only_the_first_add_is_left_to_undo(meeting)


@pytest.mark.parametrize("days, count", [(1, 2), (2, 1)])
def test_repeat_up_to_the_end_of_2099(calendar, days, count):
    calendar.add("2099-12-29 00:00", "2099-12-29 23:59")
    calendar.repeat(1, days, count)
    assert calendar.entries()[-1]["end"] == "2099-12-31 23:59"


@pytest.mark.parametrize("days, count", [
    (1, 3), (3, 1), (2, 2), (10**5000, 1), (1, 10**5000),
], ids=["count", "days", "both", "huge days", "huge count"])
@pytest.mark.parametrize("start, end", [
    ("2099-12-29 00:00", "2099-12-29 23:59"),
    ("2099-12-01 00:00", "2099-12-29 00:00"),
], ids=["short", "only end too late"])
def test_repeat_past_2099_changes_nothing(calendar, start, end, days, count):
    calendar.add(start, end)
    before = calendar.entries()
    with pytest.raises(spans.BadTime):
        calendar.repeat(1, days, count)
    assert calendar.entries() == before
    assert calendar.add(start, end) == 2


@pytest.mark.parametrize("value", [
    None, True, 0, -1, -10**5000, 1.0, "1", nested_list(),
], ids=["none", "true", "zero", "negative", "huge negative", "float",
        "string", "deep list"])
@pytest.mark.parametrize("name", ["days", "count"])
def test_bad_days_or_count_is_a_bad_value(meeting, name, value):
    before = meeting.entries()
    with pytest.raises(spans.BadValue):
        meeting.repeat(1, **{"days": 1, "count": 1, name: value})
    assert meeting.entries() == before
    assert meeting.add(START, END) == 2


@pytest.mark.parametrize("number, error", [
    (2, spans.NotFound), (10**5000, spans.NotFound), (True, spans.BadValue),
], ids=["unknown", "huge", "bool"])
def test_repeat_checks_the_id_first(meeting, number, error):
    with pytest.raises(error):
        meeting.repeat(number, 0, 0)


@pytest.mark.parametrize("entries, expected", [
    ([], []),
    ([("09:00", "10:00")], []),
    ([("09:00", "10:00"), ("10:00", "11:00")], []),
    ([("09:00", "11:00"), ("10:00", "12:00"), ("11:00", "13:00")],
     [[1, 2], [2, 3]]),
    ([("09:00", "10:01"), ("10:00", "11:00")], [[1, 2]]),
    ([("09:00", "10:00"), ("09:00", "10:00")], [[1, 2]]),
    ([("10:00", "11:00"), ("09:00", "12:00")], [[1, 2]]),
    ([("12:00", "14:00"), ("09:00", "17:00"), ("13:00", "15:00")],
     [[1, 2], [1, 3], [2, 3]]),
    ([("09:00", "17:00"), ("10:00", "11:00"), ("12:00", "13:00")],
     [[1, 2], [1, 3]]),
])
def test_conflicts(calendar, entries, expected):
    for entry in entries:
        calendar.add(*day(*entry))
    assert calendar.conflicts() == expected


def test_tentative_entries_conflict_like_others(calendar):
    calendar.add(START, END, tentative=True)
    calendar.add(START, END, tentative=True)
    calendar.add(START, END)
    assert calendar.conflicts() == [[1, 2], [1, 3], [2, 3]]


def test_conflicts_across_days(calendar):
    calendar.add("2024-05-02 23:00", "2024-05-03 01:00")
    calendar.add("2024-05-03 00:00", "2024-05-03 02:00")
    assert calendar.conflicts() == [[1, 2]]


def test_conflicts_follow_changes(calendar):
    calendar.add(START, END)
    calendar.add(START, END)
    calendar.remove(2)
    assert calendar.conflicts() == []
    calendar.undo()
    assert calendar.conflicts() == [[1, 2]]


# 2024-05-02 is a Thursday, weekday 4.


def test_hours_are_set_replaced_listed_and_cleared(calendar):
    assert calendar.hours() == []
    assert calendar.set_hours(7, "00:00", "24:00") is None
    calendar.set_hours(1, "23:59", "24:00")
    calendar.set_hours(1, "09:00", "17:00")
    assert calendar.hours() == [[1, "09:00", "17:00"], [7, "00:00", "24:00"]]
    calendar.hours()[0].clear()
    assert calendar.hours()[0] == [1, "09:00", "17:00"]
    assert calendar.clear_hours(1) is None
    assert calendar.clear_hours(1) is None
    assert calendar.hours() == [[7, "00:00", "24:00"]]


@pytest.mark.parametrize("value", [
    None, 900, "", "9:00", "09:00 ", "09:00\n", "09.00", "09:60", "24:01",
    "25:00", "\uff10\uff19:00", nested_list(),
])
@pytest.mark.parametrize("position", [1, 2])
def test_bad_clock_time_is_refused(calendar, value, position):
    arguments = [1, "09:00", "17:00"]
    arguments[position] = value
    with pytest.raises(spans.BadTime):
        calendar.set_hours(*arguments)
    assert calendar.hours() == []


def test_start_of_hours_cannot_be_24_00(calendar):
    with pytest.raises(spans.BadTime):
        calendar.set_hours(1, "24:00", "24:00")


@pytest.mark.parametrize("start, end", [
    ("09:00", "09:00"), ("17:00", "09:00"),
])
def test_hours_need_start_before_end(calendar, start, end):
    with pytest.raises(spans.BadSpan):
        calendar.set_hours(1, start, end)
    assert calendar.hours() == []


@pytest.mark.parametrize("weekday", [
    None, True, 0, 8, -10**5000, 10**5000, 1.0, "1", nested_list(),
], ids=["none", "true", "zero", "eight", "huge negative", "huge", "float",
        "string", "deep list"])
def test_bad_weekday_is_a_bad_value(calendar, weekday):
    with pytest.raises(spans.BadValue):
        calendar.set_hours(weekday, "09:00", "17:00")
    with pytest.raises(spans.BadValue):
        calendar.clear_hours(weekday)
    assert calendar.hours() == []


def test_hours_are_undone_like_entries(calendar):
    calendar.set_hours(1, "09:00", "17:00")
    calendar.set_hours(1, "10:00", "17:00")
    calendar.set_hours(1, "10:00", "17:00")  # no change, so no step
    calendar.clear_hours(2)  # no change, so no step
    calendar.add(START, END)
    calendar.clear_hours(1)
    assert calendar.undo() is True
    assert calendar.hours() == [[1, "10:00", "17:00"]]
    assert calendar.undo() is True
    assert calendar.entries() == []
    assert calendar.undo() is True
    assert calendar.hours() == [[1, "09:00", "17:00"]]
    assert calendar.undo() is True
    assert calendar.hours() == []
    assert calendar.undo() is False


def test_free_is_only_inside_working_hours(calendar):
    calendar.set_hours(4, "09:00", "17:00")
    calendar.add(*day("12:00", "13:00"))
    window = ("2024-05-01 00:00", "2024-05-04 00:00")
    assert calendar.free(*window) == [
        day("09:00", "12:00"), day("13:00", "17:00")]
    assert calendar.free(*window, 181) == [day("13:00", "17:00")]
    assert calendar.busy(*window) == [day("12:00", "13:00")]
    assert calendar.free(*day("10:00", "18:00"), 181) == [
        day("13:00", "17:00")]
    assert calendar.free(*day("17:00", "18:00")) == []
    calendar.clear_hours(4)
    assert len(calendar.free(*window)) == 2


def test_free_stays_one_stretch_across_midnight(calendar):
    calendar.set_hours(4, "22:00", "24:00")
    calendar.set_hours(5, "00:00", "02:00")
    window = ("2024-05-01 00:00", "2024-05-05 00:00")
    stretch = [["2024-05-02 22:00", "2024-05-03 02:00"]]
    assert calendar.free(*window, 240) == stretch
    assert calendar.free(*window, 241) == []


def test_free_with_hours_at_the_limits_of_the_years(calendar):
    for weekday in range(1, 8):
        calendar.set_hours(weekday, "00:00", "24:00")
    window = ["2000-01-01 00:00", "2099-12-31 23:59"]
    assert calendar.free(*window) == [window]


def times_by_id(calendar):
    """Return id -> (start, end) as times of day."""
    return {entry["id"]: (entry["start"][-5:], entry["end"][-5:])
            for entry in calendar.entries()}


def test_clear_example(calendar):
    calendar.add(*day("09:00", "12:00"))
    assert calendar.clear(*day("10:00", "11:00")) == [1]
    assert times_by_id(calendar) == {
        1: ("09:00", "10:00"), 2: ("11:00", "12:00")}


@pytest.mark.parametrize("start, end, left", [
    ("10:00", "11:00", None),
    ("09:00", "12:00", None),
    ("09:00", "10:30", ("10:30", "11:00")),
    ("10:30", "12:00", ("10:00", "10:30")),
    ("10:00", "10:30", ("10:30", "11:00")),
    ("10:30", "11:00", ("10:00", "10:30")),
])
def test_clear_removes_or_shortens(calendar, start, end, left):
    calendar.add(*day("10:00", "11:00"))
    assert calendar.clear(*day(start, end)) == [1]
    assert times_by_id(calendar) == ({} if left is None else {1: left})
    # No id was taken for a new entry.
    assert calendar.add(START, END) == 2


@pytest.mark.parametrize("start, end", [("08:00", "10:00"),
                                        ("11:00", "12:00")])
def test_clear_leaves_touching_entries(calendar, start, end):
    calendar.add(*day("10:00", "11:00"))
    assert calendar.clear(*day(start, end)) == []
    assert times_by_id(calendar) == {1: ("10:00", "11:00")}


def test_clear_of_empty_calendar(calendar):
    assert calendar.clear(START, END) == []
    assert calendar.undo() is False


def test_clear_gives_new_ids_in_order_of_the_split_ids(calendar):
    calendar.add(*day("09:00", "13:00"), "late", ["b", "a"], True)
    calendar.add(*day("08:00", "14:00"), "early")
    assert calendar.clear(*day("10:00", "11:00")) == [1, 2]
    assert times_by_id(calendar) == {
        1: ("09:00", "10:00"), 2: ("08:00", "10:00"),
        3: ("11:00", "13:00"), 4: ("11:00", "14:00")}
    assert calendar.get(3) == {
        **calendar.get(1), "id": 3, "start": day("11:00", "13:00")[0],
        "end": day("11:00", "13:00")[1]}
    assert calendar.get(3)["tentative"] is True
    assert calendar.get(4)["title"] == "early"


def test_clear_with_tag_touches_only_those_entries(calendar):
    calendar.add(*day("09:00", "12:00"), "", ["work"])
    calendar.add(*day("09:00", "12:00"), "", ["home"])
    calendar.add(*day("10:00", "11:00"), "", ["work"], True)
    assert calendar.clear(*day("10:00", "11:00"), " WORK ") == [1, 3]
    assert times_by_id(calendar) == {
        1: ("09:00", "10:00"), 2: ("09:00", "12:00"),
        4: ("11:00", "12:00")}


def test_clear_is_one_step(calendar):
    calendar.add(*day("09:00", "12:00"))
    calendar.add(*day("10:00", "11:00"))
    before = calendar.entries()
    calendar.clear(*day("10:00", "11:00"))
    assert calendar.undo() is True
    assert calendar.entries() == before
    assert calendar.add(START, END) == 4


@pytest.mark.parametrize("arguments, error", [
    (("bad", END), spans.BadTime),
    ((START, "bad"), spans.BadTime),
    ((END, START), spans.BadSpan),
    ((START, START), spans.BadSpan),
    ((START, END, "no tag"), spans.BadName),
    ((END, START, 5), spans.BadName),
])
def test_clear_refuses_bad_arguments(meeting, arguments, error):
    before = meeting.entries()
    with pytest.raises(error):
        meeting.clear(*arguments)
    assert meeting.entries() == before
