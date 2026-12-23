import pytest

DAY = 1440


def refused(code):
    return {"ok": False, "error": code}


def series(ask, **fields):
    command = {
        "room": "blue", "start": 540, "end": 600, "person": "ann",
        "every": 7, "times": 3, **fields,
    }
    return ask("book_series", **command)


def book(ask, start, end, person="bob"):
    return ask("book", room="blue", start=start, end=end, person=person)


def listed(ask):
    return ask("bookings", room="blue")["bookings"]


def starts(ask):
    return [b["start"] for b in listed(ask)]


def cancel_series(ask, number=1):
    return ask("cancel_series", series=number)


def test_series_books_the_same_time_every_so_many_days(blue):
    assert series(blue, people=2) == {
        "ok": True, "series": 1, "bookings": [1, 2, 3], "minutes": 180,
    }
    assert starts(blue) == [540, 7 * DAY + 540, 14 * DAY + 540]
    assert [b["people"] for b in listed(blue)] == [2, 2, 2]


def test_people_can_be_left_out_and_floats_may_be_whole(blue):
    assert series(blue, every=1.0, times=2.0)["bookings"] == [1, 2]
    assert [b["people"] for b in listed(blue)] == [1, 1]


def test_series_are_numbered_and_minutes_are_the_persons(blue):
    book(blue, 0, 10, person="ann")
    assert series(blue, times=1)["minutes"] == 70
    second = series(blue, start=600, end=630, times=2)
    assert (second["series"], second["minutes"]) == (2, 130)


@pytest.mark.parametrize("field", ["every", "times", "people"])
@pytest.mark.parametrize("value", [0, -1, 1.5, "2", None, True])
def test_bad_counts(blue, field, value):
    assert series(blue, **{field: value}) == refused("bad_value")
    assert listed(blue) == []


def test_order_of_errors(ask):
    assert series(ask, room="none", times=0) == refused("bad_value")
    assert series(ask, room="none") == refused("unknown_room")


@pytest.mark.parametrize("fields, code", [
    ({"people": 9}, "too_small"),
    ({"start": DAY - 10, "end": DAY + 10}, "outside_hours"),
    ({}, "taken"),
])
def test_refused_series_leaves_no_trace(blue, fields, code):
    book(blue, 14 * DAY + 540, 14 * DAY + 600)
    old = listed(blue)
    assert series(blue, **fields) == refused(code)
    assert listed(blue) == old
    assert blue("messages", person="ann")["messages"] == []
    new = series(blue, start=0, end=10)
    assert (new["series"], new["bookings"]) == (1, [2, 3, 4])


def test_each_booking_must_respect_the_ones_before(blue):
    blue("set_gap", room="blue", minutes=1)
    day_long = {"start": 0, "end": DAY, "every": 1}
    assert series(blue, **day_long) == refused("taken")
    assert listed(blue) == []


def test_very_many_times_stop_at_the_first_refusal(blue):
    book(blue, DAY + 540, DAY + 600)
    assert series(blue, every=1, times=10**12) == refused("taken")


def test_cancel_series_cancels_what_still_exists(blue):
    blue("add_room", room="red", seats=8)
    series(blue)
    book(blue, 0, 10)
    blue("cancel", booking=1)
    blue("move", booking=2, room="red", start=0, end=10)
    assert cancel_series(blue) == {"ok": True, "cancelled": 2}
    assert starts(blue) == [0]
    assert blue("bookings", room="red")["bookings"] == []
    sent = blue("messages", person="ann")["messages"][-2:]
    assert [(m["kind"], m["booking"]) for m in sent] == [
        ("cancelled", 2), ("cancelled", 3),
    ]
    assert cancel_series(blue) == refused("unknown_series")
    assert series(blue)["series"] == 2


def test_series_with_all_bookings_cancelled_is_unknown(blue):
    series(blue, times=1)
    blue("cancel", booking=1)
    assert cancel_series(blue) == refused("unknown_series")


@pytest.mark.parametrize("number", [0, 2, "1", True, None, [1], 1.5])
def test_unknown_series(blue, number):
    series(blue)
    assert cancel_series(blue, number) == refused("unknown_series")
    assert len(listed(blue)) == 3
