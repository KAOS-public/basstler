import pytest

from test_rooms import OK, refused

DAY = 1440


def series(run, start=540, end=600, every=7, times=3, room="blue",
           person="ann", **fields):
    return run("book_series", room=room, start=start, end=end, person=person,
               every=every, times=times, **fields)


def book(run, start, end, room="blue", person="ann"):
    return run("book", room=room, start=start, end=end, person=person)


def cancel_series(run, number=1):
    return run("cancel_series", series=number)


def listed(run, room="blue"):
    return run("bookings", room=room)["bookings"]


def test_books_every_so_many_days(blue):
    assert series(blue, people=2) == {
        **OK, "series": 1, "bookings": [1, 2, 3], "minutes": 180}
    assert listed(blue) == [
        {"booking": n + 1, "start": n * 7 * DAY + 540,
         "end": n * 7 * DAY + 600, "person": "ann", "people": 2}
        for n in range(3)]


def test_numbers_and_minutes_go_on(blue):
    book(blue, 0, 10)
    book(blue, 10, 30, person="bob")
    first = series(blue, every=1.0, times=2.0)
    assert first == {**OK, "series": 1, "bookings": [3, 4], "minutes": 130}
    assert series(blue, 700, 710)["series"] == 2


@pytest.mark.parametrize("field", ["every", "times", "people"])
@pytest.mark.parametrize("value", [0, -1, 1.5, "1", None, float("inf")])
def test_bad_values_come_before_unknown_room(run, field, value):
    fields = {"every": 1, "times": 1, field: value}
    assert series(run, room="x", **fields) == refused("bad_value")


def test_bad_times_and_unknown_room(run):
    assert series(run, 10, 10) == refused("bad_value")
    assert series(run) == refused("unknown_room")


@pytest.mark.parametrize("fields,error", [
    ({"people": 9}, "too_small"),
    ({"end": DAY + 1}, "outside_hours"),
    ({}, "taken"),
])
def test_one_refusal_refuses_all(blue, fields, error):
    book(blue, 14 * DAY + 540, 14 * DAY + 600, person="bob")
    before = listed(blue)
    assert series(blue, **fields) == refused(error)
    assert listed(blue) == before
    assert blue("messages", person="ann")["messages"] == []
    answer = series(blue, 700, 710)
    assert (answer["series"], answer["bookings"]) == (1, [2, 3, 4])


def test_gap_holds_between_the_bookings_of_the_series(blue):
    blue("set_gap", room="blue", minutes=DAY - 59)
    assert series(blue, every=1) == refused("taken")
    assert listed(blue) == []
    blue("set_gap", room="blue", minutes=DAY - 60)
    assert series(blue, every=1)["ok"]


def test_huge_series_stops_at_the_first_refusal(blue):
    book(blue, DAY + 540, DAY + 600)
    assert series(blue, every=1, times=10 ** 12) == refused("taken")


def test_cancel_series_cancels_what_is_left(blue):
    blue("add_room", room="red", seats=2)
    series(blue)
    book(blue, 0, 10)
    blue("cancel", booking=1)
    blue("move", booking=2, room="red", start=0, end=10)
    assert cancel_series(blue, 1.0) == {**OK, "cancelled": 2}
    assert listed(blue, "red") == []
    assert [b["booking"] for b in listed(blue)] == [4]
    assert cancel_series(blue) == refused("unknown_series")


def test_cancel_series_leaves_other_series(blue):
    series(blue)
    series(blue, 700, 710)
    assert cancel_series(blue, 2) == {**OK, "cancelled": 3}
    assert [b["booking"] for b in listed(blue)] == [1, 2, 3]


def test_series_with_every_booking_cancelled_singly_is_unknown(blue):
    series(blue, times=1)
    blue("cancel", booking=1)
    assert cancel_series(blue) == refused("unknown_series")


@pytest.mark.parametrize("number", [0, 2, 1.5, "1", None, [1], {}])
def test_unknown_series(blue, number):
    series(blue)
    book(blue, 0, 10)
    assert cancel_series(blue, number) == refused("unknown_series")
    assert len(listed(blue)) == 4


def test_messages_for_every_booking(blue):
    series(blue, times=2)
    cancel_series(blue)
    sent = blue("messages", person="ann")["messages"]
    assert [(m["kind"], m["booking"]) for m in sent] == [
        ("booked", 1), ("booked", 2), ("cancelled", 1), ("cancelled", 2)]


def test_first_is_ignored(blue):
    assert series(blue, first=1)["bookings"] == [1, 2, 3]
    assert blue("cancel_series", series=1, first=0)["cancelled"] == 3
