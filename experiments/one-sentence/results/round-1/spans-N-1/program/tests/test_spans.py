import pytest

import spans

START = "2024-05-02 09:30"
END = "2024-05-02 10:00"


@pytest.fixture
def calendar():
    return spans.Calendar()


def untitled(start=START, end=END):
    """The dict of a first entry that was given only its times."""
    entry = {"id": 1, "start": start, "end": end, "title": "", "tags": []}
    return {**entry, "tentative": False}


def test_new_calendar_is_empty(calendar):
    assert calendar.entries() == []


def test_add_returns_counting_ids(calendar):
    assert [calendar.add(START, END) for _ in range(3)] == [1, 2, 3]


def test_calendars_are_independent(calendar):
    calendar.add(START, END)
    other = spans.Calendar()
    assert other.entries() == []
    assert other.add(START, END) == 1


def test_entry_dict(calendar):
    calendar.add(START, END)
    assert calendar.entries() == [untitled()]


def test_entries_are_sorted_by_start_end_id(calendar):
    calendar.add("2024-05-03 09:00", "2024-05-03 10:00")
    calendar.add(START, "2024-05-02 11:00")
    calendar.add(START, END)
    calendar.add(START, END)
    assert [entry["id"] for entry in calendar.entries()] == [3, 4, 2, 1]


def test_changing_the_result_does_not_change_the_calendar(calendar):
    calendar.add(START, END)
    result = calendar.entries()
    result[0]["start"] = "changed"
    result.clear()
    assert calendar.entries() == [untitled()]


@pytest.mark.parametrize(
    "start, end",
    [
        ("2000-01-01 00:00", "2000-01-01 00:01"),
        ("2099-12-31 00:00", "2099-12-31 23:59"),
        ("2024-02-29 23:59", "2024-03-01 00:00"),
    ],
)
def test_limits_of_times(calendar, start, end):
    calendar.add(start, end)
    assert calendar.entries() == [untitled(start, end)]


@pytest.mark.parametrize(
    "value",
    [
        None,
        20240502,
        START.encode(),
        "",
        "2024-05-02",
        "2024-05-02T09:30",
        "2024-5-2 9:30",
        "2024-05-02 09:30:00",
        " 2024-05-02 09:30",
        "2024-05-02 09:30\n",
        "２０２４-05-02 09:30",
        "2023-02-29 09:30",
        "2024-13-01 09:30",
        "2024-04-31 09:30",
        "2024-05-02 24:00",
        "2024-05-02 09:60",
        "1999-12-31 23:59",
        "2100-01-01 00:00",
    ],
)
@pytest.mark.parametrize("position", [0, 1])
def test_bad_time(calendar, value, position):
    span = [START, END]
    span[position] = value
    with pytest.raises(spans.BadTime):
        calendar.add(*span)
    assert calendar.entries() == []


@pytest.mark.parametrize("start, end", [(START, START), (END, START)])
def test_bad_span(calendar, start, end):
    with pytest.raises(spans.BadSpan):
        calendar.add(start, end)
    assert calendar.add(START, END) == 1


def test_bad_time_wins_over_bad_span(calendar):
    with pytest.raises(spans.BadTime):
        calendar.add(END, "nonsense")


@pytest.mark.parametrize("error", [spans.BadValue, spans.BadTime, spans.BadSpan])
def test_error_classes(error):
    assert error.__bases__ == (spans.SpansError,)
    assert issubclass(spans.SpansError, Exception)


def day(start, end):
    return [f"2024-05-02 {start}", f"2024-05-02 {end}"]


def test_busy_example(calendar):
    for hours in [("09:00", "10:00"), ("10:00", "11:00"), ("13:00", "15:00")]:
        calendar.add(*day(*hours))
    assert calendar.busy(*day("09:30", "14:00")) == [
        day("09:30", "11:00"),
        day("13:00", "14:00"),
    ]


@pytest.mark.parametrize(
    "entries, expected",
    [
        ([], []),
        ([("07:00", "09:00"), ("17:00", "18:00")], []),
        ([("06:00", "07:00"), ("19:00", "20:00")], []),
        ([("08:00", "18:00")], [("09:00", "17:00")]),
        ([("10:00", "12:00"), ("11:00", "13:00")], [("10:00", "13:00")]),
        (
            [("10:00", "15:00"), ("11:00", "12:00")],
            [("10:00", "15:00")],
        ),
        ([("10:00", "11:00"), ("10:00", "11:00")], [("10:00", "11:00")]),
        (
            [("12:00", "13:00"), ("10:00", "11:59")],
            [("10:00", "11:59"), ("12:00", "13:00")],
        ),
    ],
)
def test_busy(calendar, entries, expected):
    for hours in entries:
        calendar.add(*day(*hours))
    assert calendar.busy(*day("09:00", "17:00")) == [day(*h) for h in expected]


def test_busy_across_days(calendar):
    span = ["2024-05-02 23:00", "2024-05-03 01:00"]
    calendar.add(*span)
    assert calendar.busy("2024-05-01 00:00", "2024-05-04 00:00") == [span]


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
def test_busy_errors(calendar, start, end, error):
    with pytest.raises(error):
        calendar.busy(start, end)


class Unprintable:
    def __repr__(self):
        raise RuntimeError("no repr")


@pytest.mark.parametrize(
    "value",
    [True, 2.0, 10**5000, Unprintable()],
    ids=["bool", "float", "huge int", "unprintable"],
)
@pytest.mark.parametrize("method", ["add", "busy", "free"])
def test_any_wrong_type_is_a_bad_time(calendar, method, value):
    with pytest.raises(spans.BadTime):
        getattr(calendar, method)(value, END)
    with pytest.raises(spans.BadTime):
        getattr(calendar, method)(START, value)


@pytest.mark.parametrize("method", ["add", "busy", "free"])
def test_first_argument_of_the_signature_is_reported(calendar, method):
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
    calendar.add("2024-05-03 09:00", "2024-05-03 10:00")
    expected = untitled()
    assert getattr(calendar, method)(id=1) == expected


def test_changing_a_got_entry_does_not_change_the_calendar(calendar):
    calendar.add(START, END)
    calendar.get(1)["start"] = "changed"
    assert calendar.get(1) == untitled()


def test_remove_deletes_only_that_entry(calendar):
    for _ in range(3):
        calendar.add(START, END)
    calendar.remove(2)
    assert [entry["id"] for entry in calendar.entries()] == [1, 3]
    with pytest.raises(spans.NotFound):
        calendar.get(2)


def test_removed_entry_is_not_busy(calendar):
    calendar.add(START, END)
    calendar.remove(1)
    assert calendar.busy(START, END) == []


def test_removed_id_is_not_given_again(calendar):
    calendar.add(START, END)
    calendar.add(START, END)
    calendar.remove(2)
    assert calendar.add(START, END) == 3


@pytest.mark.parametrize("entry_id", [0, -1, 2, 10**5000], ids=["0", "-1", "2", "huge"])
@pytest.mark.parametrize("method", ["get", "remove"])
def test_unknown_id(calendar, method, entry_id):
    calendar.add(START, END)
    before = calendar.entries()
    with pytest.raises(spans.NotFound):
        getattr(calendar, method)(entry_id)
    assert calendar.entries() == before
    assert calendar.add(START, END) == 2


def test_remove_twice(calendar):
    calendar.add(START, END)
    calendar.remove(1)
    with pytest.raises(spans.NotFound):
        calendar.remove(1)


@pytest.mark.parametrize(
    "value",
    [None, True, False, 1.0, "1", [1], Unprintable()],
    ids=["none", "true", "false", "float", "str", "list", "unprintable"],
)
@pytest.mark.parametrize("method", ["get", "remove"])
def test_id_of_wrong_type(calendar, method, value):
    calendar.add(START, END)
    with pytest.raises(spans.BadValue):
        getattr(calendar, method)(value)
    assert calendar.entries() == [untitled()]


def test_not_found_error_class():
    assert spans.NotFound.__bases__ == (spans.SpansError,)


@pytest.mark.parametrize("title", ["", "Lunch", "  padded \n", "Ünïcode ☕", "x" * 10000])
def test_title_is_kept_as_given(calendar, title):
    calendar.add(START, END, title)
    assert calendar.get(1)["title"] == title
    assert calendar.entries()[0]["title"] == title
    assert calendar.remove(1)["title"] == title


def test_titles_do_not_affect_the_order(calendar):
    calendar.add(START, END, title="b")
    calendar.add(START, END, title="a")
    assert [entry["id"] for entry in calendar.entries()] == [1, 2]


@pytest.mark.parametrize(
    "title",
    [None, 1, True, b"x", ["x"], Unprintable()],
    ids=["none", "int", "bool", "bytes", "list", "unprintable"],
)
def test_add_bad_title(calendar, title):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, title)
    assert calendar.entries() == []
    assert calendar.add(START, END) == 1


@pytest.mark.parametrize(
    "start, end, error",
    [("nonsense", END, spans.BadTime), (END, START, spans.BadValue)],
)
def test_add_order_of_checks_with_title(calendar, start, end, error):
    with pytest.raises(error):
        calendar.add(start, end, title=1)


def hour(start, end, title="old", entry_id=1):
    first, last = day(start, end)
    entry = {"id": entry_id, "start": first, "end": last, "title": title}
    return {**entry, "tags": [], "tentative": False}


@pytest.fixture
def filled(calendar):
    calendar.add(*day("09:00", "10:00"), "old")
    return calendar


def at(time):
    return None if time is None else f"2024-05-02 {time}"


@pytest.mark.parametrize(
    "start, end, title, expected",
    [
        (None, None, None, hour("09:00", "10:00")),
        ("08:00", None, None, hour("08:00", "10:00")),
        (None, "11:00", None, hour("09:00", "11:00")),
        ("10:00", "11:00", None, hour("10:00", "11:00")),
        (None, None, "new", hour("09:00", "10:00", "new")),
        (None, None, "", hour("09:00", "10:00", "")),
        ("07:00", "08:00", "new", hour("07:00", "08:00", "new")),
    ],
)
def test_change(filled, start, end, title, expected):
    assert filled.change(1, at(start), at(end), title) == expected
    assert filled.entries() == [expected]


def test_change_keeps_ids(filled):
    filled.change(id=1, title="new")
    assert filled.add(*day("09:00", "10:00")) == 2


def test_change_affects_busy_and_order(filled):
    filled.add(*day("11:00", "12:00"))
    filled.change(1, *day("13:00", "14:00"))
    assert [entry["id"] for entry in filled.entries()] == [2, 1]
    assert filled.busy(*day("08:00", "18:00")) == [
        day("11:00", "12:00"),
        day("13:00", "14:00"),
    ]


def test_changing_the_changed_dict_does_not_change_the_calendar(filled):
    filled.change(1)["title"] = "changed"
    assert filled.get(1) == hour("09:00", "10:00")


@pytest.mark.parametrize(
    "args, error",
    [
        ((1, at("10:00")), spans.BadSpan),
        ((1, at("11:00")), spans.BadSpan),
        ((1, None, at("09:00")), spans.BadSpan),
        ((1, None, at("08:00")), spans.BadSpan),
        ((1, at("12:00"), at("11:00"), "new"), spans.BadSpan),
        ((1, "nonsense", None, "new"), spans.BadTime),
        ((1, None, 5), spans.BadTime),
        ((1, at("08:00"), None, 5), spans.BadValue),
        ((2,), spans.NotFound),
        ((0, None, None, "new"), spans.NotFound),
        ((2, at("10:00")), spans.NotFound),
        (("1",), spans.BadValue),
        ((True,), spans.BadValue),
        ((None,), spans.BadValue),
        (("1", "nonsense"), spans.BadValue),
        ((2, "nonsense"), spans.BadTime),
        ((2, None, None, 5), spans.BadValue),
        ((2, at("11:00"), at("10:00")), spans.BadSpan),
        ((1, "nonsense", None, 5), spans.BadTime),
        ((1, at("11:00"), at("10:00"), 5), spans.BadValue),
    ],
)
def test_change_errors(filled, args, error):
    with pytest.raises(error):
        filled.change(*args)
    assert filled.entries() == [hour("09:00", "10:00")]


@pytest.mark.parametrize(
    "minutes, expected",
    [
        (15, [("08:45", "09:00"), ("10:00", "12:00")]),
        (16, [("10:00", "12:00")]),
        (30, [("10:00", "12:00")]),
        (120, [("10:00", "12:00")]),
        (121, []),
        (10**5000, []),
    ],
    ids=["15", "16", "30", "120", "121", "huge"],
)
def test_free_minutes(filled, minutes, expected):
    result = filled.free(*day("08:45", "12:00"), minutes)
    assert result == [day(*h) for h in expected]


@pytest.mark.parametrize(
    "entries, expected",
    [
        ([], [("09:00", "17:00")]),
        ([("07:00", "09:00"), ("17:00", "18:00")], [("09:00", "17:00")]),
        ([("08:00", "18:00")], []),
        ([("09:00", "17:00")], []),
        ([("08:00", "10:00"), ("16:00", "18:00")], [("10:00", "16:00")]),
        (
            [("10:00", "11:00"), ("11:00", "12:00")],
            [("09:00", "10:00"), ("12:00", "17:00")],
        ),
        (
            [("10:00", "15:00"), ("11:00", "12:00")],
            [("09:00", "10:00"), ("15:00", "17:00")],
        ),
        (
            [("12:00", "13:00"), ("10:00", "11:59")],
            [("09:00", "10:00"), ("11:59", "12:00"), ("13:00", "17:00")],
        ),
    ],
)
def test_free(calendar, entries, expected):
    for hours in entries:
        calendar.add(*day(*hours))
    assert calendar.free(*day("09:00", "17:00")) == [day(*h) for h in expected]


def test_free_across_days(filled):
    span = ["2024-05-01 23:00", "2024-05-03 01:00"]
    rest = ["2024-05-02 10:00", "2024-05-03 01:00"]
    assert filled.free(*span, 15 * 60) == [rest]
    assert filled.free(*span, 15 * 60 + 1) == []


def test_empty_calendar_and_time_shorter_than_minutes(calendar):
    assert calendar.free(START, END, 30) == [[START, END]]
    assert calendar.free(START, END, 31) == []


@pytest.mark.parametrize(
    "args, error",
    [
        (("nonsense", END, 0), spans.BadTime),
        ((START, "nonsense", 0), spans.BadTime),
        ((START, START), spans.BadSpan),
        ((END, START), spans.BadSpan),
        ((END, START, 0), spans.BadValue),
        ((START, END, 0), spans.BadValue),
        ((START, END, -(10**5000)), spans.BadValue),
        ((START, END, True), spans.BadValue),
        ((START, END, 2.0), spans.BadValue),
        ((START, END, "1"), spans.BadValue),
        ((START, END, None), spans.BadValue),
        ((START, END, Unprintable()), spans.BadValue),
    ],
)
def test_free_errors(filled, args, error):
    with pytest.raises(error):
        filled.free(*args)
    assert filled.entries() == [hour("09:00", "10:00")]


@pytest.fixture
def unordered(calendar):
    """Entries added latest first, so stored order differs from order of time."""
    for hours in [("15:00", "16:00"), ("11:00", "12:00"), ("13:00", "14:00")]:
        calendar.add(*day(*hours))
    return calendar


@pytest.mark.parametrize(
    "method, expected",
    [
        ("busy", [("11:00", "12:00"), ("13:00", "14:00"), ("15:00", "16:00")]),
        (
            "free",
            [
                ("10:00", "11:00"),
                ("12:00", "13:00"),
                ("14:00", "15:00"),
                ("16:00", "17:00"),
            ],
        ),
    ],
)
def test_pairs_are_in_order_and_belong_to_the_caller(unordered, method, expected):
    ask = getattr(unordered, method)
    wanted = [day(*hours) for hours in expected]
    result = ask(*day("10:00", "17:00"))
    assert result == wanted
    result[0][0] = "changed"
    result[-1].clear()
    result.reverse()
    result.pop()
    assert ask(*day("10:00", "17:00")) == wanted


@pytest.mark.parametrize(
    "call",
    [
        lambda calendar: calendar.entries()[0],
        lambda calendar: calendar.get(1),
        lambda calendar: calendar.change(1),
        lambda calendar: calendar.remove(2),
    ],
    ids=["entries", "get", "change", "remove"],
)
def test_entry_dicts_belong_to_the_caller(unordered, call):
    result = call(unordered)
    before = [unordered.get(1), unordered.entries()]
    result.clear()
    assert [unordered.get(1), unordered.entries()] == before


@pytest.mark.parametrize(
    "value, name",
    [
        ("work", "work"),
        ("  WoRk  ", "work"),
        ("A-z-0-9", "a-z-0-9"),
        ("-", "-"),
        (" " + "X" * 20 + " ", "x" * 20),
    ],
)
def test_tag_is_cleaned(calendar, value, name):
    calendar.add(START, END, tags=[value])
    assert calendar.get(1)["tags"] == [name]
    assert calendar.entries(value) == [calendar.get(1)]
    assert calendar.busy(START, END, value) == [[START, END]]


BAD_NAMES = [
    "",
    "   ",
    "x" * 21,
    "a b",
    "a_b",
    "work\n",
    "\twork",
    "\u00a0work",
    "caf\u00e9",
    "\u212a",
    "\uff11",
    1,
    True,
    b"work",
    ["work"],
    Unprintable(),
]


@pytest.mark.parametrize("value", BAD_NAMES + [None])
def test_bad_name_in_tags(filled, value):
    with pytest.raises(spans.BadName):
        filled.add(START, END, tags=["ok", value])
    with pytest.raises(spans.BadName):
        filled.change(1, title="new", tags=[value])
    assert filled.entries() == [hour("09:00", "10:00")]
    assert filled.add(START, END) == 2


@pytest.mark.parametrize("value", BAD_NAMES)
def test_bad_name_as_filter(calendar, value):
    with pytest.raises(spans.BadName):
        calendar.entries(value)
    with pytest.raises(spans.BadName):
        calendar.busy(START, END, value)


def test_bad_name_error_class():
    assert spans.BadName.__bases__ == (spans.SpansError,)


@pytest.mark.parametrize(
    "tags", [[" Work", "work", "Home"], ("work", "HOME", "home")]
)
def test_tags_are_sorted_and_counted_once(calendar, tags):
    calendar.add(START, END, "title", tags)
    assert calendar.get(1)["tags"] == ["home", "work"]


@pytest.mark.parametrize("tags", ["work", {"work"}, {"work": 1}, 1])
def test_tags_of_wrong_type(filled, tags):
    with pytest.raises(spans.BadValue):
        filled.add(START, END, tags=tags)
    with pytest.raises(spans.BadValue):
        filled.change(1, tags=tags)
    assert filled.entries() == [hour("09:00", "10:00")]


def test_add_does_not_take_none_as_tags(calendar):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, tags=None)


@pytest.mark.parametrize(
    "tags, expected",
    [(None, ["a"]), ([], []), ((), []), (["C", "b"], ["b", "c"])],
)
def test_change_tags(calendar, tags, expected):
    calendar.add(START, END, tags=["a"])
    assert calendar.change(1, None, None, None, tags)["tags"] == expected
    assert calendar.get(1)["tags"] == expected


def test_tag_lists_belong_to_the_library(calendar):
    tags = ["a"]
    calendar.add(START, END, tags=tags)
    tags.append("b")
    calendar.change(1, tags=tags)
    tags.append("c")
    calendar.get(1)["tags"].append("d")
    calendar.entries()[0]["tags"].clear()
    assert calendar.remove(1)["tags"] == ["a", "b"]


@pytest.fixture
def tagged(calendar):
    calendar.add(*day("13:00", "14:00"), tags=["work"])
    calendar.add(*day("09:00", "10:00"), tags=["work", "home"])
    calendar.add(*day("11:00", "12:00"))
    return calendar


@pytest.mark.parametrize(
    "tag, ids", [(None, [2, 3, 1]), ("work", [2, 1]), ("home", [2]), ("none", [])]
)
def test_entries_by_tag(tagged, tag, ids):
    assert [entry["id"] for entry in tagged.entries(tag=tag)] == ids


@pytest.mark.parametrize(
    "tag, expected",
    [
        ("work", [("09:00", "10:00"), ("13:00", "14:00")]),
        ("home", [("09:00", "10:00")]),
        ("none", []),
    ],
)
def test_busy_by_tag(tagged, tag, expected):
    result = tagged.busy(*day("08:00", "18:00"), tag=tag)
    assert result == [day(*hours) for hours in expected]


@pytest.mark.parametrize(
    "call, error",
    [
        (lambda c: c.add("x", END, tags=["_"]), spans.BadTime),
        (lambda c: c.add(START, END, 1, ["_"]), spans.BadValue),
        (lambda c: c.add(END, START, tags=["_"]), spans.BadName),
        (lambda c: c.change(2, tags=["_"]), spans.BadName),
        (lambda c: c.change(1, END, START, tags=["_"]), spans.BadName),
        (lambda c: c.change(1, title=1, tags=["_"]), spans.BadValue),
        (lambda c: c.busy(START, "x", "_"), spans.BadTime),
        (lambda c: c.busy(END, START, "_"), spans.BadName),
        (lambda c: c.add("x", END, tentative=1), spans.BadTime),
        (lambda c: c.add(START, END, tags=["_"], tentative=1), spans.BadName),
        (lambda c: c.add(END, START, tentative=1), spans.BadValue),
        (lambda c: c.change(1, tags=["_"], tentative=1), spans.BadName),
        (lambda c: c.change(1, END, START, tentative=1), spans.BadValue),
        (lambda c: c.change(2, tentative=1), spans.BadValue),
    ],
)
def test_order_of_checks_with_tags_and_tentative(filled, call, error):
    with pytest.raises(error):
        call(filled)


NOT_FLAGS = [0, 1, 1.0, "True", [], Unprintable()]


@pytest.mark.parametrize("flag", [True, False])
def test_tentative_is_shown(calendar, flag):
    calendar.add(START, END, tentative=flag)
    expected = {**untitled(), "tentative": flag}
    assert calendar.get(1) == expected
    assert calendar.entries() == [expected]
    assert calendar.change(1) == expected
    assert calendar.remove(1) == expected


def test_tentative_is_the_last_argument(calendar):
    calendar.add(START, END, "", [], True)
    assert calendar.get(1)["tentative"] is True
    calendar.change(1, None, None, None, None, False)
    assert calendar.get(1)["tentative"] is False


@pytest.mark.parametrize("before", [True, False])
@pytest.mark.parametrize("given", [None, True, False])
def test_change_tentative(calendar, before, given):
    calendar.add(START, END, tentative=before)
    expected = before if given is None else given
    assert calendar.change(1, tentative=given)["tentative"] is expected
    assert calendar.get(1)["tentative"] is expected
    certain = calendar.busy(START, END, tentative=False)
    assert certain == ([] if expected else [[START, END]])
    free = calendar.free(START, END, tentative=False)
    assert free == ([[START, END]] if expected else [])
    assert calendar.busy(START, END) == [[START, END]]
    assert calendar.free(START, END) == []


@pytest.mark.parametrize("tag", [None, "work"])
def test_tentative_entries_can_be_ignored(calendar, tag):
    calendar.add(*day("09:00", "11:00"), tags=["work"], tentative=True)
    calendar.add(*day("10:00", "12:00"), tags=["work"])
    calendar.add(*day("12:00", "13:00"), tags=["work"], tentative=True)
    span = day("09:00", "13:00")
    assert calendar.busy(*span, tag, False) == [day("10:00", "12:00")]
    assert calendar.free(*span, 1, False) == [
        day("09:00", "10:00"),
        day("12:00", "13:00"),
    ]
    assert calendar.busy(*span, tag) == [span]
    assert calendar.busy(*span, tag, True) == [span]
    assert calendar.free(*span) == []
    assert calendar.free(*span, 1, True) == []


def test_tentative_entry_blocks_time_unless_ignored(calendar):
    calendar.add(*day("09:00", "10:00"), tentative=True)
    span = day("00:00", "23:59")
    assert calendar.busy(*span) == [day("09:00", "10:00")]
    assert calendar.busy(*span, tentative=False) == []
    assert calendar.free(*span) == [day("00:00", "09:00"), day("10:00", "23:59")]
    assert calendar.free(*span, tentative=False) == [span]


@pytest.mark.parametrize("method", ["busy", "free"])
@pytest.mark.parametrize("value", NOT_FLAGS + [None])
def test_query_bad_tentative(calendar, method, value):
    with pytest.raises(spans.BadValue):
        getattr(calendar, method)(START, END, tentative=value)


@pytest.mark.parametrize(
    "call, error",
    [
        (lambda c: c.busy(START, "x", tentative=1), spans.BadTime),
        (lambda c: c.busy(START, END, "_", 1), spans.BadName),
        (lambda c: c.busy(END, START, tentative=1), spans.BadValue),
        (lambda c: c.free("x", END, tentative=1), spans.BadTime),
        (lambda c: c.free(START, END, tentative=1, minutes="1"), spans.BadValue),
        (lambda c: c.free(END, START, tentative=1), spans.BadValue),
    ],
)
def test_order_of_checks_with_query_tentative(calendar, call, error):
    with pytest.raises(error):
        call(calendar)


@pytest.mark.parametrize("value", NOT_FLAGS + [None])
def test_add_bad_tentative(calendar, value):
    with pytest.raises(spans.BadValue):
        calendar.add(START, END, tentative=value)
    assert calendar.entries() == []
    assert calendar.add(START, END) == 1


@pytest.mark.parametrize("value", NOT_FLAGS)
def test_change_bad_tentative(filled, value):
    with pytest.raises(spans.BadValue):
        filled.change(1, title="new", tentative=value)
    assert filled.entries() == [hour("09:00", "10:00")]


# Methods that work on a locked calendar, with arguments to call them with.
# A new method belongs here only if it cannot change the contents.
ALLOWED_WHEN_LOCKED = {
    "lock": (),
    "unlock": (),
    "locked": (),
    "entries": (),
    "get": (1,),
    "busy": (START, END),
    "free": (START, END),
    "conflicts": (),
    "hours": (),
    "totals": (START, END),
    "to_text": (),
    "tags": (),
}
PUBLIC_METHODS = [name for name in vars(spans.Calendar) if not name.startswith("_")]
CHANGING_METHODS = sorted(set(PUBLIC_METHODS) - set(ALLOWED_WHEN_LOCKED))


@pytest.fixture
def locked_calendar(calendar):
    calendar.add(START, END)
    calendar.lock()
    return calendar


def test_locking_and_unlocking(calendar):
    assert calendar.locked() is False
    for _ in range(2):
        assert calendar.lock() is None
        assert calendar.locked() is True
    for _ in range(2):
        assert calendar.unlock() is None
        assert calendar.locked() is False


def test_locking_one_calendar_leaves_others_unlocked(locked_calendar):
    assert spans.Calendar().add(START, END) == 1


def test_the_changing_methods():
    changing = ["add", "change", "clear", "clear_hours", "remove", "rename_tag"]
    assert CHANGING_METHODS == [*changing, "repeat", "set_hours", "undo"]


@pytest.mark.parametrize("name", CHANGING_METHODS)
@pytest.mark.parametrize(
    "args, kwargs",
    [((), {}), (("x",), {}), ((None,) * 9, {}), ((), {"unknown": 1})],
)
def test_locked_comes_before_every_check(locked_calendar, name, args, kwargs):
    with pytest.raises(spans.Locked):
        getattr(locked_calendar, name)(*args, **kwargs)
    assert locked_calendar.entries() == [untitled()]


@pytest.mark.parametrize(
    "name, args",
    [
        ("add", (START, END)),
        ("change", (1,)),
        ("change", (1, None, None, "new")),
        ("remove", (1,)),
        ("remove", (99,)),
        ("rename_tag", ("job", "work")),
        ("repeat", (1, 7, 3)),
        ("set_hours", (1, "09:00", "17:00")),
        ("clear_hours", (1,)),
        ("clear", (START, END)),
        ("clear", ("2024-06-01 09:00", "2024-06-01 10:00")),
    ],
)
def test_locked_refuses_good_and_idle_calls(locked_calendar, name, args):
    with pytest.raises(spans.Locked):
        getattr(locked_calendar, name)(*args)
    assert locked_calendar.entries() == [untitled()]


def test_locked_empty_calendar(calendar):
    calendar.lock()
    with pytest.raises(spans.Locked):
        calendar.remove("x")
    assert calendar.entries() == []


@pytest.mark.parametrize("name", ALLOWED_WHEN_LOCKED)
def test_other_methods_work_when_locked(locked_calendar, name):
    getattr(locked_calendar, name)(*ALLOWED_WHEN_LOCKED[name])


def test_reading_results_when_locked(locked_calendar):
    assert locked_calendar.get(1) == untitled()
    assert locked_calendar.busy(START, END) == [[START, END]]
    assert locked_calendar.free(START, END) == []


def test_unlocked_calendar_goes_on_with_the_next_id(locked_calendar):
    with pytest.raises(spans.Locked):
        locked_calendar.add(START, END)
    locked_calendar.unlock()
    assert locked_calendar.add(START, END) == 2


def test_locked_error_class():
    assert spans.Locked.__bases__ == (spans.SpansError,)


def test_undo_with_nothing_to_take_back(calendar):
    assert calendar.undo() is False
    assert calendar.entries() == []


def test_undo_takes_back_one_change_at_a_time(calendar):
    states = [calendar.entries()]
    for call in [
        lambda: calendar.add(*day("09:00", "10:00"), "a", ["x"]),
        lambda: calendar.add(*day("11:00", "12:00"), tentative=True),
        lambda: calendar.change(1, *day("13:00", "14:00"), "b", ["y"], True),
        lambda: calendar.remove(2),
        lambda: calendar.remove(1),
    ]:
        call()
        states.append(calendar.entries())
    for state in reversed(states[:-1]):
        assert calendar.undo() is True
        assert calendar.entries() == state
    assert calendar.undo() is False
    assert calendar.entries() == []


def test_undone_ids_are_not_given_again(calendar):
    calendar.add(START, END)
    calendar.undo()
    assert calendar.add(START, END) == 2


def test_an_undo_cannot_be_undone(calendar):
    calendar.add(START, END)
    assert calendar.undo() is True
    assert calendar.undo() is False
    assert calendar.entries() == []


@pytest.mark.parametrize(
    "call",
    [
        lambda c: c.change(1),
        lambda c: c.change(1, START, END, "", [], False),
        lambda c: c.add(END, START),
        lambda c: c.change(2, title="new"),
        lambda c: c.remove(2),
        lambda c: c.entries(),
    ],
    ids=["idle", "same values", "bad add", "bad change", "bad remove", "read"],
)
def test_calls_that_are_no_step(calendar, call):
    calendar.add(START, END)
    try:
        call(calendar)
    except spans.SpansError:
        pass
    assert calendar.undo() is True
    assert calendar.entries() == []
    assert calendar.undo() is False


def test_locking_is_no_step_and_undo_is_refused_when_locked(locked_calendar):
    with pytest.raises(spans.Locked):
        locked_calendar.undo()
    assert locked_calendar.locked() is True
    assert locked_calendar.entries() == [untitled()]
    locked_calendar.unlock()
    assert locked_calendar.undo() is True
    assert locked_calendar.locked() is False
    assert locked_calendar.entries() == []


def test_undo_is_refused_when_locked_with_nothing_to_take_back(calendar):
    calendar.lock()
    with pytest.raises(spans.Locked):
        calendar.undo()


def test_one_call_is_one_step_however_much_it_changes(calendar):
    """Stands in for a later method that makes use of other changing methods."""

    @spans._changes_contents
    def replace_all(self):
        self.remove(1)
        self.add(START, END)
        self.add(START, END)

    calendar.add(START, END)
    replace_all(calendar)
    assert calendar.undo() is True
    assert calendar.entries() == [untitled()]
    assert calendar.undo() is True
    assert calendar.undo() is False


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
    calendar.add("2024-02-28 23:00", "2024-03-01 01:00", " a ", ["x", "y"], True)
    assert calendar.repeat(1, 366, 1) == [2]
    assert calendar.get(2) == {
        **calendar.get(1),
        "id": 2,
        "start": "2025-02-28 23:00",
        "end": "2025-03-02 01:00",
    }


def test_copies_have_no_link_to_the_original(calendar):
    calendar.add(START, END)
    calendar.repeat(1, 1, 1)
    copy = calendar.get(2)
    calendar.change(1, title="new", tags=["x"])
    calendar.remove(1)
    assert calendar.entries() == [copy]


def test_repeat_is_one_step_of_undo(calendar):
    calendar.add(START, END)
    calendar.repeat(1, 1, 3)
    assert calendar.undo() is True
    assert calendar.entries() == [untitled()]
    assert calendar.add(START, END) == 5


def test_repeat_up_to_the_last_day(calendar):
    calendar.add("2099-12-29 00:00", "2099-12-29 23:59")
    assert calendar.repeat(1, 1, 2) == [2, 3]
    assert calendar.get(3)["end"] == "2099-12-31 23:59"


@pytest.mark.parametrize(
    "start, end, days, count",
    [
        ("2099-12-29 09:00", "2099-12-29 10:00", 1, 3),
        ("2099-12-30 23:00", "2099-12-31 01:00", 1, 1),
        (START, END, 10**30, 1),
        (START, END, 1, 10**30),
        (START, END, 10**5000, 10**5000),
    ],
    ids=["third copy", "only the end", "huge days", "huge count", "huge both"],
)
def test_repeat_beyond_the_last_year(calendar, start, end, days, count):
    calendar.add(start, end)
    with pytest.raises(spans.BadTime):
        calendar.repeat(1, days, count)
    assert calendar.entries() == [untitled(start, end)]
    assert calendar.add(start, end) == 2


@pytest.mark.parametrize(
    "args",
    [
        ("1", 1, 1),
        (True, 1, 1),
        *[(99, bad, 1) for bad in (0, -1, True, 2.0, "1", None, -(10**5000))],
        *[(99, 1, bad) for bad in (0, -1, True, 2.0, "1", None, -(10**5000))],
    ],
    ids=lambda args: "",
)
def test_repeat_bad_value(calendar, args):
    calendar.add(START, END)
    with pytest.raises(spans.BadValue):
        calendar.repeat(*args)
    assert calendar.entries() == [untitled()]


@pytest.mark.parametrize("entry_id", [0, -1, 2, 10**5000], ids=["0", "-1", "2", "huge"])
def test_repeat_unknown_id(calendar, entry_id):
    calendar.add(START, END)
    with pytest.raises(spans.NotFound):
        calendar.repeat(entry_id, 10**30, 1)
    assert calendar.entries() == [untitled()]


def on_one_day(calendar, *hours, **kwargs):
    """Add an entry for each (first hour, last hour) pair, all on the same day."""
    for first, last in hours:
        calendar.add(f"2024-05-02 {first:02}:00", f"2024-05-02 {last:02}:00", **kwargs)


def test_conflicts_example(calendar):
    on_one_day(calendar, (9, 11), (10, 12), (11, 13))
    assert calendar.conflicts() == [[1, 2], [2, 3]]


@pytest.mark.parametrize(
    "hours", [(), ((9, 10),), ((9, 10), (10, 11)), ((10, 11), (9, 10))]
)
def test_no_conflicts(calendar, hours):
    on_one_day(calendar, *hours)
    assert calendar.conflicts() == []


def test_conflict_of_one_minute(calendar):
    calendar.add(START, END)
    calendar.add("2024-05-02 09:59", "2024-05-02 11:00")
    assert calendar.conflicts() == [[1, 2]]


def test_conflicts_of_equal_and_contained_entries_are_sorted_by_id(calendar):
    on_one_day(calendar, (14, 15), (9, 17), (14, 15))
    assert calendar.conflicts() == [[1, 2], [1, 3], [2, 3]]


def test_conflicts_include_tentative_entries(calendar):
    on_one_day(calendar, (9, 11), tentative=True)
    on_one_day(calendar, (10, 12))
    on_one_day(calendar, (10, 11), tentative=True)
    assert calendar.conflicts() == [[1, 2], [1, 3], [2, 3]]


def test_conflicts_are_ordered_after_undo_of_a_removal(calendar):
    on_one_day(calendar, (9, 11), (9, 11), (9, 11))
    calendar.remove(1)
    calendar.undo()
    assert calendar.conflicts() == [[1, 2], [1, 3], [2, 3]]


# 2024-05-02 is a Thursday, weekday 4.


def test_hours_are_set_replaced_sorted_and_cleared(calendar):
    assert calendar.hours() == []
    assert calendar.set_hours(7, "00:00", "24:00") is None
    calendar.set_hours(1, "08:00", "12:00")
    calendar.set_hours(1, "09:00", "23:59")
    assert calendar.hours() == [[1, "09:00", "23:59"], [7, "00:00", "24:00"]]
    assert calendar.clear_hours(1) is None
    assert calendar.clear_hours(1) is None
    assert calendar.hours() == [[7, "00:00", "24:00"]]


def test_hours_belong_to_the_caller(calendar):
    calendar.set_hours(1, "09:00", "17:00")
    calendar.hours()[0].clear()
    assert calendar.hours() == [[1, "09:00", "17:00"]]


@pytest.mark.parametrize(
    "value",
    [None, 900, b"09:00", "", "9:00", "09:60", "25:00", "24:01", " 09:00", "09:00\n",
     "０９:00", START],
)
@pytest.mark.parametrize("position", [1, 2])
def test_bad_clock(calendar, value, position):
    args = [1, "09:00", "17:00"]
    args[position] = value
    with pytest.raises(spans.BadTime):
        calendar.set_hours(*args)
    assert calendar.hours() == []


@pytest.mark.parametrize(
    "args, error",
    [
        ((1, "24:00", "24:00"), spans.BadTime),
        ((1, "09:00", "09:00"), spans.BadSpan),
        ((1, "17:00", "09:00"), spans.BadSpan),
        ((1, "00:00", "00:00"), spans.BadSpan),
        ((1, "17:00", "x"), spans.BadTime),
        ((0, "x", "y"), spans.BadValue),
        ((8, "09:00", "17:00"), spans.BadValue),
        ((True, "09:00", "17:00"), spans.BadValue),
        ((1.0, "09:00", "17:00"), spans.BadValue),
    ],
)
def test_set_hours_errors(calendar, args, error):
    with pytest.raises(error):
        calendar.set_hours(*args)
    assert calendar.hours() == []
    assert calendar.undo() is False


@pytest.mark.parametrize("weekday", [0, 8, None, "1", True])
def test_clear_hours_bad_weekday(calendar, weekday):
    with pytest.raises(spans.BadValue):
        calendar.clear_hours(weekday)


def test_free_is_cut_to_the_hours_before_minutes_count(calendar):
    calendar.set_hours(4, "09:00", "17:00")
    calendar.add(*day("10:00", "16:30"))
    span = day("00:00", "23:59")
    assert calendar.free(*span) == [day("09:00", "10:00"), day("16:30", "17:00")]
    assert calendar.free(*span, 31) == [day("09:00", "10:00")]


def test_days_without_hours_are_not_free_but_still_busy(calendar):
    calendar.set_hours(1, "09:00", "17:00")
    assert calendar.free(*day("00:00", "23:59")) == []
    calendar.add(*day("10:00", "11:00"))
    assert calendar.busy(*day("00:00", "23:59")) == [day("10:00", "11:00")]


def test_free_stays_one_stretch_across_midnight(calendar):
    calendar.set_hours(4, "22:00", "24:00")
    calendar.set_hours(5, "00:00", "02:00")
    stretch = ["2024-05-02 22:00", "2024-05-03 02:00"]
    assert calendar.free("2024-05-01 00:00", "2024-05-04 00:00", 240) == [stretch]


def test_free_with_hours_every_week_and_at_the_last_day(calendar):
    calendar.set_hours(4, "00:00", "24:00")
    assert calendar.free("2099-12-31 23:00", "2099-12-31 23:59") == [
        ["2099-12-31 23:00", "2099-12-31 23:59"]
    ]
    assert len(calendar.free("2024-05-01 00:00", "2024-05-17 00:00")) == 3


def test_clearing_all_hours_restores_free(calendar):
    calendar.set_hours(1, "09:00", "17:00")
    calendar.clear_hours(1)
    assert calendar.free(START, END) == [[START, END]]


def test_undo_of_hours(calendar):
    calendar.set_hours(1, "09:00", "17:00")
    calendar.set_hours(1, "10:00", "17:00")
    calendar.set_hours(1, "10:00", "17:00")  # no step
    calendar.clear_hours(2)  # no step
    calendar.clear_hours(1)
    for expected in [[[1, "10:00", "17:00"]], [[1, "09:00", "17:00"]], []]:
        assert calendar.undo() is True
        assert calendar.hours() == expected
    assert calendar.undo() is False


def stretches(calendar):
    """The (id, start, end) of all entries, with times of day only."""
    return [
        (entry["id"], entry["start"][11:], entry["end"][11:])
        for entry in calendar.entries()
    ]


def test_clear_example(calendar):
    on_one_day(calendar, (9, 12))
    assert calendar.clear(at("10:00"), at("11:00")) == [1]
    assert stretches(calendar) == [(1, "09:00", "10:00"), (2, "11:00", "12:00")]


@pytest.mark.parametrize(
    "hours, left",
    [
        (("10:00", "11:00"), []),
        (("10:15", "10:45"), []),
        (("09:00", "10:30"), [(1, "09:00", "10:00")]),
        (("09:00", "11:00"), [(1, "09:00", "10:00")]),
        (("10:30", "12:00"), [(1, "11:00", "12:00")]),
        (("10:00", "12:00"), [(1, "11:00", "12:00")]),
    ],
)
def test_clear_removes_or_shortens(calendar, hours, left):
    calendar.add(*map(at, hours))
    assert calendar.clear(at("10:00"), at("11:00")) == [1]
    assert stretches(calendar) == left
    assert calendar.add(START, END) == 2


@pytest.mark.parametrize("hours", [("08:00", "10:00"), ("11:00", "12:00")])
def test_clear_leaves_touching_entries(calendar, hours):
    calendar.add(*map(at, hours))
    assert calendar.clear(at("10:00"), at("11:00")) == []
    assert stretches(calendar) == [(1, *hours)]
    assert calendar.undo() is True
    assert calendar.entries() == []


def test_clear_split_copies_everything_but_id_and_times(calendar):
    calendar.add(at("09:00"), at("12:00"), "Talk", ["work", "a"], True)
    original = calendar.get(1)
    calendar.clear(at("10:00"), at("11:00"))
    assert calendar.get(1) == {**original, "end": at("10:00")}
    assert calendar.get(2) == {**original, "id": 2, "start": at("11:00")}


def test_clear_gives_new_ids_in_order_of_the_split_ids(calendar):
    # The later id starts earlier, so that time order differs from id order.
    on_one_day(calendar, (9, 13), (8, 14))
    assert calendar.clear(at("10:00"), at("11:00")) == [1, 2]
    assert calendar.get(3)["end"] == at("13:00")
    assert calendar.get(4)["end"] == at("14:00")


def test_clear_by_tag(calendar):
    calendar.add(at("09:00"), at("12:00"), tags=["work"])
    calendar.add(at("09:00"), at("12:00"), tags=["home"])
    calendar.add(at("09:00"), at("12:00"))
    assert calendar.clear(at("08:00"), at("13:00"), " WORK ") == [1]
    assert [entry["id"] for entry in calendar.entries()] == [2, 3]
    assert calendar.clear(at("08:00"), at("13:00"), "nobody") == []


def test_clear_is_one_step_of_undo(calendar):
    on_one_day(calendar, (9, 12), (10, 11), (10, 12))
    before = calendar.entries()
    assert calendar.clear(at("10:00"), at("11:00")) == [1, 2, 3]
    assert calendar.undo() is True
    assert calendar.entries() == before
    assert calendar.add(START, END) == 5


@pytest.mark.parametrize(
    "args, error",
    [
        (("x", END), spans.BadTime),
        ((START, None), spans.BadTime),
        ((END, START, "no tag!"), spans.BadName),
        ((START, "x", "no tag!"), spans.BadTime),
        ((END, START), spans.BadSpan),
        ((START, START), spans.BadSpan),
    ],
)
def test_clear_errors(filled, args, error):
    before = filled.entries()
    with pytest.raises(error):
        filled.clear(*args)
    assert filled.entries() == before
