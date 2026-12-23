import pytest

from test_rooms import OK, refused

DAY = 1440


@pytest.fixture
def rooms(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=4)


def series(send, **changes):
    fields = {"room": "blue", "start": 540, "end": 600, "person": "ann",
              "people": 2, "every": 7, "times": 3, **changes}
    return send("book_series", **fields)


def book(send, start, end, room="blue"):
    return send("book", room=room, start=start, end=end, person="bob")


def cancel_series(send, number=1):
    return send("cancel_series", series=number)


def listed(send, room="blue"):
    return send("bookings", room=room)["bookings"]


def messages(send):
    return send("messages", person="ann")["messages"]


def booked(number, numbers, minutes):
    return {"ok": True, "series": number, "bookings": numbers,
            "minutes": minutes}


def cancelled(how_many):
    return {"ok": True, "cancelled": how_many}


def test_books_every_that_many_days(send, rooms):
    assert series(send) == booked(1, [1, 2, 3], 180)
    assert listed(send) == [
        {"booking": n + 1, "start": 540 + n * 7 * DAY,
         "end": 600 + n * 7 * DAY, "person": "ann", "people": 2}
        for n in range(3)
    ]
    assert [(m["kind"], m["booking"]) for m in messages(send)] == [
        ("booked", 1), ("booked", 2), ("booked", 3)]


def test_series_and_bookings_are_numbered_on(send, rooms):
    book(send, 0, 60)
    assert series(send) == booked(1, [2, 3, 4], 180)
    assert series(send, room="red", times=1) == booked(2, [5], 240)


def test_people_can_be_left_out(send, rooms):
    send("book_series", room="blue", start=0, end=60, person="ann", every=1,
         times=1)
    assert listed(send)[0]["people"] == 1


@pytest.mark.parametrize("field", ["every", "times", "people"])
@pytest.mark.parametrize("value", [0, -1, 1.5, "2", True, None])
def test_bad_numbers(send, rooms, field, value):
    assert series(send, room="none", **{field: value}) == refused("bad_value")


@pytest.mark.parametrize("field", ["every", "times"])
def test_every_and_times_are_required(send, rooms, field):
    fields = {"room": "blue", "start": 0, "end": 60, "person": "ann",
              "every": 1, "times": 1}
    del fields[field]
    assert send("book_series", **fields) == refused("bad_value")


@pytest.mark.parametrize("changes,error", [
    ({"end": 540}, "bad_value"),
    ({"room": "none"}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"start": 0, "end": 60}, "outside_hours"),
    ({}, "taken"),
])
def test_refused_series_books_nothing(send, rooms, changes, error):
    book(send, 14 * DAY + 540, 14 * DAY + 600)  # in the way of the third one
    send("set_hours", open=480, close=1080)
    before = listed(send)
    assert series(send, **changes) == refused(error)
    assert listed(send) == before
    assert messages(send) == []
    # Neither a booking number nor a series number has been used up.
    assert series(send, room="red") == booked(1, [2, 3, 4], 180)


def test_gap_is_kept_within_the_series(send, rooms):
    send("set_gap", room="blue", minutes=DAY)
    assert series(send, every=1) == refused("taken")
    assert listed(send) == []


def test_error_is_that_of_the_first_refused_booking(send, rooms):
    send("set_gap", room="blue", minutes=DAY)
    # The second one is too close to the first; later ones are not looked at.
    assert series(send, every=1, times=10 ** 12) == refused("taken")


def test_cancel_series_cancels_only_its_own(send, rooms):
    series(send)
    series(send, room="red", times=1)
    book(send, 0, 60)
    assert cancel_series(send) == cancelled(3)
    assert [entry["booking"] for entry in listed(send)] == [5]
    assert [entry["booking"] for entry in listed(send, "red")] == [4]
    assert [(m["kind"], m["booking"]) for m in messages(send)[4:]] == [
        ("cancelled", 1), ("cancelled", 2), ("cancelled", 3)]
    assert cancel_series(send) == refused("unknown_series")


def test_cancel_series_counts_what_still_exists(send, rooms):
    series(send)
    assert send("cancel", booking=2) == OK
    send("move", booking=3, room="red", start=0, end=60)
    assert cancel_series(send) == cancelled(2)
    assert listed(send, "red") == []


def test_series_without_bookings_is_unknown(send, rooms):
    series(send, times=1)
    send("cancel", booking=1)
    assert cancel_series(send) == refused("unknown_series")


@pytest.mark.parametrize("number", [2, 0, True, 1.0, "1", None, [1]])
def test_unknown_series(send, rooms, number):
    series(send)
    book(send, 0, 60)  # belongs to no series
    assert cancel_series(send, number) == refused("unknown_series")
    assert len(listed(send)) == 4
