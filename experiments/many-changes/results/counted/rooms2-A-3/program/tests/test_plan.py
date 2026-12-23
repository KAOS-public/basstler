import pytest
from conftest import OK, book, refused, rooms  # noqa: F401
from values import MINUTES_PER_DAY as DAY


def planned(send, **fields):
    reply = send("plan", **fields)
    assert reply["ok"]
    return [(b["booking"], b["room"]) for b in reply["bookings"]]


def test_all_fields(send, rooms):
    book(send, "red", people=3)
    assert send("plan", day=0) == {"ok": True, "bookings": [
        {"booking": 1, "room": "red", "start": 600, "end": 660,
         "person": "ann", "people": 3, "confirmed": False}]}


def test_sorted_by_start_then_order_of_rooms(send, rooms):
    book(send, "red")
    book(send, "blue")
    book(send, "big")
    book(send, "red", 0, 60)
    assert planned(send, day=0) == [
        (4, "red"), (3, "big"), (2, "blue"), (1, "red")]


def test_joined_room_is_listed_once_under_its_name(send, rooms):
    send("join", room="hall", parts=["red", "blue"])
    book(send, "hall")
    assert planned(send, day=0) == [(1, "hall")]


def test_only_that_day(send, rooms):
    book(send, "red", DAY - 60, DAY)
    book(send, "red", DAY, DAY + 60)
    book(send, "red", 2 * DAY, 2 * DAY + 60)
    assert planned(send, day=0) == [(1, "red")]
    assert planned(send, day=1.0) == [(2, "red")]
    assert planned(send, day=3) == []


def test_day_of_now_if_left_out(send, rooms):
    book(send, "red", DAY, DAY + 60)
    send("now", time=DAY + 500)
    assert planned(send) == [(1, "red")]  # a started booking is listed


def test_confirmed_until_moved(send, rooms):
    book(send, "red")
    assert send("confirm", booking=1) == OK
    assert send("plan", day=0)["bookings"][0]["confirmed"] is True
    send("move", booking=1, room="red", start=700, end=760)
    assert send("plan", day=0)["bookings"][0]["confirmed"] is False


def test_waiting_and_cancelled_are_not_listed(send, rooms):
    book(send, "red")
    book(send, "red", wait=True)
    assert planned(send, day=0) == [(1, "red")]
    send("cancel", booking=1)
    assert planned(send, day=0) == [(2, "red")]  # the request got booked
    send("cancel", booking=2)
    assert planned(send, day=0) == []


def test_first(send, rooms):
    book(send, "red")
    book(send, "big")
    assert planned(send, day=0, first=1) == [(2, "big")]


@pytest.mark.parametrize("fields", [
    {"day": -1}, {"day": 0.5}, {"day": "0"}, {"day": None}, {"day": True},
    {"first": 0}])
def test_bad_value(send, fields):
    assert send("plan", **fields) == refused("bad_value")
