import pytest

from test_rooms import OK, refused
from values import MINUTES_PER_DAY

PAST = refused("past")


def book(run, start=540, end=600, person="ann", room="blue", **fields):
    return run("book", room=room, start=start, end=end, person=person,
               **fields)


def now(run, time):
    return run("now", time=time)


def booked(run, room="blue"):
    return [b["booking"] for b in run("bookings", room=room)["bookings"]]


def kinds(run, person="ann"):
    return [m["kind"] for m in run("messages", person=person)["messages"]]


def test_time_never_goes_back(blue):
    assert now(blue, 0) == OK
    assert now(blue, 600.0) == OK
    assert now(blue, 600) == OK
    for wrong in (599, -1, 600.5, "700", None):
        assert now(blue, wrong) == refused("bad_value")
    assert book(blue, 599, 700) == PAST
    assert book(blue, 600, 700)["ok"]


@pytest.mark.parametrize("fields,error", [
    ({"end": 540}, "bad_value"),
    ({"room": "red"}, "unknown_room"),
    ({"people": 9}, "past"),
    ({"end": MINUTES_PER_DAY + 1}, "past"),
    ({"wait": True}, "past"),
])
def test_place_of_past_in_error_order(blue, fields, error):
    now(blue, 541)
    assert book(blue, **fields) == refused(error)


def test_series_and_block_cannot_start_before_now(blue):
    now(blue, 541)
    assert blue("book_series", room="blue", start=540, end=600, person="ann",
                every=1, times=2) == PAST
    assert blue("block", room="blue", start=540, end=600) == PAST
    assert blue("block", room="red", start=540, end=600) == refused(
        "unknown_room")
    assert blue("block", room="blue", start=541, end=600)["block"] == 1


def test_started_booking_is_fixed(blue):
    book(blue)
    book(blue, 700, 800)
    now(blue, 541)
    assert blue("cancel", booking=1) == PAST
    assert blue("move", booking=1, room="blue", start=900, end=910) == PAST
    assert blue("move", booking=2, room="blue", start=500, end=510) == PAST
    assert blue("swap", first=1, second=2) == PAST
    assert blue("swap", first=2, second=1) == PAST
    assert blue("swap", first=1, second=9) == refused("unknown_booking")
    assert booked(blue) == [1, 2]


def test_booking_starting_now_is_not_started(blue):
    book(blue)
    now(blue, 540)
    assert blue("cancel", booking=1) == OK


def test_cancel_series_leaves_started_ones(blue):
    blue("book_series", room="blue", start=540, end=600, person="ann",
         every=1, times=3)
    now(blue, 541)
    assert blue("cancel_series", series=1) == {**OK, "cancelled": 2}
    assert booked(blue) == [1]
    assert kinds(blue)[3:] == ["cancelled", "cancelled"]
    assert blue("cancel_series", series=1) == refused("unknown_series")


def test_block_leaves_started_bookings(blue):
    book(blue)
    book(blue, 600, 700)
    now(blue, 570)
    assert blue("block", room="blue", start=570, end=650)["ok"]
    assert booked(blue) == [1]
    assert kinds(blue) == ["booked", "booked", "cancelled"]


def test_remove_room_is_silent_about_started(blue):
    book(blue)
    book(blue, 700, 800)
    now(blue, 541)
    assert blue("remove_room", room="blue") == OK
    assert kinds(blue) == ["booked", "booked", "cancelled"]
    assert blue("messages", person="ann")["messages"][-1]["booking"] == 2


def test_passed_waiting_request_ends(blue):
    book(blue)
    book(blue, person="bob", wait=True)
    book(blue, 550, 610, person="cy", wait=True)
    now(blue, 541)
    waiting = blue("waiting", room="blue")["waiting"]
    assert [w["waiting"] for w in waiting] == [2]
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert kinds(blue, "bob") == []


def test_free_and_find_begin_now(blue):
    now(blue, MINUTES_PER_DAY + 600)
    assert blue("free", room="blue")["free"] == [
        {"start": MINUTES_PER_DAY + 600, "end": 2 * MINUTES_PER_DAY}]
    assert blue("free", room="blue", day=0)["free"] == []
    assert blue("find", people=1, minutes=30)["start"] == (
        MINUTES_PER_DAY + 600)
    assert blue("find", people=1, minutes=30, day=0) == refused(
        "nothing_free")
