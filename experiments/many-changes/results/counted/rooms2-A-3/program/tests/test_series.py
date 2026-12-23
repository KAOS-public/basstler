import pytest
from conftest import OK, refused

DAY = 1440


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=8)


def series(send, **fields):
    command = {"room": "blue", "start": 540, "end": 600, "person": "ann",
               "every": 7, "times": 3, **fields}
    return send("book_series", **command)


def book(send, start=540, end=600, room="blue", person="bo"):
    return send("book", room=room, start=start, end=end, person=person)


def listed(send, room="blue"):
    return send("bookings", room=room)["bookings"]


def test_books_every_some_days(send, blue):
    assert series(send, people=2) == {
        "ok": True, "series": 1, "bookings": [1, 2, 3], "minutes": 180}
    assert [(b["booking"], b["start"], b["end"], b["people"])
            for b in listed(send)] == [
        (number, 540 + week * 7 * DAY, 600 + week * 7 * DAY, 2)
        for number, week in ((1, 0), (2, 1), (3, 2))]


def test_people_can_be_left_out_and_floats_count(send, blue):
    assert series(send, every=1.0, times=2.0)["bookings"] == [1, 2]
    assert [b["people"] for b in listed(send)] == [1, 1]


def test_series_and_booking_numbers_go_on(send, blue):
    series(send, times=2)
    assert book(send, room="red")["booking"] == 3
    reply = series(send, start=600, end=660, times=1)
    assert (reply["series"], reply["bookings"]) == (2, [4])


@pytest.mark.parametrize("field", ["every", "times"])
@pytest.mark.parametrize("value", [0, -1, 1.5, "2", None, True])
def test_bad_every_or_times(send, blue, field, value):
    assert series(send, room="green", **{field: value}) == refused("bad_value")


@pytest.mark.parametrize("field", ["every", "times"])
def test_every_and_times_are_required(send, blue, field):
    fields = {"every": 7, "times": 3}
    del fields[field]
    assert send("book_series", room="blue", start=540, end=600,
                person="ann", **fields) == refused("bad_value")


@pytest.mark.parametrize("fields, error", [
    ({"end": 540}, "bad_value"),
    ({"people": 0}, "bad_value"),
    ({"room": "green", "people": 9}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"start": 1400, "end": 1500}, "outside_hours"),
    ({}, "taken")])
def test_refused_series_books_and_uses_nothing(send, blue, fields, error):
    book(send, 14 * DAY + 540, 14 * DAY + 600)  # in the way of the third
    before = listed(send)
    assert series(send, **fields) == refused(error)
    assert listed(send) == before
    assert send("messages", person="ann") == {"ok": True, "messages": []}
    reply = series(send, times=2)
    assert (reply["series"], reply["bookings"]) == (1, [2, 3])


@pytest.mark.parametrize("gap, fits", [(DAY - 60, True), (DAY - 59, False)])
def test_earlier_bookings_of_the_series_keep_the_gap(send, blue, gap, fits):
    send("set_gap", room="blue", minutes=gap)
    reply = series(send, every=1)
    assert reply.get("error") == (None if fits else "taken")
    assert len(listed(send)) == (3 if fits else 0)


def test_cancel_series_cancels_what_is_left(send, blue):
    series(send)
    book(send, room="red")
    send("cancel", booking=2)
    send("move", booking=3, room="red", start=700, end=730)
    assert send("cancel_series", series=1.0) == {"ok": True, "cancelled": 2}
    assert listed(send) == []
    assert [b["booking"] for b in listed(send, "red")] == [4]
    told = send("messages", person="ann")["messages"][-2:]
    assert [(m["kind"], m["booking"]) for m in told] == [
        ("cancelled", 1), ("cancelled", 3)]
    assert send("cancel_series", series=1) == refused("unknown_series")


def test_series_without_bookings_left_is_unknown(send, blue):
    series(send, times=1)
    assert send("cancel", booking=1) == OK
    assert send("cancel_series", series=1) == refused("unknown_series")


@pytest.mark.parametrize("number", [2, 0, "1", None, True, [1], {}, 1.5])
def test_unknown_series(send, blue, number):
    series(send)
    book(send, room="red")
    assert send("cancel_series", series=number) == refused("unknown_series")
    assert len(listed(send)) == 3
    assert len(listed(send, "red")) == 1


def test_series_number_left_out(send, blue):
    book(send)
    assert send("cancel_series") == refused("unknown_series")
    assert len(listed(send)) == 1
