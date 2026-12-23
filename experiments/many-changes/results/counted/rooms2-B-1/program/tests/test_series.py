"""Booking the same time several times, and cancelling such a series."""
import pytest

from conftest import refused

DAY = 1440


def series(send, start=540, end=600, every=7, times=3, **fields):
    fields = {"room": "blue", "person": "ann", **fields}
    return send("book_series", start=start, end=end, every=every,
                times=times, **fields)


def listed(send, room="blue"):
    return send("bookings", room=room)["bookings"]


def messages(send):
    return send("messages", person="ann")["messages"]


def test_books_every_so_many_days(blue):
    assert series(blue, people=2) == {
        "ok": True, "series": 1, "bookings": [1, 2, 3], "minutes": 180}
    assert [(b["start"], b["end"], b["people"]) for b in listed(blue)] == [
        (540 + d * DAY, 600 + d * DAY, 2) for d in (0, 7, 14)]
    assert [(m["kind"], m["booking"]) for m in messages(blue)] == [
        ("booked", 1), ("booked", 2), ("booked", 3)]
    second = series(blue, start=600, end=630, times=1)
    assert (second["series"], second["bookings"], second["minutes"]) == (
        2, [4], 210)
    assert listed(blue)[1]["people"] == 1


def test_whole_floats(blue):
    answer = series(blue, start=540.0, end=600.0, every=1.0, times=2.0)
    assert repr(answer["bookings"]) == "[1, 2]"
    assert repr(listed(blue)[1]["start"]) == str(540 + DAY)
    assert repr(blue("cancel_series", series=1.0)["cancelled"]) == "2"


@pytest.mark.parametrize("fields, error", [
    ({"every": 0}, "bad_value"),
    ({"every": 1.5}, "bad_value"),
    ({"times": 0}, "bad_value"),
    ({"times": None}, "bad_value"),
    ({"people": None}, "bad_value"),
    ({"end": 540, "room": "no"}, "bad_value"),
    ({"room": "no", "people": 9}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"end": DAY + 1}, "outside_hours"),
])
def test_refused(blue, fields, error):
    assert series(blue, **fields) == refused(error)
    assert listed(blue) == []


def test_a_later_refusal_books_nothing(blue):
    blue("book", room="blue", start=14 * DAY + 540, end=14 * DAY + 600,
         person="bo")
    assert series(blue) == refused("taken")
    assert len(listed(blue)) == 1
    assert messages(blue) == []
    answer = series(blue, times=2)
    assert (answer["series"], answer["bookings"]) == (1, [2, 3])


def test_bookings_of_the_series_keep_the_gap_to_each_other(blue):
    blue("set_gap", room="blue", minutes=DAY)
    assert series(blue, every=1) == refused("taken")
    assert listed(blue) == []
    assert series(blue, every=2)["ok"]


def test_cancel_series_cancels_what_is_left(blue):
    blue("add_room", room="red", seats=4)
    series(blue)
    blue("book", room="blue", start=0, end=10, person="bo")
    blue("move", booking=3, room="red", start=0, end=10)
    blue("cancel", booking=2)
    assert blue("cancel_series", series=1) == {"ok": True, "cancelled": 2}
    assert [b["person"] for b in listed(blue)] == ["bo"]
    assert listed(blue, "red") == []
    assert [(m["kind"], m["booking"], m["room"])
            for m in messages(blue)[-2:]] == [
        ("cancelled", 1, "blue"), ("cancelled", 3, "red")]
    assert blue("cancel_series", series=1) == refused("unknown_series")


@pytest.mark.parametrize("number", [2, 0, "1", None, 1.5, [1]])
def test_unknown_series(blue, number):
    series(blue)
    assert blue("cancel_series", series=number) == refused("unknown_series")
    assert len(listed(blue)) == 3


def test_series_with_all_bookings_cancelled_is_unknown(blue):
    series(blue, times=1)
    blue("cancel", booking=1)
    assert blue("cancel_series", series=1) == refused("unknown_series")
    assert series(blue)["series"] == 2
