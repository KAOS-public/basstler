import pytest

import spans

START = "2024-05-02 09:30"
END = "2024-05-02 10:00"


@pytest.fixture
def calendar():
    return spans.Calendar()


def untitled(id, start=START, end=END):
    return {
        "id": id,
        "start": start,
        "end": end,
        "title": "",
        "tags": [],
        "tentative": False,
    }


def test_new_calendar_is_empty(calendar):
    assert calendar.entries() == []


def test_add_returns_counting_ids_and_stores_entries(calendar):
    assert calendar.add(START, END) == 1
    assert calendar.add(START, END) == 2
    assert calendar.entries() == [
        untitled(1),
        untitled(2),
    ]


def test_calendars_are_independent(calendar):
    calendar.add(START, END)
    other = spans.Calendar()
    assert other.entries() == []
    assert other.add(START, END) == 1


def test_entries_are_sorted_by_start_then_end_then_id(calendar):
    calendar.add("2024-05-03 09:00", "2024-05-03 10:00")
    calendar.add("2024-05-02 09:00", "2024-05-02 11:00")
    calendar.add("2024-05-02 09:00", "2024-05-02 10:00")
    calendar.add("2024-05-02 09:00", "2024-05-02 10:00")
    assert [entry["id"] for entry in calendar.entries()] == [3, 4, 2, 1]


def test_changing_returned_entries_does_not_change_calendar(calendar):
    calendar.add(START, END)
    calendar.entries()[0]["start"] = "changed"
    calendar.entries().clear()
    assert calendar.entries() == [untitled(1)]


@pytest.mark.parametrize(
    "start, end",
    [
        ("2000-01-01 00:00", "2099-12-31 23:59"),
        ("2024-02-29 00:00", "2024-02-29 00:01"),
        ("2024-12-31 23:59", "2025-01-01 00:00"),
    ],
)
def test_accepts_limit_times(calendar, start, end):
    calendar.add(start, end)
    assert calendar.entries() == [untitled(1, start, end)]


@pytest.mark.parametrize(
    "value",
    [
        None,
        20240502,
        b"2024-05-02 09:30",
        "",
        "2024-05-02",
        "2024-5-2 9:30",
        "2024-05-02T09:30",
        "2024-05-02  09:30",
        "2024-05-02 09:30:00",
        " 2024-05-02 09:30",
        "2024-05-02 09:30\n",
        "\u0662\u0660\u0662\u0664-05-02 09:30",
        "20\u0662\u0664-05-02 09:30",
        "1999-12-31 23:59",
        "2100-01-01 00:00",
        "2023-02-29 09:00",
        "2024-04-31 09:00",
        "2024-13-01 09:00",
        "2024-00-01 09:00",
        "2024-05-00 09:00",
        "2024-05-02 24:00",
        "2024-05-02 09:60",
    ],
)
@pytest.mark.parametrize("position", [0, 1])
def test_bad_time(calendar, value, position):
    arguments = [START, END]
    arguments[position] = value
    with pytest.raises(spans.BadTime):
        calendar.add(*arguments)
    assert calendar.entries() == []


@pytest.mark.parametrize("start, end", [(START, START), (END, START)])
def test_bad_span(calendar, start, end):
    with pytest.raises(spans.BadSpan):
        calendar.add(start, end)
    assert calendar.entries() == []


def test_bad_time_wins_over_bad_span(calendar):
    with pytest.raises(spans.BadTime):
        calendar.add(END, "nonsense")


def test_rejected_add_uses_no_id(calendar):
    with pytest.raises(spans.BadSpan):
        calendar.add(END, START)
    assert calendar.add(START, END) == 1


@pytest.mark.parametrize(
    "error",
    [spans.BadValue, spans.BadTime, spans.BadSpan, spans.NotFound, spans.BadName, spans.Locked],
)
def test_error_classes(error):
    assert error.__bases__ == (spans.SpansError,)
    assert spans.SpansError.__bases__ == (Exception,)


def at(clock):
    return f"2024-05-02 {clock}"


def pairs(*clocks):
    return [[at(start), at(end)] for start, end in clocks]


def test_busy_example(calendar):
    calendar.add(at("09:00"), at("10:00"))
    calendar.add(at("10:00"), at("11:00"))
    calendar.add(at("13:00"), at("15:00"))
    assert calendar.busy(at("09:30"), at("14:00")) == pairs(
        ("09:30", "11:00"), ("13:00", "14:00")
    )


@pytest.mark.parametrize(
    "entries, expected",
    [
        ([], []),
        ([("07:00", "08:00"), ("18:00", "19:00")], []),
        ([("08:00", "09:00"), ("17:00", "18:00")], []),
        ([("08:00", "18:00")], [("09:00", "17:00")]),
        ([("09:00", "17:00")], [("09:00", "17:00")]),
        ([("10:00", "12:00"), ("11:00", "13:00")], [("10:00", "13:00")]),
        ([("10:00", "15:00"), ("11:00", "12:00")], [("10:00", "15:00")]),
        ([("10:00", "11:00"), ("10:00", "11:00")], [("10:00", "11:00")]),
        (
            [("10:00", "11:00"), ("11:01", "12:00")],
            [("10:00", "11:00"), ("11:01", "12:00")],
        ),
        (
            [("14:00", "15:00"), ("10:00", "11:00")],
            [("10:00", "11:00"), ("14:00", "15:00")],
        ),
    ],
)
def test_busy_joins_and_cuts(calendar, entries, expected):
    for start, end in entries:
        calendar.add(at(start), at(end))
    assert calendar.busy(at("09:00"), at("17:00")) == pairs(*expected)


def test_busy_across_days(calendar):
    calendar.add("2024-05-01 23:00", "2024-05-02 01:00")
    assert calendar.busy("2024-05-01 00:00", "2024-05-03 00:00") == [
        ["2024-05-01 23:00", "2024-05-02 01:00"]
    ]


@pytest.mark.parametrize(
    "start, end, error",
    [
        ("nonsense", END, spans.BadTime),
        (START, None, spans.BadTime),
        (END, "nonsense", spans.BadTime),
        (START, START, spans.BadSpan),
        (END, START, spans.BadSpan),
    ],
)
def test_busy_rejects_bad_arguments(calendar, start, end, error):
    with pytest.raises(error):
        calendar.busy(start, end)


class Unprintable:
    def __repr__(self):
        raise RuntimeError("no repr")


@pytest.mark.parametrize(
    "value",
    [True, 2.0, 10**5000, [10**5000], Unprintable()],
    ids=["bool", "float", "huge int", "list of huge int", "unprintable"],
)
@pytest.mark.parametrize("method", ["add", "busy", "free"])
def test_any_wrong_type_is_bad_time(calendar, method, value):
    with pytest.raises(spans.BadTime):
        getattr(calendar, method)(value, END)
    with pytest.raises(spans.BadTime):
        getattr(calendar, method)(START, value)


@pytest.mark.parametrize("method", ["add", "busy", "free"])
def test_first_argument_in_signature_order_is_reported(calendar, method):
    with pytest.raises(spans.BadTime, match="first"):
        getattr(calendar, method)(end="second", start="first")


@pytest.mark.parametrize(
    "start, end, error",
    [(START, "nonsense", spans.BadTime), (END, START, spans.BadSpan)],
)
def test_failed_add_changes_nothing(calendar, start, end, error):
    calendar.add(START, END)
    before = calendar.entries()
    with pytest.raises(error):
        calendar.add(start, end)
    assert calendar.entries() == before
    assert calendar.add(START, END) == 2


@pytest.mark.parametrize("method", ["get", "remove"])
def test_get_and_remove_return_the_entry(calendar, method):
    calendar.add(START, END)
    assert getattr(calendar, method)(1) == untitled(1)


def test_get_keeps_the_entry(calendar):
    calendar.add(START, END)
    calendar.get(1)["start"] = "changed"
    assert calendar.get(1) == untitled(1)


def test_remove_deletes_only_that_entry(calendar):
    for _ in range(3):
        calendar.add(START, END)
    calendar.remove(2)
    assert [entry["id"] for entry in calendar.entries()] == [1, 3]
    assert calendar.get(3)["id"] == 3


def test_removed_entry_is_not_busy(calendar):
    calendar.add(START, END)
    calendar.remove(1)
    assert calendar.busy(START, END) == []


def test_removed_id_is_never_given_again(calendar):
    calendar.add(START, END)
    calendar.add(START, END)
    calendar.remove(2)
    assert calendar.add(START, END) == 3
    calendar.remove(1)
    calendar.remove(3)
    assert calendar.add(START, END) == 4


@pytest.mark.parametrize(
    "value",
    [0, -1, 2, 3, 10**5000],
    ids=["zero", "negative", "removed", "never given", "huge"],
)
@pytest.mark.parametrize("method", ["get", "remove"])
def test_unknown_id_is_not_found(calendar, method, value):
    calendar.add(START, END)
    calendar.add(START, END)
    calendar.remove(2)
    before = calendar.entries()
    with pytest.raises(spans.NotFound):
        getattr(calendar, method)(value)
    assert calendar.entries() == before
    assert calendar.add(START, END) == 3


@pytest.mark.parametrize(
    "value",
    [True, False, 1.0, "1", None, [1], Unprintable()],
    ids=["true", "false", "float", "text", "none", "list", "unprintable"],
)
@pytest.mark.parametrize("method", ["get", "remove"])
def test_id_of_wrong_type_is_bad_value(calendar, method, value):
    calendar.add(START, END)
    with pytest.raises(spans.BadValue):
        getattr(calendar, method)(value)
    assert calendar.entries() == [untitled(1)]


@pytest.mark.parametrize(
    "title", ["", "Lunch", "  padded \n", "\u00e9\U0001f600\0", "x" * 10000]
)
def test_title_is_kept_exactly(calendar, title):
    calendar.add(START, END, title)
    assert calendar.get(1)["title"] == title
    assert calendar.entries()[0]["title"] == title
    assert calendar.remove(1)["title"] == title


@pytest.mark.parametrize(
    "title",
    [None, 1, b"text", ["text"], Unprintable(), 10**5000],
    ids=["none", "int", "bytes", "list", "unprintable", "huge int"],
)
def test_add_rejects_title_that_is_not_a_string(calendar, title):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, title=title)
    assert calendar.entries() == []
    assert calendar.add(START, END) == 1


@pytest.mark.parametrize(
    "start, end, error",
    [("nonsense", END, spans.BadTime), (END, START, spans.BadValue)],
)
def test_add_error_order_with_bad_title(calendar, start, end, error):
    with pytest.raises(error):
        calendar.add(start, end, 5)


@pytest.fixture
def filled(calendar):
    calendar.add(at("09:00"), at("10:00"), "old")
    return calendar


def entry(start, end, title, tags=()):
    return {
        "id": 1,
        "start": at(start),
        "end": at(end),
        "title": title,
        "tags": list(tags),
        "tentative": False,
    }


@pytest.mark.parametrize(
    "changes, expected",
    [
        ({}, ("09:00", "10:00", "old")),
        ({"start": at("08:00")}, ("08:00", "10:00", "old")),
        ({"end": at("11:00")}, ("09:00", "11:00", "old")),
        ({"title": "new"}, ("09:00", "10:00", "new")),
        ({"title": ""}, ("09:00", "10:00", "")),
        ({"start": at("10:00"), "end": at("11:00")}, ("10:00", "11:00", "old")),
        (
            {"start": at("07:00"), "end": at("08:00"), "title": "new"},
            ("07:00", "08:00", "new"),
        ),
    ],
)
def test_change(filled, changes, expected):
    assert filled.change(1, **changes) == entry(*expected)
    assert filled.entries() == [entry(*expected)]


def test_change_takes_positional_arguments(filled):
    changed = filled.change(1, at("11:00"), at("12:00"), "new")
    assert changed == entry("11:00", "12:00", "new")


def test_changed_entry_is_used_by_busy_and_sorting(filled):
    filled.add(at("11:00"), at("12:00"))
    filled.change(1, at("13:00"), at("14:00"))
    assert [item["id"] for item in filled.entries()] == [2, 1]
    assert filled.busy(at("08:00"), at("18:00")) == pairs(
        ("11:00", "12:00"), ("13:00", "14:00")
    )


@pytest.mark.parametrize(
    "arguments, error",
    [
        ((True, "nonsense"), spans.BadValue),
        ((2, "nonsense"), spans.BadTime),
        ((1, at("08:00"), "nonsense"), spans.BadTime),
        ((1, 5), spans.BadTime),
        ((1, None, None, 5), spans.BadValue),
        ((2, None, None, 5), spans.BadValue),
        ((1, at("12:00"), at("11:00"), 5), spans.BadValue),
        ((2, at("12:00"), at("11:00")), spans.BadSpan),
        ((1, at("11:00"), at("11:00")), spans.BadSpan),
        ((1, at("10:00")), spans.BadSpan),
        ((1, at("10:30"), None, "new"), spans.BadSpan),
        ((1, None, at("09:00")), spans.BadSpan),
        ((2, at("10:00")), spans.NotFound),
        ((10**5000,), spans.NotFound),
    ],
)
def test_rejected_change_changes_nothing(filled, arguments, error):
    with pytest.raises(error):
        filled.change(*arguments)
    assert filled.entries() == [entry("09:00", "10:00", "old")]
    assert filled.add(START, END) == 2


def test_removed_entry_cannot_be_changed(filled):
    filled.remove(1)
    with pytest.raises(spans.NotFound):
        filled.change(1, title="new")
    assert filled.entries() == []


@pytest.mark.parametrize(
    "minutes, expected",
    [
        (15, [("08:45", "09:00"), ("10:00", "12:00")]),
        (30, [("10:00", "12:00")]),
    ],
)
def test_free_example(calendar, minutes, expected):
    calendar.add(at("09:00"), at("10:00"))
    assert calendar.free(at("08:45"), at("12:00"), minutes) == pairs(*expected)


@pytest.mark.parametrize(
    "entries, expected",
    [
        ([], [("09:00", "17:00")]),
        ([("07:00", "08:00"), ("18:00", "19:00")], [("09:00", "17:00")]),
        ([("08:00", "09:00"), ("17:00", "18:00")], [("09:00", "17:00")]),
        ([("08:00", "18:00")], []),
        ([("09:00", "17:00")], []),
        ([("08:00", "10:00"), ("16:00", "18:00")], [("10:00", "16:00")]),
        (
            [("12:00", "13:00"), ("10:00", "11:00"), ("10:30", "11:00")],
            [("09:00", "10:00"), ("11:00", "12:00"), ("13:00", "17:00")],
        ),
        (
            [("10:00", "11:00"), ("11:00", "12:00")],
            [("09:00", "10:00"), ("12:00", "17:00")],
        ),
    ],
)
def test_free_between_entries(calendar, entries, expected):
    for start, end in entries:
        calendar.add(at(start), at(end))
    assert calendar.free(at("09:00"), at("17:00")) == pairs(*expected)


def test_free_defaults_to_one_minute(calendar):
    calendar.add(at("09:01"), at("10:00"))
    assert calendar.free(at("09:00"), at("10:00")) == pairs(("09:00", "09:01"))


@pytest.mark.parametrize(
    "minutes, expected",
    [(60, [("09:00", "10:00")]), (61, []), (10**5000, [])],
    ids=["exact", "too short", "huge"],
)
def test_free_empty_calendar_and_length_limit(calendar, minutes, expected):
    assert calendar.free(at("09:00"), at("10:00"), minutes) == pairs(*expected)


def test_free_across_days(calendar):
    calendar.add("2024-05-01 23:00", "2024-05-02 01:00")
    assert calendar.free("2024-05-01 00:00", "2024-05-03 00:00", 1380) == [
        ["2024-05-01 00:00", "2024-05-01 23:00"],
        ["2024-05-02 01:00", "2024-05-03 00:00"],
    ]


@pytest.mark.parametrize(
    "minutes",
    [0, -1, -(10**5000), True, 2.0, "1", None, Unprintable()],
    ids=["zero", "negative", "huge", "bool", "float", "text", "none", "unprintable"],
)
def test_free_rejects_bad_minutes(calendar, minutes):
    with pytest.raises(spans.BadValue):
        calendar.free(START, END, minutes)


@pytest.mark.parametrize(
    "arguments, error",
    [
        (("nonsense", END, 0), spans.BadTime),
        ((START, "nonsense", 0), spans.BadTime),
        ((END, START, 0), spans.BadValue),
        ((END, START), spans.BadSpan),
        ((START, START), spans.BadSpan),
    ],
)
def test_free_error_order(calendar, arguments, error):
    with pytest.raises(error):
        calendar.free(*arguments)


def test_entries_order_is_kept_after_changes(calendar):
    for _ in range(11):
        calendar.add(at("09:00"), at("10:00"))
    calendar.change(2, start=at("08:00"))
    calendar.change(1, end=at("11:00"))
    calendar.change(3, title="z")
    assert [item["id"] for item in calendar.entries()] == [2, *range(3, 12), 1]


def spoil(result):
    """Change a returned list or dict and everything changeable inside it."""
    items = result.values() if isinstance(result, dict) else result
    for item in list(items):
        if isinstance(item, (list, dict)):
            spoil(item)
    result.clear()


@pytest.mark.parametrize(
    "call",
    [
        lambda calendar: calendar.entries(),
        lambda calendar: calendar.get(1),
        lambda calendar: calendar.change(1),
        lambda calendar: calendar.busy(at("08:00"), at("12:00")),
        lambda calendar: calendar.free(at("08:00"), at("12:00")),
    ],
    ids=["entries", "get", "change", "busy", "free"],
)
def test_returned_results_belong_to_the_caller(filled, call):
    expected = call(filled)
    spoil(call(filled))
    assert call(filled) == expected
    assert filled.entries() == [entry("09:00", "10:00", "old")]


def test_removed_dict_belongs_to_the_caller(filled):
    spoil(filled.remove(1))
    assert filled.entries() == []


def test_tags_example(calendar):
    calendar.add(START, END, tags=[" Work", "work", "Home"])
    assert calendar.get(1)["tags"] == ["home", "work"]


@pytest.mark.parametrize(
    "tag, cleaned",
    [
        ("a", "a"),
        ("-", "-"),
        ("AZaz09-", "azaz09-"),
        ("x" * 20, "x" * 20),
        ("   " + "X" * 20 + "   ", "x" * 20),
    ],
)
def test_accepted_names(calendar, tag, cleaned):
    calendar.add(START, END, "", (tag,))
    assert calendar.get(1)["tags"] == [cleaned]
    assert [item["id"] for item in calendar.entries(tag)] == [1]


BAD_NAMES = [
    "",
    "   ",
    "x" * 21,
    "a b",
    "a_b",
    "work\n",
    "\twork",
    "\u00a0work",
    "\u00e9",
    "\u212a",
    "\u0662",
    b"work",
    5,
    10**5000,
    ["work"],
    Unprintable(),
]


def name_id(value):
    """Name a test case without printing values that cannot be printed."""
    return None if isinstance(value, str) else type(value).__name__


@pytest.mark.parametrize("name", BAD_NAMES + [None], ids=name_id)
def test_bad_tag_in_list_changes_nothing(filled, name):
    with pytest.raises(spans.BadName):
        filled.add(START, END, tags=["ok", name])
    with pytest.raises(spans.BadName):
        filled.change(1, title="new", tags=[name])
    assert filled.entries() == [entry("09:00", "10:00", "old")]
    assert filled.add(START, END) == 2


@pytest.mark.parametrize("name", BAD_NAMES, ids=name_id)
def test_bad_tag_to_look_for(calendar, name):
    with pytest.raises(spans.BadName):
        calendar.entries(name)
    with pytest.raises(spans.BadName):
        calendar.busy(START, END, name)


@pytest.mark.parametrize(
    "tags",
    ["work", {"work"}, {"work": 1}, iter(["work"]), 5],
    ids=["text", "set", "dict", "iterator", "int"],
)
def test_tags_that_are_no_list_or_tuple(filled, tags):
    with pytest.raises(spans.BadValue):
        filled.add(START, END, tags=tags)
    with pytest.raises(spans.BadValue):
        filled.change(1, tags=tags)
    assert filled.entries() == [entry("09:00", "10:00", "old")]


def test_add_rejects_none_as_tags(calendar):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, tags=None)


@pytest.mark.parametrize(
    "tags, expected",
    [
        (None, ["a", "b"]),
        ([], []),
        ((), []),
        (["C", "c "], ["c"]),
    ],
)
def test_change_tags(calendar, tags, expected):
    calendar.add(START, END, tags=["a", "b"])
    assert calendar.change(1, None, None, None, tags)["tags"] == expected
    assert calendar.get(1)["tags"] == expected


def test_tags_belong_to_the_calendar(calendar):
    tags = ["a"]
    calendar.add(START, END, tags=tags)
    tags.append("b")
    spoil(calendar.get(1))
    assert calendar.get(1)["tags"] == ["a"]
    assert calendar.remove(1)["tags"] == ["a"]


def test_entries_and_busy_by_tag(calendar):
    calendar.add(at("11:00"), at("12:00"), tags=["work"])
    calendar.add(at("09:00"), at("10:00"), tags=["work", "home"])
    calendar.add(at("10:00"), at("11:00"), tags=["home"])
    calendar.add(at("13:00"), at("14:00"))
    assert [item["id"] for item in calendar.entries(tag=" WORK ")] == [2, 1]
    assert calendar.busy(at("08:00"), at("18:00"), "Work") == pairs(
        ("09:00", "10:00"), ("11:00", "12:00")
    )
    assert calendar.busy(at("08:00"), at("18:00")) == pairs(
        ("09:00", "12:00"), ("13:00", "14:00")
    )
    assert calendar.entries("unused") == []
    assert calendar.busy(at("08:00"), at("18:00"), "unused") == []


@pytest.mark.parametrize(
    "method, arguments, error",
    [
        ("add", ("nonsense", END, "", [""]), spans.BadTime),
        ("add", (START, END, 5, [""]), spans.BadValue),
        ("add", (END, START, "", [""]), spans.BadName),
        ("change", (True, None, None, None, [""]), spans.BadValue),
        ("change", (2, None, None, 5, [""]), spans.BadValue),
        ("change", (2, END, START, None, [""]), spans.BadName),
        ("busy", (START, "nonsense", ""), spans.BadTime),
        ("busy", (END, START, ""), spans.BadName),
    ],
)
def test_error_order_with_tags(calendar, method, arguments, error):
    with pytest.raises(error):
        getattr(calendar, method)(*arguments)


@pytest.mark.parametrize("tentative", [True, False])
def test_every_returned_dict_says_whether_tentative(calendar, tentative):
    calendar.add(START, END, tentative=tentative)
    expected = {**untitled(1), "tentative": tentative}
    assert calendar.get(1) == expected
    assert calendar.entries() == [expected]
    assert calendar.change(1) == expected
    assert calendar.remove(1) == expected


def test_add_takes_tentative_as_last_positional_argument(calendar):
    calendar.add(START, END, "", [], True)
    assert calendar.get(1)["tentative"] is True


@pytest.mark.parametrize("first", [True, False])
def test_change_tentative(calendar, first):
    calendar.add(START, END, tentative=first)
    assert calendar.change(1, title="new")["tentative"] is first
    assert calendar.change(1, tentative=None)["tentative"] is first
    changed = calendar.change(1, None, None, None, None, not first)
    assert changed["tentative"] is (not first)
    assert calendar.get(1) == changed


def add_partly_tentative(calendar):
    calendar.add(at("09:00"), at("11:00"), tags=["work"], tentative=True)
    calendar.add(at("10:00"), at("12:00"), tags=["work"])
    calendar.add(at("13:00"), at("14:00"), tentative=True)
    return at("08:00"), at("15:00")


@pytest.mark.parametrize("options", [{}, {"tentative": True}])
def test_tentative_entries_make_time_busy(calendar, options):
    window = add_partly_tentative(calendar)
    assert calendar.busy(*window, **options) == pairs(
        ("09:00", "12:00"), ("13:00", "14:00")
    )
    assert calendar.busy(*window, "work", **options) == pairs(("09:00", "12:00"))
    assert calendar.free(*window, **options) == pairs(
        ("08:00", "09:00"), ("12:00", "13:00"), ("14:00", "15:00")
    )


def test_tentative_entries_can_be_ignored(calendar):
    window = add_partly_tentative(calendar)
    assert calendar.busy(*window, tentative=False) == pairs(("10:00", "12:00"))
    assert calendar.busy(*window, "work", False) == pairs(("10:00", "12:00"))
    assert calendar.free(*window, 1, False) == pairs(
        ("08:00", "10:00"), ("12:00", "15:00")
    )


def test_single_tentative_entry_example(calendar):
    calendar.add(at("09:00"), at("10:00"), tentative=True)
    window = at("00:00"), at("23:59")
    assert calendar.busy(*window) == pairs(("09:00", "10:00"))
    assert calendar.busy(*window, tentative=False) == []


def test_tentative_entries_count_within_working_hours(calendar):
    calendar.set_hours(4, "09:00", "12:00")  # 2024-05-02 is a Thursday
    calendar.add(at("10:00"), at("11:00"), tentative=True)
    window = at("08:00"), at("13:00")
    assert calendar.free(*window) == pairs(("09:00", "10:00"), ("11:00", "12:00"))
    assert calendar.free(*window, tentative=False) == pairs(("09:00", "12:00"))


def test_changing_tentative_changes_time_without_tentative(filled):
    window = at("09:00"), at("10:00")
    filled.change(1, tentative=True)
    assert filled.busy(*window, tentative=False) == []
    assert filled.free(*window, tentative=False) == pairs(("09:00", "10:00"))
    filled.change(1, tentative=False)
    assert filled.busy(*window, tentative=False) == pairs(("09:00", "10:00"))
    assert filled.free(*window, tentative=False) == []


NOT_FLAGS = [0, 1, 1.0, "True", [], 10**5000, Unprintable()]


@pytest.mark.parametrize("value", NOT_FLAGS + [None], ids=name_id)
def test_add_rejects_tentative_that_is_no_flag(calendar, value):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, tentative=value)
    assert calendar.entries() == []
    assert calendar.add(START, END) == 1


@pytest.mark.parametrize("value", NOT_FLAGS, ids=name_id)
def test_change_rejects_tentative_that_is_no_flag(filled, value):
    with pytest.raises(spans.BadValue):
        filled.change(1, title="new", tentative=value)
    assert filled.entries() == [entry("09:00", "10:00", "old")]


@pytest.mark.parametrize(
    "method, arguments, error",
    [
        ("add", ("nonsense", END, "", [], 5), spans.BadTime),
        ("add", (START, END, "", [""], 5), spans.BadName),
        ("add", (END, START, "", [], 5), spans.BadValue),
        ("change", (2, None, None, None, [""], 5), spans.BadName),
        ("change", (2, END, START, None, None, 5), spans.BadValue),
        ("change", (2, None, None, None, None, 5), spans.BadValue),
    ],
)
def test_error_order_with_tentative(calendar, method, arguments, error):
    with pytest.raises(error):
        getattr(calendar, method)(*arguments)


@pytest.mark.parametrize("value", NOT_FLAGS + [None], ids=name_id)
@pytest.mark.parametrize("method", ["busy", "free"])
def test_busy_and_free_reject_tentative_that_is_no_flag(filled, method, value):
    with pytest.raises(spans.BadValue):
        getattr(filled, method)(START, END, tentative=value)


@pytest.mark.parametrize(
    "method, arguments, error",
    [
        ("busy", ("nonsense", END, None, 5), spans.BadTime),
        ("busy", (START, END, "", 5), spans.BadName),
        ("busy", (END, START, None, 5), spans.BadValue),
        ("free", ("nonsense", END, 1, 5), spans.BadTime),
        ("free", (END, START, 1, 5), spans.BadValue),
    ],
)
def test_error_order_of_busy_and_free(calendar, method, arguments, error):
    with pytest.raises(error):
        getattr(calendar, method)(*arguments)


def test_new_calendar_is_unlocked(calendar):
    assert calendar.locked() is False


def test_lock_and_unlock_work_in_any_state(calendar):
    for method, state in [("unlock", False), ("lock", True), ("unlock", False)]:
        for _ in range(2):
            assert getattr(calendar, method)() is None
            assert calendar.locked() is state


def test_locked_empty_calendar_example(calendar):
    calendar.lock()
    with pytest.raises(spans.Locked):
        calendar.remove("x")
    assert calendar.entries() == []


@pytest.mark.parametrize(
    "method, args, kwargs",
    [
        ("add", (START, END), {}),
        ("add", ("nonsense", END, 5, [""], 5), {}),
        ("add", (), {}),
        ("add", (), {"unknown": 1}),
        ("change", (1,), {}),
        ("change", (1,), {"title": "new"}),
        ("change", (True, "nonsense"), {}),
        ("change", (2,), {}),
        ("remove", (1,), {}),
        ("remove", (2,), {}),
        ("remove", (1, 2), {}),
        ("remove", (), {"self": 1}),
        ("repeat", (1, 7, 3), {}),
        ("repeat", (), {}),
    ],
)
def test_locked_calendar_refuses_changes(filled, method, args, kwargs):
    filled.lock()
    with pytest.raises(spans.Locked):
        getattr(filled, method)(*args, **kwargs)
    assert filled.entries() == [entry("09:00", "10:00", "old")]
    filled.unlock()
    assert filled.add(START, END) == 2


def test_locked_calendar_can_be_read(filled):
    filled.lock()
    window = at("09:00"), at("11:00")
    assert filled.get(1) == entry("09:00", "10:00", "old")
    assert filled.entries() == [entry("09:00", "10:00", "old")]
    assert filled.busy(*window) == pairs(("09:00", "10:00"))
    assert filled.free(*window) == pairs(("10:00", "11:00"))


def test_lock_holds_for_one_calendar_only(calendar):
    calendar.lock()
    assert spans.Calendar().add(START, END) == 1


def test_unmarked_new_method_is_refused_when_locked():
    @spans._lockable
    class Extended(spans.Calendar):
        def clear(self):
            self._entries.clear()

    calendar = Extended()
    calendar.lock()
    with pytest.raises(spans.Locked):
        calendar.clear()


def test_undo_takes_back_one_change_at_a_time(calendar):
    calendar.add(at("09:00"), at("10:00"), "old", ["a"])
    first = calendar.entries()
    calendar.change(1, at("11:00"), at("12:00"), "new", ["b"], True)
    second = calendar.entries()
    calendar.remove(1)
    for expected in [second, first, []]:
        assert calendar.undo() is True
        assert calendar.entries() == expected
    assert calendar.undo() is False
    assert calendar.undo() is False


def test_undo_on_new_calendar(calendar):
    assert calendar.undo() is False


def test_undo_has_no_limit(calendar):
    for _ in range(2000):
        calendar.add(START, END)
    assert all(calendar.undo() for _ in range(2000))
    assert calendar.entries() == []
    assert calendar.undo() is False


def test_undone_ids_are_not_given_again(calendar):
    calendar.add(START, END)
    calendar.undo()
    assert calendar.add(START, END) == 2
    assert calendar.undo() is True
    assert calendar.undo() is False


@pytest.mark.parametrize(
    "method, arguments",
    [
        ("change", (1,)),
        ("change", (1, at("09:00"), at("10:00"), "old", [], False)),
        ("get", (1,)),
        ("entries", ()),
        ("lock", ()),
        ("unlock", ()),
    ],
)
def test_calls_that_change_no_contents_are_no_step(filled, method, arguments):
    getattr(filled, method)(*arguments)
    filled.unlock()
    assert filled.undo() is True
    assert filled.entries() == []
    assert filled.undo() is False


@pytest.mark.parametrize(
    "method, arguments, error",
    [
        ("add", (END, START), spans.BadSpan),
        ("change", (1, at("12:00")), spans.BadSpan),
        ("remove", (2,), spans.NotFound),
    ],
)
def test_raising_calls_are_no_step(filled, method, arguments, error):
    with pytest.raises(error):
        getattr(filled, method)(*arguments)
    assert filled.undo() is True
    assert filled.entries() == []
    assert filled.undo() is False


def test_undo_of_locked_calendar_is_refused(filled):
    filled.lock()
    with pytest.raises(spans.Locked):
        filled.undo()
    with pytest.raises(spans.Locked):
        filled.undo("extra")
    assert filled.locked() is True
    assert filled.entries() == [entry("09:00", "10:00", "old")]
    filled.unlock()
    assert filled.undo() is True
    assert filled.locked() is False


@spans._lockable
class Bulk(spans.Calendar):
    """A calendar with methods as they might be added later."""

    def replace_all(self, count):
        for item in self.entries():
            self.remove(item["id"])
        for _ in range(count):
            self.add(START, END)

    def fail(self):
        self.remove(99)


def test_later_method_is_one_step_however_much_it_changes():
    calendar = Bulk()
    calendar.replace_all(2)
    before = calendar.entries()
    calendar.replace_all(3)
    assert calendar.undo() is True
    assert calendar.entries() == before
    assert calendar.undo() is True
    assert calendar.entries() == []
    assert calendar.undo() is False


def test_recording_goes_on_after_a_later_method_raised():
    calendar = Bulk()
    with pytest.raises(spans.NotFound):
        calendar.fail()
    calendar.add(START, END)
    assert calendar.undo() is True
    assert calendar.undo() is False


def test_repeat_example(calendar):
    calendar.add(START, END)
    assert calendar.repeat(1, 7, 3) == [2, 3, 4]
    assert calendar.entries() == [
        untitled(1),
        untitled(2, "2024-05-09 09:30", "2024-05-09 10:00"),
        untitled(3, "2024-05-16 09:30", "2024-05-16 10:00"),
        untitled(4, "2024-05-23 09:30", "2024-05-23 10:00"),
    ]


def test_repeat_copies_everything_but_id_and_date(calendar):
    calendar.add("2024-02-28 23:00", "2024-03-01 01:00", "trip", ["a"], True)
    original = calendar.get(1)
    calendar.repeat(1, 366, 1)
    assert calendar.get(2) == {
        **original,
        "id": 2,
        "start": "2025-02-28 23:00",
        "end": "2025-03-02 01:00",
    }
    assert calendar.get(1) == original


def test_repeated_entries_are_not_linked(calendar):
    calendar.add(START, END)
    calendar.repeat(1, 1, 2)
    calendar.change(1, title="first")
    calendar.remove(2)
    assert calendar.get(3)["title"] == ""


def test_repeat_is_one_step_and_ids_are_not_reused(calendar):
    calendar.add(START, END)
    calendar.repeat(1, 1, 3)
    assert calendar.undo() is True
    assert calendar.entries() == [untitled(1)]
    assert calendar.add(START, END) == 5


@pytest.mark.parametrize("days, count", [(1, 30), (30, 1), (5, 6)])
def test_repeat_up_to_the_end_of_2099(calendar, days, count):
    calendar.add("2099-12-01 00:00", "2099-12-01 23:59")
    last = calendar.repeat(1, days, count)[-1]
    assert calendar.get(last)["end"] == "2099-12-31 23:59"


@pytest.mark.parametrize(
    "arguments, error",
    [
        ((True, 0, 0), spans.BadValue),
        ((2, 0, 1), spans.BadValue),
        ((2, 1, 0), spans.BadValue),
        ((1, -1, 1), spans.BadValue),
        ((1, 2.0, 1), spans.BadValue),
        ((1, 1, True), spans.BadValue),
        ((1, None, 1), spans.BadValue),
        ((2, 10**5000, 1), spans.NotFound),
        ((1, 1, 31), spans.BadTime),
        ((1, 31, 1), spans.BadTime),
        ((1, 16, 2), spans.BadTime),
        ((1, 10**5000, 1), spans.BadTime),
        ((1, 1, 10**5000), spans.BadTime),
    ],
)
def test_rejected_repeat_changes_nothing(calendar, arguments, error):
    calendar.add("2099-12-01 00:00", "2099-12-01 23:59")
    before = calendar.entries()
    with pytest.raises(error):
        calendar.repeat(*arguments)
    assert calendar.entries() == before
    assert calendar.add(START, END) == 2


def test_repeat_is_refused_when_end_alone_passes_2099(calendar):
    calendar.add("2099-12-30 23:00", "2099-12-31 01:00")
    with pytest.raises(spans.BadTime):
        calendar.repeat(1, 1, 1)


def add_at(calendar, start, end, **more):
    return calendar.add(f"2024-05-02 {start}", f"2024-05-02 {end}", **more)


def test_conflicts_example(calendar):
    add_at(calendar, "09:00", "11:00")
    add_at(calendar, "10:00", "12:00")
    add_at(calendar, "11:00", "13:00")
    assert calendar.conflicts() == [[1, 2], [2, 3]]


@pytest.mark.parametrize(
    "spans_of_day, expected",
    [
        ([], []),
        ([("09:00", "10:00")], []),
        ([("09:00", "10:00"), ("10:00", "11:00")], []),
        ([("10:00", "11:00"), ("09:00", "10:00")], []),
        ([("09:00", "10:01"), ("10:00", "11:00")], [[1, 2]]),
        ([("09:00", "10:00"), ("09:00", "10:00")], [[1, 2]]),
        ([("10:00", "11:00"), ("09:00", "12:00")], [[1, 2]]),
        ([("13:00", "15:00"), ("09:00", "10:00"), ("14:00", "16:00")], [[1, 3]]),
        ([("12:00", "13:00"), ("11:00", "14:00"), ("10:00", "15:00")],
         [[1, 2], [1, 3], [2, 3]]),
    ],
)
def test_conflicts(calendar, spans_of_day, expected):
    for start, end in spans_of_day:
        add_at(calendar, start, end)
    assert calendar.conflicts() == expected


def test_conflicts_include_tentative_entries(calendar):
    add_at(calendar, "09:00", "11:00", tentative=True)
    add_at(calendar, "10:00", "12:00", tentative=True)
    add_at(calendar, "10:30", "11:30")
    assert calendar.conflicts() == [[1, 2], [1, 3], [2, 3]]


def test_conflicts_across_days(calendar):
    calendar.add("2024-05-02 23:00", "2024-05-04 01:00")
    calendar.add("2024-05-03 09:00", "2024-05-03 10:00")
    assert calendar.conflicts() == [[1, 2]]


def test_conflicts_follow_changes_and_can_be_read_when_locked(calendar):
    add_at(calendar, "09:00", "11:00")
    add_at(calendar, "10:00", "12:00")
    calendar.change(2, start="2024-05-02 11:00")
    assert calendar.conflicts() == []
    calendar.undo()
    calendar.lock()
    calendar.conflicts().clear()
    assert calendar.conflicts() == [[1, 2]]
    calendar.unlock()
    calendar.remove(1)
    assert calendar.conflicts() == []


def test_conflicts_is_no_step(calendar):
    add_at(calendar, "09:00", "11:00")
    calendar.conflicts()
    assert calendar.undo()
    assert calendar.entries() == []


# 2024-05-02 is a Thursday, weekday 4.


def test_set_replace_and_clear_hours(calendar):
    assert calendar.hours() == []
    assert calendar.set_hours(7, "00:00", "24:00") is None
    calendar.set_hours(1, "08:00", "12:00")
    calendar.set_hours(1, "09:00", "17:00")
    assert calendar.hours() == [[1, "09:00", "17:00"], [7, "00:00", "24:00"]]
    assert calendar.clear_hours(1) is None
    assert calendar.clear_hours(1) is None
    assert calendar.hours() == [[7, "00:00", "24:00"]]


def test_returned_hours_belong_to_the_caller(calendar):
    calendar.set_hours(1, "23:59", "24:00")
    calendar.hours()[0].clear()
    assert calendar.hours() == [[1, "23:59", "24:00"]]


@pytest.mark.parametrize("weekday", [0, 8, -1, True, 2.0, "1", None, 10**5000],
                         ids=name_id)
@pytest.mark.parametrize(
    "method, rest", [("set_hours", ("x", "x")), ("clear_hours", ())]
)
def test_bad_weekday(calendar, method, rest, weekday):
    with pytest.raises(spans.BadValue):
        getattr(calendar, method)(weekday, *rest)
    assert calendar.hours() == []


@pytest.mark.parametrize(
    "value",
    ["9:00", "24:01", "25:00", "12:60", " 09:00", "09:00\n", "", None, 900],
)
@pytest.mark.parametrize("position", [0, 1])
def test_bad_clock(calendar, value, position):
    clocks = ["09:00", "17:00"]
    clocks[position] = value
    with pytest.raises(spans.BadTime):
        calendar.set_hours(1, *clocks)
    assert calendar.hours() == []


@pytest.mark.parametrize(
    "start, end, error",
    [
        ("24:00", "24:00", spans.BadTime),
        ("24:00", "09:00", spans.BadTime),
        ("10:00", "bad", spans.BadTime),
        ("10:00", "10:00", spans.BadSpan),
        ("10:00", "09:00", spans.BadSpan),
    ],
)
def test_bad_hours(calendar, start, end, error):
    with pytest.raises(error):
        calendar.set_hours(1, start, end)
    assert calendar.hours() == []


def test_hours_can_be_undone(calendar):
    calendar.set_hours(1, "09:00", "17:00")
    calendar.set_hours(1, "09:00", "17:00")  # no change, so no step
    calendar.clear_hours(2)
    calendar.set_hours(1, "10:00", "11:00")
    calendar.clear_hours(1)
    for expected in [[[1, "10:00", "11:00"]], [[1, "09:00", "17:00"]], []]:
        assert calendar.undo()
        assert calendar.hours() == expected
    assert calendar.undo() is False


def test_locked_calendar_keeps_hours(calendar):
    calendar.set_hours(1, "09:00", "17:00")
    calendar.lock()
    with pytest.raises(spans.Locked):
        calendar.set_hours()
    with pytest.raises(spans.Locked):
        calendar.clear_hours(1)
    assert calendar.hours() == [[1, "09:00", "17:00"]]


def test_free_is_cut_to_hours_before_length_is_compared(calendar):
    calendar.set_hours(4, "09:00", "17:00")
    add_at(calendar, "10:00", "16:30")
    window = at("00:00"), at("23:59")
    assert calendar.free(*window) == pairs(("09:00", "10:00"), ("16:30", "17:00"))
    assert calendar.free(*window, 31) == pairs(("09:00", "10:00"))
    assert calendar.busy(*window) == pairs(("10:00", "16:30"))


def test_free_is_cut_to_the_asked_window(calendar):
    calendar.set_hours(4, "09:00", "17:00")
    assert calendar.free(at("10:00"), at("11:00")) == pairs(("10:00", "11:00"))
    assert calendar.free(at("17:00"), at("18:00")) == []


def test_days_without_hours_are_not_free(calendar):
    calendar.set_hours(1, "09:00", "17:00")
    assert calendar.free(at("00:00"), at("23:59")) == []
    calendar.clear_hours(1)
    assert calendar.free(at("09:00"), at("10:00")) == pairs(("09:00", "10:00"))


def test_free_stays_one_stretch_across_midnight(calendar):
    calendar.set_hours(4, "22:00", "24:00")
    calendar.set_hours(5, "00:00", "02:00")
    assert calendar.free("2024-05-01 00:00", "2024-05-05 00:00", 240) == [
        ["2024-05-02 22:00", "2024-05-03 02:00"]
    ]


def test_free_at_the_last_day(calendar):
    calendar.set_hours(4, "00:00", "24:00")  # 2099-12-31 is a Thursday
    window = "2099-12-31 00:00", "2099-12-31 23:59"
    assert calendar.free(*window) == [list(window)]


def times(calendar):
    """Return (id, start clock, end clock) of each entry, in order."""
    return [
        (item["id"], item["start"][11:], item["end"][11:])
        for item in calendar.entries()
    ]


def test_clear_example(calendar):
    add_at(calendar, "09:00", "12:00")
    assert calendar.clear(at("10:00"), at("11:00")) == [1]
    assert times(calendar) == [(1, "09:00", "10:00"), (2, "11:00", "12:00")]


@pytest.mark.parametrize(
    "window, left",
    [
        (("09:00", "12:00"), []),
        (("08:00", "13:00"), []),
        (("08:00", "10:00"), [(1, "10:00", "12:00")]),
        (("09:00", "10:00"), [(1, "10:00", "12:00")]),
        (("11:00", "13:00"), [(1, "09:00", "11:00")]),
        (("11:00", "12:00"), [(1, "09:00", "11:00")]),
    ],
)
def test_clear_removes_or_shortens(calendar, window, left):
    add_at(calendar, "09:00", "12:00")
    assert calendar.clear(*map(at, window)) == [1]
    assert times(calendar) == left
    assert add_at(calendar, "14:00", "15:00") == 2


@pytest.mark.parametrize("window", [("08:00", "09:00"), ("12:00", "13:00")])
def test_clear_leaves_touching_entries(calendar, window):
    add_at(calendar, "09:00", "12:00")
    assert calendar.clear(*map(at, window)) == []
    assert times(calendar) == [(1, "09:00", "12:00")]
    assert calendar.undo() is True
    assert calendar.undo() is False


def test_clear_splits_in_order_of_ids(calendar):
    add_at(calendar, "09:00", "13:00", title="late", tags=["a"])
    add_at(calendar, "08:00", "12:00", title="early", tentative=True)
    original = [calendar.get(1), calendar.get(2)]
    assert calendar.clear(at("10:00"), at("11:00")) == [1, 2]
    for old, new_id in zip(original, [3, 4]):
        new = {**old, "id": new_id, "start": at("11:00")}
        assert calendar.get(new_id) == new
        assert calendar.get(old["id"]) == {**old, "end": at("10:00")}


def test_clear_touches_only_entries_with_the_tag(calendar):
    add_at(calendar, "09:00", "12:00", tags=["work"])
    add_at(calendar, "09:00", "12:00", tags=["home"])
    add_at(calendar, "10:00", "11:00", tags=["work"], tentative=True)
    assert calendar.clear(at("10:00"), at("11:00"), " WORK ") == [1, 3]
    assert times(calendar) == [
        (1, "09:00", "10:00"),
        (2, "09:00", "12:00"),
        (4, "11:00", "12:00"),
    ]


def test_clear_is_one_step_and_ids_are_not_reused(calendar):
    add_at(calendar, "09:00", "12:00")
    add_at(calendar, "10:00", "11:00")
    before = calendar.entries()
    calendar.clear(at("10:00"), at("11:00"))
    assert calendar.undo() is True
    assert calendar.entries() == before
    assert add_at(calendar, "14:00", "15:00") == 4


@pytest.mark.parametrize(
    "arguments, error",
    [
        (("x", END, ""), spans.BadTime),
        ((START, "x", ""), spans.BadTime),
        ((END, START, ""), spans.BadName),
        ((END, START), spans.BadSpan),
        ((START, START), spans.BadSpan),
    ],
)
def test_rejected_clear_changes_nothing(filled, arguments, error):
    before = filled.entries()
    with pytest.raises(error):
        filled.clear(*arguments)
    assert filled.entries() == before


def test_locked_calendar_refuses_clear(filled):
    filled.lock()
    with pytest.raises(spans.Locked):
        filled.clear()
    assert filled.entries() == [entry("09:00", "10:00", "old")]


def test_totals_example(calendar):
    calendar.add(at("09:00"), at("10:00"), tags=["a", "b"])
    calendar.add(at("09:30"), at("11:00"), tags=["a"])
    assert calendar.totals(at("00:00"), at("23:59")) == {"a": 120, "b": 60}


def test_totals_of_empty_calendar(calendar):
    assert calendar.totals(START, END) == {}


def test_totals_count_only_the_part_inside_and_leave_out_zero(calendar):
    calendar.add(at("08:00"), at("10:00"), tags=["before"])
    calendar.add(at("10:30"), at("13:00"), tags=["after"])
    calendar.add(at("08:00"), at("13:00"), tags=["around"])
    calendar.add(at("07:00"), at("09:00"), tags=["touching"])
    calendar.add(at("11:00"), at("12:00"), tags=["touching", "outside"])
    assert calendar.totals(at("09:00"), at("11:00")) == {
        "after": 30,
        "around": 120,
        "before": 60,
    }


def test_totals_add_separate_times_of_a_tag_across_days(calendar):
    calendar.add("2024-05-02 23:00", "2024-05-03 01:00", tags=["a"])
    calendar.add("2024-05-04 09:00", "2024-05-04 09:01", tags=["a"])
    assert calendar.totals("2024-05-01 00:00", "2024-05-05 00:00") == {"a": 121}


def test_totals_include_tentative_entries_and_skip_untagged(calendar):
    calendar.add(at("09:00"), at("10:00"))
    calendar.add(at("09:00"), at("09:15"), tags=["a"], tentative=True)
    assert calendar.totals(at("08:00"), at("18:00")) == {"a": 15}


def test_totals_can_be_read_when_locked_and_are_no_step(calendar):
    calendar.add(START, END, tags=["a"])
    calendar.lock()
    assert calendar.totals(START, END) == {"a": 30}
    calendar.unlock()
    calendar.totals(START, END)
    assert calendar.undo()
    assert calendar.entries() == []


@pytest.mark.parametrize(
    "start, end, error",
    [
        ("x", END, spans.BadTime),
        (END, "x", spans.BadTime),
        (START, START, spans.BadSpan),
        (END, START, spans.BadSpan),
    ],
)
def test_totals_errors(calendar, start, end, error):
    with pytest.raises(error):
        calendar.totals(start, end)


def test_rename_tag_example(calendar):
    calendar.add(START, END, tags=["job", "work"])
    calendar.add(START, END, tags=["job"])
    assert calendar.rename_tag("job", "work") == [1, 2]
    assert calendar.tags() == ["work"]
    assert calendar.get(1)["tags"] == ["work"]
    assert calendar.get(2)["tags"] == ["work"]


def test_tags_are_each_listed_once_in_order(calendar):
    assert calendar.tags() == []
    calendar.add(START, END, tags=["b", "c"])
    calendar.add(START, END, tags=["c", "a"])
    calendar.add(START, END)
    calendar.tags().append("x")
    assert calendar.tags() == ["a", "b", "c"]


def test_rename_tag_cleans_names_and_leaves_other_entries(calendar):
    calendar.add(at("11:00"), at("12:00"), tags=["job", "home"])
    calendar.add(START, END, tags=["other"])
    calendar.add(at("08:00"), at("09:00"), tags=["job"])
    assert calendar.rename_tag(" JOB ", " Work") == [1, 3]
    assert calendar.tags() == ["home", "other", "work"]
    assert calendar.get(2)["tags"] == ["other"]


def test_rename_tag_is_one_step(calendar):
    calendar.add(START, END, tags=["job", "work"])
    calendar.add(START, END, tags=["job"])
    before = calendar.entries()
    calendar.rename_tag("job", "work")
    assert calendar.undo()
    assert calendar.entries() == before


def test_rename_tag_to_itself_changes_nothing_and_is_no_step(calendar):
    calendar.add(START, END, tags=["job"])
    assert calendar.rename_tag("job", " JOB") == [1]
    assert calendar.tags() == ["job"]
    assert calendar.undo()
    assert calendar.entries() == []


@pytest.mark.parametrize(
    "old, new, error",
    [
        ("none", "work", spans.NotFound),
        ("none", "none", spans.NotFound),
        (None, "work", spans.BadName),
        ("job", None, spans.BadName),
        ("none", "a b", spans.BadName),
    ],
)
def test_rename_tag_errors_change_nothing(calendar, old, new, error):
    calendar.add(START, END, tags=["job"])
    with pytest.raises(error):
        calendar.rename_tag(old, new)
    assert calendar.tags() == ["job"]
    assert calendar.undo()
    assert not calendar.undo()


def test_locked_calendar_lists_tags_but_refuses_renaming(calendar):
    calendar.add(START, END, tags=["job"])
    calendar.lock()
    for arguments in [("job", "work"), ("job", "job"), ()]:
        with pytest.raises(spans.Locked):
            calendar.rename_tag(*arguments)
    assert calendar.tags() == ["job"]
