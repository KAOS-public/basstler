import pytest

from helpers import OK, refused

DAY = 1440


def series(send, start=540, end=600, every=7, times=3, **fields):
    request = {"room": "blue", "person": "ann", **fields}
    return send("book_series", start=start, end=end, every=every,
                times=times, **request)


def book(send, start, end, person="bob"):
    return send("book", room="blue", start=start, end=end, person=person)


def booked(number, bookings, minutes):
    return {**OK, "series": number, "bookings": bookings, "minutes": minutes}


def starts(send, room="blue"):
    return [b["start"] for b in send("bookings", room=room)["bookings"]]


def test_books_the_same_time_every_so_many_days(blue):
    assert series(blue, people=2) == booked(1, [1, 2, 3], 180)
    assert blue("bookings", room="blue")["bookings"] == [
        {"booking": n + 1, "start": 540 + n * 7 * DAY,
         "end": 600 + n * 7 * DAY, "person": "ann", "people": 2}
        for n in range(3)
    ]


def test_numbers_go_on_and_people_can_be_left_out(blue):
    book(blue, 0, 60, person="ann")
    assert series(blue, times=2) == booked(1, [2, 3], 180)
    assert series(blue, 700, 710, times=1) == booked(2, [4], 190)
    assert book(blue, 800, 900)["booking"] == 5
    assert blue("bookings", room="blue")["bookings"][1]["people"] == 1


def test_one_message_for_each_booking(blue):
    series(blue, every=1, times=2)
    blue("cancel_series", series=1)
    sent = blue("messages", person="ann")["messages"]
    assert [(m["kind"], m["booking"]) for m in sent] == [
        ("booked", 1), ("booked", 2), ("cancelled", 1), ("cancelled", 2)
    ]


def test_refused_series_books_nothing_and_uses_no_number(blue):
    book(blue, 14 * DAY + 540, 14 * DAY + 600)
    assert series(blue) == refused("taken")
    assert starts(blue) == [14 * DAY + 540]
    assert blue("messages", person="ann")["messages"] == []
    assert blue("cancel_series", series=1) == refused("unknown_series")
    assert series(blue, times=2) == booked(1, [2, 3], 120)


@pytest.mark.parametrize("gap, answer", [
    (DAY - 60, booked(1, [1, 2], 120)),
    (DAY - 59, refused("taken")),
])
def test_gap_counts_between_bookings_of_the_series(blue, gap, answer):
    blue("set_gap", room="blue", minutes=gap)
    assert series(blue, every=1, times=2) == answer


def test_endless_series_stops_at_the_first_refusal(blue):
    book(blue, DAY, DAY + 1000)
    assert series(blue, every=1, times=10**12) == refused("taken")


@pytest.mark.parametrize("changes, error", [
    ({"every": 0}, "bad_value"),
    ({"every": 1.5}, "bad_value"),
    ({"times": 0}, "bad_value"),
    ({"times": "2"}, "bad_value"),
    ({"people": 0}, "bad_value"),
    ({"end": 540}, "bad_value"),
    ({"times": 0, "room": "green"}, "bad_value"),
    ({"room": "green"}, "unknown_room"),
    ({"people": 9, "end": 2000}, "too_small"),
    ({"end": 2000}, "outside_hours"),
])
def test_refusals(blue, changes, error):
    assert series(blue, **changes) == refused(error)
    assert starts(blue) == []


def test_cancel_series_cancels_what_is_left_also_moved_ones(blue):
    blue("add_room", room="red", seats=4)
    series(blue)
    series(blue, 700, 760)
    blue("cancel", booking=1)
    blue("move", booking=2, room="red", start=0, end=60)
    assert blue("cancel_series", series=1) == {**OK, "cancelled": 2}
    assert starts(blue, "red") == []
    assert starts(blue) == [700 + n * 7 * DAY for n in range(3)]
    assert blue("cancel_series", series=1) == refused("unknown_series")


def test_series_with_no_booking_left_is_unknown(blue):
    series(blue, times=1)
    blue("cancel", booking=1)
    assert blue("cancel_series", series=1) == refused("unknown_series")


@pytest.mark.parametrize("number", [0, 2, 1.0, "1", None])
def test_series_that_does_not_exist(blue, number):
    series(blue, times=1)
    book(blue, 0, 60)
    assert blue("cancel_series", series=number) == refused("unknown_series")
    assert len(starts(blue)) == 2
