import copy

import pytest

import spans

START = "2024-05-02 09:30"
END = "2024-05-02 10:00"


@pytest.fixture
def calendar():
    return spans.Calendar()


def untitled(id):
    """The dict of a firm entry from START to END without title and tags."""
    return {
        "id": id, "start": START, "end": END, "title": "", "tags": [],
        "tentative": False,
    }


def test_new_calendar_is_empty(calendar):
    assert calendar.entries() == []


def test_add_returns_counting_ids_and_allows_equal_entries(calendar):
    assert [calendar.add(START, END) for _ in range(3)] == [1, 2, 3]
    assert [entry["id"] for entry in calendar.entries()] == [1, 2, 3]


def test_entry_is_listed_as_dict(calendar):
    calendar.add(START, END)
    assert calendar.entries() == [untitled(1)]


def test_entries_are_sorted_by_start_then_end_then_id(calendar):
    calendar.add("2024-05-03 08:00", "2024-05-03 09:00")
    calendar.add(START, "2024-05-02 11:00")
    calendar.add(START, END)
    calendar.add(START, END)
    assert [entry["id"] for entry in calendar.entries()] == [3, 4, 2, 1]


def test_changing_the_result_does_not_change_the_calendar(calendar):
    calendar.add(START, END)
    calendar.entries()[0]["start"] = "changed"
    calendar.entries().clear()
    assert calendar.entries() == [untitled(1)]


def test_calendars_are_independent(calendar):
    calendar.add(START, END)
    other = spans.Calendar()
    assert other.entries() == []
    assert other.add(START, END) == 1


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
    b"2024-05-02 09:30",
    "",
    "2024-05-02",
    "2024-05-02T09:30",
    "2024-5-2 09:30",
    "2024-05-02 9:30",
    "2024-05-02 09:30:00",
    " 2024-05-02 09:30",
    "2024-05-02 09:30\n",
    "\u0662\u0660\u0662\u0664-05-02 09:30",
    "20\u0662\u0664-05-02 09:30",
    "1999-12-31 23:59",
    "2100-01-01 00:00",
    "2023-02-29 09:30",
    "2024-04-31 09:30",
    "2024-13-01 09:30",
    "2024-00-01 09:30",
    "2024-05-00 09:30",
    "2024-05-02 24:00",
    "2024-05-02 09:60",
]


@pytest.mark.parametrize("value", NOT_TIMES)
@pytest.mark.parametrize("position", [0, 1])
def test_not_a_time_is_rejected(calendar, value, position):
    arguments = [START, END]
    arguments[position] = value
    with pytest.raises(spans.BadTime):
        calendar.add(*arguments)
    assert calendar.entries() == []


@pytest.mark.parametrize("start, end", [(START, START), (END, START)])
def test_start_must_be_before_end(calendar, start, end):
    with pytest.raises(spans.BadSpan):
        calendar.add(start, end)
    assert calendar.add(START, END) == 1


@pytest.mark.parametrize(
    "error",
    [
        spans.BadTime, spans.BadSpan, spans.BadValue, spans.BadName, spans.NotFound,
        spans.Locked,
    ],
)
def test_error_classes(error):
    assert error.__bases__ == (spans.SpansError,)
    assert issubclass(spans.SpansError, Exception)


def on_day(time):
    return f"2024-05-02 {time}"


def busy_on_day(calendar, entries, start, end):
    for first, last in entries:
        calendar.add(on_day(first), on_day(last))
    return calendar.busy(on_day(start), on_day(end))


def test_busy_example(calendar):
    entries = [("09:00", "10:00"), ("10:00", "11:00"), ("13:00", "15:00")]
    assert busy_on_day(calendar, entries, "09:30", "14:00") == [
        [on_day("09:30"), on_day("11:00")],
        [on_day("13:00"), on_day("14:00")],
    ]


@pytest.mark.parametrize(
    "entries, expected",
    [
        ([], []),
        ([("08:00", "09:00"), ("12:00", "13:00")], []),
        ([("08:00", "13:00")], [("09:00", "12:00")]),
        ([("10:00", "11:00"), ("10:00", "11:00")], [("10:00", "11:00")]),
        ([("09:30", "11:30"), ("10:00", "10:30")], [("09:30", "11:30")]),
        ([("10:30", "11:30"), ("10:00", "11:00")], [("10:00", "11:30")]),
        (
            [("10:01", "11:00"), ("09:00", "10:00")],
            [("09:00", "10:00"), ("10:01", "11:00")],
        ),
    ],
)
def test_busy_joins_and_cuts(calendar, entries, expected):
    result = busy_on_day(calendar, entries, "09:00", "12:00")
    assert result == [[on_day(a), on_day(b)] for a, b in expected]


def test_busy_joins_across_midnight(calendar):
    calendar.add("2024-05-02 23:00", "2024-05-03 00:00")
    calendar.add("2024-05-03 00:00", "2024-05-03 01:00")
    assert calendar.busy("2024-05-02 00:00", "2024-05-04 00:00") == [
        ["2024-05-02 23:00", "2024-05-03 01:00"]
    ]


@pytest.mark.parametrize(
    "start, end, error",
    [
        (None, END, spans.BadTime),
        (START, "2024-05-02", spans.BadTime),
        (END, "bad", spans.BadTime),
        (START, START, spans.BadSpan),
        (END, START, spans.BadSpan),
    ],
)
def test_busy_rejects_bad_arguments(calendar, start, end, error):
    with pytest.raises(error):
        calendar.busy(start, end)


def nested_list():
    value = []
    for _ in range(100_000):
        value = [value]
    return value


@pytest.mark.parametrize(
    "value",
    [True, 2.0, 10**5000, nested_list()],
    ids=["bool", "float", "huge int", "deeply nested list"],
)
@pytest.mark.parametrize("call", ["add", "busy"])
def test_any_wrong_type_as_time_is_bad_time(calendar, call, value):
    with pytest.raises(spans.BadTime):
        getattr(calendar, call)(value, END)
    assert calendar.entries() == []


@pytest.mark.parametrize("call", ["add", "busy"])
def test_arguments_are_checked_in_signature_order(calendar, call):
    with pytest.raises(spans.BadTime, match="first"):
        getattr(calendar, call)(end="second", start="first")


@pytest.mark.parametrize(
    "start, end", [("bad", END), (START, "bad"), (END, START), (START, START)]
)
def test_failed_add_changes_nothing_and_uses_no_id(calendar, start, end):
    calendar.add(START, END)
    before = calendar.entries()
    with pytest.raises(spans.SpansError):
        calendar.add(start, end)
    assert calendar.entries() == before
    assert calendar.add(START, END) == 2


def test_get_returns_the_entry_as_listed(calendar):
    calendar.add("2024-05-03 08:00", "2024-05-03 09:00")
    calendar.add(START, END)
    assert calendar.get(2) == untitled(2)
    assert calendar.get(id=2) == calendar.entries()[0]


def test_changing_a_got_entry_does_not_change_the_calendar(calendar):
    calendar.add(START, END)
    calendar.get(1)["start"] = "changed"
    assert calendar.get(1) == untitled(1)


def test_remove_deletes_only_that_entry_and_returns_it(calendar):
    calendar.add(START, END)
    calendar.add(START, END)
    assert calendar.remove(id=1) == untitled(1)
    assert calendar.entries() == [untitled(2)]
    assert calendar.get(2)["id"] == 2


def test_removed_entry_is_not_busy(calendar):
    calendar.add(START, END)
    calendar.remove(1)
    assert calendar.busy(START, END) == []


@pytest.mark.parametrize("removed", [1, 2])
def test_removed_id_is_never_given_again(calendar, removed):
    calendar.add(START, END)
    calendar.add(START, END)
    calendar.remove(removed)
    assert calendar.add(START, END) == 3
    assert calendar.get(3)["id"] == 3


@pytest.mark.parametrize(
    "unknown",
    [0, -1, 2, 10**5000],
    ids=["zero", "negative", "never given", "huge"],
)
@pytest.mark.parametrize("call", ["get", "remove"])
def test_unknown_id_is_not_found(calendar, call, unknown):
    calendar.add(START, END)
    before = calendar.entries()
    with pytest.raises(spans.NotFound):
        getattr(calendar, call)(unknown)
    assert calendar.entries() == before
    assert calendar.add(START, END) == 2


@pytest.mark.parametrize("call", ["get", "remove"])
def test_removed_id_is_not_found(calendar, call):
    calendar.add(START, END)
    calendar.remove(1)
    with pytest.raises(spans.NotFound):
        getattr(calendar, call)(1)


@pytest.mark.parametrize(
    "value",
    [True, False, 1.0, "1", None, [1], nested_list()],
    ids=["true", "false", "float", "str", "none", "list", "deeply nested list"],
)
@pytest.mark.parametrize("call", ["get", "remove"])
def test_id_of_wrong_type_is_bad_value(calendar, call, value):
    calendar.add(START, END)
    before = calendar.entries()
    with pytest.raises(spans.BadValue):
        getattr(calendar, call)(value)
    assert calendar.entries() == before


TITLES = ["", "Lunch", "  padded\n", "\u00e9 e\u0301 \U0001f600", "a\0b", "x" * 10_000]


@pytest.mark.parametrize("title", TITLES)
def test_title_is_kept_exactly(calendar, title):
    calendar.add(START, END, title)
    assert calendar.get(1)["title"] == title
    assert calendar.entries()[0]["title"] == title
    assert calendar.remove(1)["title"] == title


def test_titles_do_not_affect_the_order(calendar):
    calendar.add(START, END, title="b")
    calendar.add(START, END, title="a")
    assert [entry["id"] for entry in calendar.entries()] == [1, 2]


NOT_TITLES = [5, True, b"title", ["title"], 10**5000, nested_list()]
NOT_TITLE_IDS = ["int", "bool", "bytes", "list", "huge int", "deeply nested list"]


@pytest.mark.parametrize("title", [None, *NOT_TITLES], ids=["none", *NOT_TITLE_IDS])
def test_add_rejects_a_title_that_is_not_a_string(calendar, title):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, title)
    assert calendar.add(START, END) == 1


@pytest.mark.parametrize(
    "start, end, error",
    [("bad", END, spans.BadTime), (START, "bad", spans.BadTime),
     (END, START, spans.BadValue)],
)
def test_add_checks_title_after_times_and_before_order(calendar, start, end, error):
    with pytest.raises(error):
        calendar.add(start, end, title=None)


def hour(value):
    return on_day(f"{value:02}:00")


@pytest.fixture
def lunch(calendar):
    calendar.add(hour(9), hour(10), "Lunch")
    return calendar


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"start": hour(8)},
        {"end": hour(11)},
        {"title": "Dinner"},
        {"title": "", "tags": []},
        {"start": hour(10), "end": hour(11)},
        {"start": hour(7), "end": hour(8), "title": "Early"},
    ],
)
def test_change_replaces_only_the_given_parts(lunch, changes):
    before = lunch.get(1)
    result = lunch.change(1, **changes)
    assert result == {**before, **changes}
    assert lunch.get(1) == result
    result["title"] = "changed outside"
    assert lunch.get(1) == {**before, **changes}


def test_change_takes_positional_arguments(lunch):
    assert lunch.change(1, hour(11), hour(12), "Tea") == {
        "id": 1, "start": hour(11), "end": hour(12), "title": "Tea",
        "tags": [], "tentative": False,
    }


def test_change_moves_the_entry_in_listing_and_busy(lunch):
    lunch.add(hour(11), hour(12))
    lunch.change(1, hour(13), hour(14))
    assert [entry["id"] for entry in lunch.entries()] == [2, 1]
    assert lunch.busy(hour(9), hour(11)) == []
    assert lunch.add(hour(9), hour(10)) == 3


@pytest.mark.parametrize(
    "arguments, error",
    [
        ({"start": hour(10)}, spans.BadSpan),
        ({"start": hour(11)}, spans.BadSpan),
        ({"end": hour(9)}, spans.BadSpan),
        ({"end": hour(8)}, spans.BadSpan),
        ({"start": hour(12), "end": hour(11)}, spans.BadSpan),
        ({"start": "bad", "title": "new"}, spans.BadTime),
        ({"end": "", "title": "new"}, spans.BadTime),
        ({"start": hour(8), "title": 5}, spans.BadValue),
        ({"start": hour(10), "title": "new"}, spans.BadSpan),
    ],
)
def test_failed_change_changes_nothing(lunch, arguments, error):
    before = lunch.entries()
    with pytest.raises(error):
        lunch.change(1, **arguments)
    assert lunch.entries() == before


@pytest.mark.parametrize("title", NOT_TITLES, ids=NOT_TITLE_IDS)
def test_change_rejects_a_title_that_is_not_a_string(lunch, title):
    with pytest.raises(spans.BadValue):
        lunch.change(1, title=title)
    assert lunch.get(1)["title"] == "Lunch"


FIRST_FAILURES = [
    ({"id": "1", "start": "bad"}, spans.BadValue),
    ({"id": 2, "start": "bad"}, spans.BadTime),
    ({"id": 2, "title": 5}, spans.BadValue),
    ({"id": 2, "start": hour(11), "end": hour(10)}, spans.BadSpan),
    ({"id": 2, "start": hour(11)}, spans.NotFound),
    ({"id": 2}, spans.NotFound),
    ({"title": 5, "end": "bad", "id": 1}, spans.BadTime),
]


@pytest.mark.parametrize("arguments, error", FIRST_FAILURES)
def test_change_reports_the_first_failing_check(lunch, arguments, error):
    with pytest.raises(error):
        lunch.change(**arguments)


def test_removed_entry_cannot_be_changed(lunch):
    lunch.remove(1)
    with pytest.raises(spans.NotFound):
        lunch.change(1, title="back")
    assert lunch.entries() == []


@pytest.mark.parametrize(
    "minutes, expected",
    [
        (30, [("10:00", "12:00")]),
        (15, [("08:45", "09:00"), ("10:00", "12:00")]),
        (16, [("10:00", "12:00")]),
        (120, [("10:00", "12:00")]),
        (121, []),
        (10**5000, []),
    ],
    ids=["30", "15", "16", "exact", "one too long", "huge"],
)
def test_free_example_and_minimum_length(lunch, minutes, expected):
    result = lunch.free(on_day("08:45"), hour(12), minutes)
    assert result == [[on_day(a), on_day(b)] for a, b in expected]


@pytest.mark.parametrize(
    "entries, expected",
    [
        ([], [("09:00", "12:00")]),
        ([("08:00", "09:00"), ("12:00", "13:00")], [("09:00", "12:00")]),
        ([("08:00", "13:00")], []),
        ([("09:00", "12:00")], []),
        ([("08:00", "10:00"), ("11:00", "13:00")], [("10:00", "11:00")]),
        ([("10:00", "10:30"), ("10:30", "11:00")],
         [("09:00", "10:00"), ("11:00", "12:00")]),
        ([("10:00", "11:00"), ("09:30", "11:30")],
         [("09:00", "09:30"), ("11:30", "12:00")]),
        ([("09:01", "11:59")], [("09:00", "09:01"), ("11:59", "12:00")]),
    ],
)
def test_free_is_what_is_not_busy(calendar, entries, expected):
    for first, last in entries:
        calendar.add(on_day(first), on_day(last))
    result = calendar.free(hour(9), hour(12))
    assert result == [[on_day(a), on_day(b)] for a, b in expected]


def test_free_stretches_cross_midnight(calendar):
    start, end = "2024-05-02 23:00", "2024-05-03 01:00"
    assert calendar.free(start, end, 120) == [[start, end]]


def test_free_of_empty_calendar_shorter_than_minutes_is_empty(calendar):
    assert calendar.free(START, END, 31) == []
    assert calendar.free(START, END, 30) == [[START, END]]


@pytest.mark.parametrize(
    "minutes",
    [0, -1, -(10**5000), True, 2.0, "1", None, nested_list()],
    ids=["zero", "negative", "huge negative", "bool", "float", "str", "none", "list"],
)
def test_free_rejects_bad_minutes_before_comparing_times(calendar, minutes):
    with pytest.raises(spans.BadValue):
        calendar.free(END, START, minutes)


@pytest.mark.parametrize(
    "start, end, error",
    [
        ("bad", END, spans.BadTime),
        (START, None, spans.BadTime),
        (START, START, spans.BadSpan),
        (END, START, spans.BadSpan),
    ],
)
def test_free_rejects_bad_times(calendar, start, end, error):
    with pytest.raises(error):
        calendar.free(start, end)


def test_free_checks_times_before_minutes(calendar):
    with pytest.raises(spans.BadTime, match="first"):
        calendar.free(minutes=0, end="second", start="first")
    with pytest.raises(spans.BadTime):
        calendar.free(START, "bad", 0)


@pytest.fixture
def shuffled(calendar):
    """Entries added and then changed so that ids do not follow the times."""
    for first in (15, 9, 13, 11):
        calendar.add(hour(first), hour(first + 1))
    calendar.change(1, hour(7), hour(8))
    return calendar


def test_entries_keep_their_order_after_changes(shuffled):
    shuffled.change(2, hour(14), hour(15))
    assert [entry["id"] for entry in shuffled.entries()] == [1, 4, 3, 2]


@pytest.mark.parametrize("call", ["busy", "free"])
def test_pairs_are_in_order_of_time(shuffled, call):
    pairs = getattr(shuffled, call)(hour(0), hour(23))
    assert len(pairs) > 1
    assert pairs == sorted(pairs)


def spoil(value):
    """Change every list and dict in a result."""
    if isinstance(value, list):
        for item in value:
            spoil(item)
        value.append("spoiled")
    elif isinstance(value, dict):
        for item in value.values():
            spoil(item)
        value["spoiled"] = True


@pytest.mark.parametrize(
    "call, arguments",
    [
        ("entries", ()),
        ("busy", (hour(0), hour(23))),
        ("free", (hour(0), hour(23))),
        ("get", (1,)),
        ("change", (1,)),
    ],
)
def test_results_belong_to_the_caller(shuffled, call, arguments):
    method = getattr(shuffled, call)
    expected = copy.deepcopy(method(*arguments))
    spoil(method(*arguments))
    assert method(*arguments) == expected


def test_removed_dict_belongs_to_the_caller(shuffled):
    before = shuffled.entries()[1:]
    spoil(shuffled.remove(1))
    assert shuffled.entries() == before


def test_tags_example(calendar):
    calendar.add(START, END, tags=[" Work", "work", "Home"])
    assert calendar.get(1)["tags"] == ["home", "work"]
    assert calendar.entries()[0]["tags"] == ["home", "work"]
    assert calendar.remove(1)["tags"] == ["home", "work"]


@pytest.mark.parametrize(
    "tag, cleaned",
    [
        ("a", "a"),
        ("  A-z-09  ", "a-z-09"),
        ("-", "-"),
        ("X" * 20, "x" * 20),
        (" " * 30 + "y" * 20 + " " * 30, "y" * 20),
    ],
)
def test_names_are_cleaned(calendar, tag, cleaned):
    calendar.add(START, END, tags=(tag,))
    assert calendar.get(1)["tags"] == [cleaned]


def test_tags_are_sorted_by_code_points(calendar):
    calendar.add(START, END, tags=["b", "a1", "A", "9", "-", "a-"])
    assert calendar.get(1)["tags"] == ["-", "9", "a", "a-", "a1", "b"]


NOT_NAMES = [
    None, 5, b"work", ["work"], nested_list(), "", "   ", "x" * 21, "a b",
    "a_b", "work\n", "\twork", "\u00a0work", "caf\u00e9", "\u212a", "\u0662",
]


@pytest.mark.parametrize("name", NOT_NAMES)
def test_bad_names_change_nothing(lunch, name):
    before = lunch.entries()
    calls = [
        lambda: lunch.add(START, END, tags=["ok", name]),
        lambda: lunch.change(1, title="new", tags=[name]),
    ]
    if name is not None:  # None means no tag is given
        calls += [lambda: lunch.entries(name), lambda: lunch.busy(START, END, name)]
    for call in calls:
        with pytest.raises(spans.BadName):
            call()
    assert lunch.entries() == before
    assert lunch.add(START, END) == 2


@pytest.mark.parametrize("tags", ["work", b"work", 5, {"work"}, {"work": 1}, iter([])])
def test_tags_that_are_no_list_or_tuple_are_bad_value(lunch, tags):
    with pytest.raises(spans.BadValue):
        lunch.add(START, END, tags=tags)
    with pytest.raises(spans.BadValue):
        lunch.change(1, tags=tags)
    assert lunch.add(START, END) == 2


def test_add_does_not_accept_none_as_tags(calendar):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, tags=None)


def test_change_keeps_or_replaces_tags(calendar):
    calendar.add(START, END, "t", ["a", "b"])
    assert calendar.change(1, title="u")["tags"] == ["a", "b"]
    assert calendar.change(1, tags=None)["tags"] == ["a", "b"]
    assert calendar.change(1, None, None, None, ("C",))["tags"] == ["c"]
    assert calendar.change(1, tags=[])["tags"] == []


def test_changing_passed_or_returned_tags_changes_nothing(calendar):
    tags = ["a"]
    calendar.add(START, END, tags=tags)
    tags.append("b")
    calendar.get(1)["tags"].append("c")
    assert calendar.get(1)["tags"] == ["a"]


@pytest.fixture
def tagged(calendar):
    calendar.add(hour(11), hour(12), tags=["work"])
    calendar.add(hour(9), hour(10), tags=["home", "work"])
    calendar.add(hour(10), hour(11), tags=["home"])
    calendar.add(hour(13), hour(14))
    return calendar


@pytest.mark.parametrize(
    "tag, ids",
    [(None, [2, 3, 1, 4]), (" WORK ", [2, 1]), ("home", [2, 3]), ("none", [])],
)
def test_entries_of_a_tag(tagged, tag, ids):
    assert [entry["id"] for entry in tagged.entries(tag=tag)] == ids


@pytest.mark.parametrize(
    "tag, expected",
    [
        (None, [(9, 12), (13, 14)]),
        ("Work", [(9, 10), (11, 12)]),
        ("home", [(9, 11)]),
        ("none", []),
    ],
)
def test_busy_of_a_tag(tagged, tag, expected):
    result = tagged.busy(hour(0), hour(23), tag)
    assert result == [[hour(a), hour(b)] for a, b in expected]


@pytest.mark.parametrize(
    "call, arguments, error",
    [
        ("add", (END, START, 5, ["_"]), spans.BadValue),
        ("add", (END, START, "", ["_"]), spans.BadName),
        ("add", ("bad", END, "", ["_"]), spans.BadTime),
        ("change", (9, None, None, 5, ["_"]), spans.BadValue),
        ("change", (9, hour(2), hour(1), None, ["_"]), spans.BadName),
        ("busy", (END, START, "_"), spans.BadName),
        ("busy", (START, "bad", "_"), spans.BadTime),
    ],
)
def test_tags_are_checked_in_signature_order(calendar, call, arguments, error):
    with pytest.raises(error):
        getattr(calendar, call)(*arguments)


@pytest.mark.parametrize("tentative", [True, False])
def test_add_stores_tentative_in_every_dict(calendar, tentative):
    calendar.add(START, END, "", (), tentative)
    expected = {**untitled(1), "tentative": tentative}
    assert calendar.get(1) == expected
    assert calendar.entries() == [expected]
    assert calendar.remove(1) == expected


@pytest.mark.parametrize("before", [True, False])
def test_change_keeps_or_replaces_tentative(calendar, before):
    calendar.add(START, END, tentative=before)
    assert calendar.change(1, title="t")["tentative"] is before
    assert calendar.change(1, tentative=None)["tentative"] is before
    after = not before
    assert calendar.change(1, None, None, None, None, after)["tentative"] is after
    assert calendar.get(1)["tentative"] is after


def test_tentative_example(calendar):
    calendar.add(hour(9), hour(10), tentative=True)
    assert calendar.busy(hour(0), hour(23)) == [[hour(9), hour(10)]]
    assert calendar.busy(hour(0), hour(23), tentative=False) == []


def test_tentative_entries_are_ignored_only_on_request(calendar):
    calendar.add(START, END, tags=["a"], tentative=True)
    assert calendar.busy(START, END, "a") == [[START, END]]
    assert calendar.busy(START, END, "a", True) == [[START, END]]
    assert calendar.busy(START, END, "a", False) == []
    assert calendar.free(START, END) == []
    assert calendar.free(START, END, 1, True) == []
    assert calendar.free(START, END, 1, False) == [[START, END]]
    calendar.change(1, tentative=False)
    assert calendar.busy(START, END, "a", False) == [[START, END]]
    assert calendar.free(START, END, tentative=False) == []


def test_firm_and_tentative_entries_join(calendar):
    calendar.add(hour(9), hour(11), tentative=True)
    calendar.add(hour(10), hour(12))
    calendar.add(hour(12), hour(13), tentative=True)
    assert calendar.busy(hour(9), hour(14)) == [[hour(9), hour(13)]]
    assert calendar.free(hour(9), hour(14)) == [[hour(13), hour(14)]]
    assert calendar.busy(hour(9), hour(14), tentative=False) == [[hour(10), hour(12)]]
    assert calendar.free(hour(9), hour(14), tentative=False) == [
        [hour(9), hour(10)],
        [hour(12), hour(14)],
    ]


def test_tentative_entries_block_working_hours(calendar):
    calendar.set_hours(4, "09:00", "12:00")
    calendar.add(hour(10), hour(11), tentative=True)
    assert calendar.free(hour(0), hour(23)) == [
        [hour(9), hour(10)],
        [hour(11), hour(12)],
    ]
    assert calendar.free(hour(0), hour(23), tentative=False) == [[hour(9), hour(12)]]


@pytest.mark.parametrize("call", ["busy", "free"])
@pytest.mark.parametrize(
    "value",
    [None, 0, 1, 1.0, "True", [], nested_list()],
    ids=["none", "zero", "one", "float", "str", "list", "deeply nested list"],
)
def test_busy_and_free_reject_a_bad_tentative(calendar, call, value):
    with pytest.raises(spans.BadValue):
        getattr(calendar, call)(START, END, tentative=value)


@pytest.mark.parametrize(
    "call, arguments, error",
    [
        ("busy", ("bad", END, None, 1), spans.BadTime),
        ("busy", (START, END, "_", 1), spans.BadName),
        ("busy", (END, START, None, 1), spans.BadValue),
        ("free", (START, "bad", 1, 1), spans.BadTime),
        ("free", (START, END, 0, 1), spans.BadValue),
        ("free", (END, START, 1, 1), spans.BadValue),
    ],
)
def test_busy_and_free_check_tentative_in_order(calendar, call, arguments, error):
    with pytest.raises(error):
        getattr(calendar, call)(*arguments)


def test_free_checks_minutes_before_tentative(calendar):
    with pytest.raises(spans.BadValue, match="minutes"):
        calendar.free(START, END, 0, 1)


NOT_FLAGS = [0, 1, 1.0, "True", [], nested_list()]
NOT_FLAG_IDS = ["zero", "one", "float", "str", "list", "deeply nested list"]


@pytest.mark.parametrize("value", [None, *NOT_FLAGS], ids=["none", *NOT_FLAG_IDS])
def test_add_rejects_a_bad_tentative(calendar, value):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, tentative=value)
    assert calendar.add(START, END) == 1


@pytest.mark.parametrize("value", NOT_FLAGS, ids=NOT_FLAG_IDS)
def test_change_rejects_a_bad_tentative(lunch, value):
    before = lunch.entries()
    with pytest.raises(spans.BadValue):
        lunch.change(1, title="new", tentative=value)
    assert lunch.entries() == before


@pytest.mark.parametrize(
    "call, arguments, error",
    [
        ("add", ("bad", END, "", (), 1), spans.BadTime),
        ("add", (START, END, "", ["_"], 1), spans.BadName),
        ("add", (END, START, "", (), 1), spans.BadValue),
        ("change", (9, None, None, None, ["_"], 1), spans.BadName),
        ("change", (9, hour(2), hour(1), None, None, 1), spans.BadValue),
    ],
)
def test_tentative_is_checked_in_signature_order(calendar, call, arguments, error):
    with pytest.raises(error):
        getattr(calendar, call)(*arguments)


def test_lock_and_unlock_always_work(calendar):
    assert calendar.locked() is False
    assert calendar.unlock() is None
    assert calendar.locked() is False
    for _ in range(2):
        assert calendar.lock() is None
        assert calendar.locked() is True
    assert calendar.unlock() is None
    assert calendar.locked() is False


def test_lock_holds_for_one_calendar_only(calendar):
    calendar.lock()
    assert spans.Calendar().add(START, END) == 1


@pytest.mark.parametrize(
    "call, args, kwargs",
    [
        ("add", (START, END), {}),
        ("add", ("bad", None, 5, ["_"], 1), {}),
        ("add", (), {}),
        ("add", (), {"unknown": 1}),
        ("change", (1,), {}),
        ("change", (1,), {"title": "new"}),
        ("change", ("x", "bad"), {}),
        ("change", (9,), {}),
        ("change", (), {"self": 1}),
        ("remove", (1,), {}),
        ("remove", (9,), {}),
        ("remove", ("x",), {}),
        ("remove", (), {}),
        ("remove", (1, 2), {}),
    ],
)
def test_locked_calendar_refuses_changes(lunch, call, args, kwargs):
    before = lunch.entries()
    lunch.lock()
    with pytest.raises(spans.Locked):
        getattr(lunch, call)(*args, **kwargs)
    assert lunch.entries() == before
    lunch.unlock()
    assert lunch.add(START, END) == 2


def test_locked_empty_calendar_example(calendar):
    calendar.lock()
    with pytest.raises(spans.Locked):
        calendar.remove("x")
    assert calendar.entries() == []


# Methods that work on a locked calendar, as they cannot change its contents.
# Any other public method must raise Locked: mark it with _changes_contents
# (undo, which is no step itself, with _refused_when_locked).
ALLOWED_WHEN_LOCKED = {
    "busy": (START, END),
    "conflicts": (),
    "entries": (),
    "free": (START, END),
    "get": (1,),
    "hours": (),
    "lock": (),
    "locked": (),
    "tags": (),
    "to_text": (),
    "totals": (START, END),
    "unlock": (),
}
LOCK_METHODS = {"lock", "locked", "unlock"}  # their results depend on the lock
PUBLIC_METHODS = sorted(n for n in dir(spans.Calendar) if not n.startswith("_"))


@pytest.mark.parametrize("name", PUBLIC_METHODS)
def test_every_method_reads_or_is_refused_when_locked(lunch, name):
    method = getattr(lunch, name)
    before = lunch.entries()
    if name not in ALLOWED_WHEN_LOCKED:
        lunch.lock()
        with pytest.raises(spans.Locked):
            method()
    else:
        arguments = ALLOWED_WHEN_LOCKED[name]
        expected = method(*arguments)
        lunch.lock()
        result = method(*arguments)
        assert name in LOCK_METHODS or result == expected
    assert lunch.entries() == before


def test_undo_with_nothing_to_take_back(calendar):
    assert calendar.undo() is False


def test_undone_id_is_not_given_again(calendar):
    calendar.add(START, END)
    assert calendar.undo() is True
    assert calendar.entries() == []
    assert calendar.add(START, END) == 2


CHANGES = [
    ("add", (START, END)),
    ("change", (1, hour(8))),
    ("change", (1, None, hour(11))),
    ("change", (1, None, None, "Dinner")),
    ("change", (1, None, None, None, ["a"])),
    ("change", (1, None, None, None, None, True)),
    ("repeat", (1, 1, 3)),
    ("remove", (1,)),
]


@pytest.mark.parametrize("call, arguments", CHANGES)
def test_undo_takes_back_each_kind_of_change(lunch, call, arguments):
    before = lunch.entries()
    getattr(lunch, call)(*arguments)
    assert lunch.undo() is True
    assert lunch.entries() == before


def test_undo_goes_back_step_by_step_and_cannot_be_undone(calendar):
    states = [calendar.entries()]
    for call, arguments in [("add", (START, END)), *CHANGES]:
        getattr(calendar, call)(*arguments)
        states.append(calendar.entries())
    for expected in reversed(states[:-1]):
        assert calendar.undo() is True
        assert calendar.entries() == expected
    assert calendar.undo() is False
    assert calendar.entries() == []


def test_undo_has_no_limit(calendar):
    for _ in range(2000):
        calendar.add(START, END)
    assert all(calendar.undo() for _ in range(2000))
    assert calendar.undo() is False
    assert calendar.entries() == []


@pytest.mark.parametrize(
    "call, arguments",
    [
        ("change", (1,)),
        ("change", (1, hour(9), hour(10), "Lunch", [], False)),
        ("add", (END, START)),
        ("change", (9,)),
        ("remove", ("x",)),
        ("entries", ()),
    ],
)
def test_calls_that_change_nothing_are_no_step(lunch, call, arguments):
    try:
        getattr(lunch, call)(*arguments)
    except spans.SpansError:
        pass
    assert lunch.undo() is True  # takes back the add of the fixture
    assert lunch.entries() == []
    assert lunch.undo() is False


def test_locked_calendar_refuses_undo_and_keeps_its_history(lunch):
    lunch.lock()
    with pytest.raises(spans.Locked):
        lunch.undo()
    assert lunch.locked() is True
    lunch.unlock()
    assert lunch.undo() is True
    assert lunch.locked() is False
    assert lunch.entries() == []


def test_locked_calendar_with_no_history_refuses_undo(calendar):
    calendar.lock()
    with pytest.raises(spans.Locked):
        calendar.undo()


def test_one_call_is_one_step_however_much_it_changes(lunch):
    # A method that both removes and adds entries, made only for this test.
    @spans._changes_contents
    def rearrange(calendar):
        calendar.remove(1)
        calendar.add(START, END)
        calendar.add(START, END)

    before = lunch.entries()
    rearrange(lunch)
    assert lunch.undo() is True
    assert lunch.entries() == before
    assert lunch.add(START, END) == 4


def test_call_that_raises_is_no_step_and_later_calls_are(calendar):
    @spans._changes_contents
    def fail(calendar):
        raise spans.BadValue("no")

    with pytest.raises(spans.BadValue):
        fail(calendar)
    assert calendar.undo() is False
    calendar.add(START, END)
    assert calendar.undo() is True


def test_repeat_example(calendar):
    calendar.add(START, END)
    assert calendar.repeat(1, 7, 3) == [2, 3, 4]
    assert [(e["id"], e["start"], e["end"]) for e in calendar.entries()] == [
        (1, START, END),
        (2, "2024-05-09 09:30", "2024-05-09 10:00"),
        (3, "2024-05-16 09:30", "2024-05-16 10:00"),
        (4, "2024-05-23 09:30", "2024-05-23 10:00"),
    ]


def test_repeat_copies_everything_but_id_and_date(calendar):
    calendar.add("2024-02-28 23:00", "2024-03-01 01:00", " T ", ["b", "a"], True)
    original = calendar.get(1)
    assert calendar.repeat(id=1, days=365, count=1) == [2]
    assert calendar.get(2) == {
        **original,
        "id": 2,
        "start": "2025-02-27 23:00",
        "end": "2025-03-01 01:00",
    }
    assert calendar.get(1) == original


def test_copies_have_no_link_to_the_original(lunch):
    lunch.repeat(1, 1, 2)
    second = lunch.get(2)
    lunch.change(1, title="new", tags=["x"])
    assert lunch.get(2) == second
    lunch.remove(1)
    assert [entry["id"] for entry in lunch.entries()] == [2, 3]


def test_repeat_is_one_step_and_its_ids_stay_used(lunch):
    before = lunch.entries()
    lunch.repeat(1, 1, 3)
    assert lunch.undo() is True
    assert lunch.entries() == before
    assert lunch.repeat(1, 1, 1) == [5]


@pytest.mark.parametrize("days, count", [(1, 30), (30, 1), (5, 6)])
def test_repeat_up_to_the_last_day(calendar, days, count):
    calendar.add("2099-12-01 23:00", "2099-12-01 23:59")
    last = calendar.repeat(1, days, count)[-1]
    assert calendar.get(last)["end"] == "2099-12-31 23:59"


@pytest.mark.parametrize(
    "start, end, days, count",
    [
        ("2099-12-01 09:00", "2099-12-01 10:00", 31, 1),
        ("2099-12-01 09:00", "2099-12-01 10:00", 1, 31),
        ("2099-12-30 23:00", "2099-12-31 00:00", 2, 1),
        ("2099-12-30 09:00", "2099-12-31 09:00", 1, 1),  # only the end is too late
        (START, END, 10**5000, 1),
        (START, END, 1, 10**5000),
    ],
    ids=["days", "count", "midnight", "end only", "huge days", "huge count"],
)
def test_repeat_past_2099_changes_nothing(calendar, start, end, days, count):
    calendar.add(start, end)
    before = calendar.entries()
    with pytest.raises(spans.BadTime):
        calendar.repeat(1, days, count)
    assert calendar.entries() == before
    assert calendar.add(START, END) == 2
    assert calendar.undo() and calendar.undo()
    assert calendar.undo() is False


@pytest.mark.parametrize(
    "value",
    [0, -1, -(10**5000), True, 2.0, "1", None, nested_list()],
    ids=["zero", "negative", "huge negative", "bool", "float", "str", "none", "list"],
)
@pytest.mark.parametrize("name", ["days", "count"])
def test_repeat_rejects_bad_numbers_before_looking_up(lunch, name, value):
    before = lunch.entries()
    with pytest.raises(spans.BadValue, match=name):
        lunch.repeat(**{"id": 9, "days": 1, "count": 1, name: value})
    assert lunch.entries() == before


@pytest.mark.parametrize(
    "arguments, error, message",
    [
        (("1", 0, 0), spans.BadValue, "id"),
        ((1, 0, 0), spans.BadValue, "days"),
        ((9, 10**9, 1), spans.NotFound, "id"),
    ],
)
def test_repeat_reports_the_first_failing_check(lunch, arguments, error, message):
    with pytest.raises(error, match=message):
        lunch.repeat(*arguments)


def day(start, end):
    """The times of one span on 2024-05-02, from two hours of the day."""
    return f"2024-05-02 {start}", f"2024-05-02 {end}"


@pytest.mark.parametrize(
    "spans_of_day, expected",
    [
        ([], []),
        ([("09:00", "10:00")], []),
        ([("09:00", "10:00"), ("10:00", "11:00")], []),  # only touching
        ([("09:00", "10:01"), ("10:00", "11:00")], [[1, 2]]),  # one minute
        ([("09:00", "10:00"), ("09:00", "10:00")], [[1, 2]]),  # equal
        ([("09:00", "12:00"), ("10:00", "11:00")], [[1, 2]]),  # inside
        (
            [("09:00", "11:00"), ("10:00", "12:00"), ("11:00", "13:00")],
            [[1, 2], [2, 3]],
        ),
        # A long entry still overlaps after a shorter, later one has ended.
        (
            [("09:00", "15:00"), ("10:00", "11:00"), ("12:00", "13:00")],
            [[1, 2], [1, 3]],
        ),
        # Ids run against the order of time; pairs are ordered by id.
        (
            [("12:00", "14:00"), ("11:00", "13:00"), ("09:00", "15:00")],
            [[1, 2], [1, 3], [2, 3]],
        ),
    ],
)
def test_conflicts(calendar, spans_of_day, expected):
    for start, end in spans_of_day:
        calendar.add(*day(start, end))
    assert calendar.conflicts() == expected


def test_conflicts_cross_midnight(calendar):
    calendar.add("2024-05-02 23:00", "2024-05-03 01:00")
    calendar.add("2024-05-03 00:00", "2024-05-03 02:00")
    assert calendar.conflicts() == [[1, 2]]


def test_conflicts_count_tentative_entries(calendar):
    calendar.add(START, END, tentative=True)
    calendar.add(START, END, tentative=True)
    calendar.add(START, END)
    assert calendar.conflicts() == [[1, 2], [1, 3], [2, 3]]


def test_conflicts_result_belongs_to_the_caller(calendar):
    calendar.add(START, END)
    calendar.add(START, END)
    calendar.conflicts()[0].clear()
    calendar.conflicts().clear()
    assert calendar.conflicts() == [[1, 2]]


# 2024-05-02 is a Thursday, weekday 4.
def test_hours_are_listed_by_weekday_and_replaced(calendar):
    assert calendar.hours() == []
    assert calendar.set_hours(7, "00:00", "24:00") is None
    calendar.set_hours(1, "08:00", "12:00")
    calendar.set_hours(weekday=1, start="09:00", end="17:00")
    assert calendar.hours() == [[1, "09:00", "17:00"], [7, "00:00", "24:00"]]
    spoil(calendar.hours())
    assert calendar.hours() == [[1, "09:00", "17:00"], [7, "00:00", "24:00"]]


def test_clear_hours(calendar):
    calendar.set_hours(1, "23:58", "23:59")
    assert calendar.clear_hours(2) is None
    assert calendar.clear_hours(1) is None
    assert calendar.hours() == []


@pytest.mark.parametrize(
    "value",
    [None, 900, "", "9:00", "09:60", "25:00", "24:01", " 09:00", "09:00\n",
     "09:00:00", "\u0660\u0669:00", nested_list()],
)
@pytest.mark.parametrize("position", [1, 2])
def test_hours_reject_what_is_no_time_of_day(calendar, value, position):
    arguments = [1, "09:00", "17:00"]
    arguments[position] = value
    with pytest.raises(spans.BadTime):
        calendar.set_hours(*arguments)
    assert calendar.hours() == []


BAD_HOURS = [
    ((1, "24:00", "24:00"), spans.BadTime),
    ((1, "09:00", "09:00"), spans.BadSpan),
    ((1, "17:00", "09:00"), spans.BadSpan),
    ((0, "bad", "bad"), spans.BadValue),
    ((1, "17:00", "bad"), spans.BadTime),
]


@pytest.mark.parametrize("arguments, error", BAD_HOURS)
def test_set_hours_errors(calendar, arguments, error):
    with pytest.raises(error):
        calendar.set_hours(*arguments)
    assert calendar.hours() == []
    assert calendar.undo() is False


@pytest.mark.parametrize("weekday", [0, 8, -1, True, 2.0, "1", None, 10**5000],
                         ids=["0", "8", "-1", "bool", "float", "str", "none", "huge"])
def test_hours_reject_a_bad_weekday(calendar, weekday):
    with pytest.raises(spans.BadValue):
        calendar.set_hours(weekday, "09:00", "17:00")
    with pytest.raises(spans.BadValue):
        calendar.clear_hours(weekday)


@pytest.mark.parametrize(
    "call, arguments", [("set_hours", (0, "x", "y")), ("clear_hours", (1,))]
)
def test_locked_calendar_keeps_its_hours(calendar, call, arguments):
    calendar.set_hours(1, "09:00", "17:00")
    calendar.lock()
    with pytest.raises(spans.Locked):
        getattr(calendar, call)(*arguments)
    assert calendar.hours() == [[1, "09:00", "17:00"]]


def test_undo_takes_back_changes_of_hours(calendar):
    states = [[]]
    calendar.set_hours(1, "09:00", "17:00")
    states.append(calendar.hours())
    calendar.set_hours(1, "10:00", "17:00")
    states.append(calendar.hours())
    calendar.clear_hours(1)
    calendar.set_hours(2, "09:00", "17:00")
    calendar.clear_hours(2)
    calendar.clear_hours(2)  # no step
    for expected in [[[2, "09:00", "17:00"]], [], *reversed(states)]:
        assert calendar.undo() is True
        assert calendar.hours() == expected
    assert calendar.undo() is False


def test_setting_the_same_hours_is_no_step(calendar):
    calendar.set_hours(1, "09:00", "17:00")
    calendar.set_hours(1, "09:00", "17:00")
    assert calendar.undo() is True
    assert calendar.undo() is False


def test_free_is_cut_to_working_hours_before_the_length(lunch):
    lunch.set_hours(4, "08:45", "11:00")
    assert lunch.free(hour(0), hour(23)) == [
        [on_day("08:45"), hour(9)],
        [hour(10), hour(11)],
    ]
    assert lunch.free(hour(0), hour(23), 30) == [[hour(10), hour(11)]]
    assert lunch.free(hour(0), hour(23), 61) == []
    assert lunch.busy(hour(0), hour(23)) == [[hour(9), hour(10)]]


def test_days_without_hours_have_no_free_time(calendar):
    calendar.set_hours(5, "09:00", "17:00")
    assert calendar.free(hour(0), hour(23)) == []
    calendar.clear_hours(5)
    assert calendar.free(hour(0), hour(23)) == [[hour(0), hour(23)]]


@pytest.mark.parametrize("start, end", [("17:00", "18:00"), ("08:00", "09:00")])
def test_free_outside_hours_is_empty(calendar, start, end):
    calendar.set_hours(4, "09:00", "17:00")
    assert calendar.free(on_day(start), on_day(end)) == []


def test_free_stays_one_stretch_across_midnight(calendar):
    calendar.set_hours(4, "22:00", "24:00")
    calendar.set_hours(5, "00:00", "02:00")
    start, end = "2024-05-02 00:00", "2024-05-04 00:00"
    expected = [["2024-05-02 22:00", "2024-05-03 02:00"]]
    assert calendar.free(start, end, 240) == expected


def test_free_repeats_hours_every_week_up_to_the_last_minute(calendar):
    calendar.set_hours(4, "23:00", "24:00")
    assert calendar.free("2099-12-24 00:00", "2099-12-31 23:59") == [
        ["2099-12-24 23:00", "2099-12-25 00:00"],
        ["2099-12-31 23:00", "2099-12-31 23:59"],
    ]


def times(calendar):
    """Return (id, start, end) of all entries, the times without the day."""
    return [
        (entry["id"], entry["start"][11:], entry["end"][11:])
        for entry in calendar.entries()
    ]


def test_clear_example(calendar):
    calendar.add(hour(9), hour(12))
    assert calendar.clear(hour(10), hour(11)) == [1]
    assert times(calendar) == [(1, "09:00", "10:00"), (2, "11:00", "12:00")]


@pytest.mark.parametrize(
    "start, end, hit, expected",
    [
        (9, 12, [1], []),
        (8, 13, [1], []),
        (8, 10, [1], [(1, "10:00", "12:00")]),
        (9, 10, [1], [(1, "10:00", "12:00")]),
        (11, 13, [1], [(1, "09:00", "11:00")]),
        (11, 12, [1], [(1, "09:00", "11:00")]),
        (8, 9, [], [(1, "09:00", "12:00")]),
        (12, 13, [], [(1, "09:00", "12:00")]),
    ],
)
def test_clear_each_position(calendar, start, end, hit, expected):
    calendar.add(hour(9), hour(12))
    assert calendar.clear(hour(start), hour(end)) == hit
    assert times(calendar) == expected


def test_clear_splits_in_order_of_id_and_copies_the_rest(calendar):
    calendar.add(hour(9), hour(13), "late", ["a"], True)
    calendar.add(hour(8), hour(14), "early", ["b"])
    calendar.add(hour(10), hour(11))
    assert calendar.clear(hour(10), hour(12)) == [1, 2, 3]
    assert times(calendar) == [
        (2, "08:00", "10:00"),
        (1, "09:00", "10:00"),
        (4, "12:00", "13:00"),
        (5, "12:00", "14:00"),
    ]
    for old, new in [(1, 4), (2, 5)]:
        for key in ("title", "tags", "tentative"):
            assert calendar.get(new)[key] == calendar.get(old)[key]


def test_clear_only_the_tag(calendar):
    calendar.add(hour(9), hour(12), tags=["work"])
    calendar.add(hour(9), hour(12), tags=["home"])
    assert calendar.clear(hour(8), hour(13), " Work") == [1]
    assert times(calendar) == [(2, "09:00", "12:00")]
    assert calendar.clear(hour(8), hour(13), tag="nobody") == []


def test_clear_is_one_step_and_its_ids_stay_used(calendar):
    calendar.add(hour(9), hour(12))
    calendar.add(hour(10), hour(11))
    calendar.add(hour(8), hour(13))
    before = calendar.entries()
    calendar.clear(hour(10), hour(11))
    assert calendar.undo() is True
    assert calendar.entries() == before
    assert calendar.add(START, END) == 6


def test_clear_that_hits_nothing_is_no_step(calendar):
    assert calendar.clear(hour(9), hour(10)) == []
    assert calendar.undo() is False


@pytest.mark.parametrize(
    "arguments, error",
    [
        (("bad", "bad", "_"), spans.BadTime),
        ((hour(10), "bad", "_"), spans.BadTime),
        ((hour(10), hour(9), "_"), spans.BadName),
        ((hour(10), hour(9)), spans.BadSpan),
        ((hour(9), hour(9)), spans.BadSpan),
    ],
)
def test_clear_errors(lunch, arguments, error):
    before = lunch.entries()
    with pytest.raises(error):
        lunch.clear(*arguments)
    assert lunch.entries() == before


def test_locked_calendar_refuses_clear(lunch):
    lunch.lock()
    with pytest.raises(spans.Locked):
        lunch.clear("bad", "bad")


def test_totals_example(calendar):
    calendar.add(*day("09:00", "10:00"), tags=["a", "b"])
    calendar.add(*day("09:30", "11:00"), tags=["a"])
    assert calendar.totals(*day("00:00", "23:59")) == {"a": 120, "b": 60}


def test_totals_count_only_the_time_asked_for(calendar):
    calendar.add(*day("08:00", "09:30"), tags=["cut"])
    calendar.add(*day("10:30", "12:00"), tags=["cut"])
    calendar.add(*day("07:00", "09:00"), tags=["touching"])
    calendar.add(*day("11:00", "12:00"), tags=["touching"])
    assert calendar.totals(*day("09:00", "11:00")) == {"cut": 60}


def test_totals_include_tentative_and_skip_untagged(calendar):
    calendar.add(*day("09:00", "10:00"))
    calendar.add(*day("09:00", "09:01"), tags=["maybe"], tentative=True)
    assert calendar.totals(*day("09:00", "10:00")) == {"maybe": 1}


def test_totals_across_days_ignore_working_hours_and_locks(calendar):
    calendar.set_hours(4, "09:00", "10:00")
    calendar.add("2024-05-02 23:00", "2024-05-04 01:00", tags=["long"])
    calendar.lock()
    totals = calendar.totals("2024-05-01 00:00", "2024-05-05 00:00")
    assert totals == {"long": 26 * 60}


def test_totals_of_nothing_are_empty(calendar):
    assert calendar.totals(*day("09:00", "10:00")) == {}


@pytest.mark.parametrize(
    "start, end, error",
    [
        ("x", END, spans.BadTime),
        (START, None, spans.BadTime),
        (END, START, spans.BadSpan),
        (START, START, spans.BadSpan),
    ],
)
def test_totals_errors(calendar, start, end, error):
    with pytest.raises(error):
        calendar.totals(start, end)
