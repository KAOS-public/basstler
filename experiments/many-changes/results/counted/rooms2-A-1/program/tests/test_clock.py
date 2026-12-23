"""Requirement 16: the clock."""

import pytest

import commands
from test_rooms import OK, refused
from values import MINUTES_PER_DAY as DAY
from values import day_or_week


@pytest.fixture
def rooms(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=4)


def now(send, time):
    return send("now", time=time)


def book(send, start=600, end=660, room="blue", **fields):
    return send("book", room=room, start=start, end=end, person="ann",
                **fields)


def series(send, **changes):
    fields = {"room": "blue", "start": 600, "end": 660, "person": "ann",
              "every": 1, "times": 3, **changes}
    return send("book_series", **fields)


def booked(send, room="blue"):
    return [b["booking"] for b in send("bookings", room=room)["bookings"]]


def messages(send):
    return [(m["kind"], m["booking"])
            for m in send("messages", person="ann")["messages"]]


def free(send, **fields):
    return [(s["start"], s["end"])
            for s in send("free", room="blue", **fields)["free"]]


def test_clock_does_not_go_back(send):
    assert now(send, 600) == OK
    assert now(send, 600) == OK
    assert now(send, 599) == refused("bad_value")
    assert send.store.now == 600


@pytest.mark.parametrize("time", [-1, 1.0, True, "600", None])
def test_bad_time(send, time):
    assert now(send, time) == refused("bad_value")


def test_time_is_required(send):
    assert send("now") == refused("bad_value")


def test_booking_from_now_on(send, rooms):
    now(send, 600)
    assert book(send, 599, 660) == refused("past")
    assert book(send, 599, 660, wait=True) == refused("past")
    assert book(send)["ok"]


def test_order_of_errors(send, rooms):
    now(send, 700)
    send("set_hours", open=800, close=900)
    assert book(send, room="none") == refused("unknown_room")
    assert book(send, people=9) == refused("past")
    assert series(send, people=9) == refused("past")
    assert send("block", room="none", start=0, end=1) == refused(
        "unknown_room")
    assert send("move", booking=9, room="blue", start=0,
                end=1) == refused("unknown_booking")


def test_past_series_books_nothing(send, rooms):
    now(send, 601)
    assert series(send) == refused("past")
    assert booked(send) == []


def test_nothing_is_moved_or_blocked_into_the_past(send, rooms):
    book(send, 900, 960)
    now(send, 700)
    move = send("move", booking=1, room="blue", start=699, end=760)
    assert move == refused("past")
    assert send("block", room="blue", start=699, end=760) == refused("past")
    assert send("block", room="blue", start=700, end=760)["ok"]


@pytest.mark.parametrize("do,fields", [
    ("cancel", {"booking": 1}),
    ("move", {"booking": 1, "room": "red", "start": 900, "end": 960}),
    ("swap", {"first": 1, "second": 2}),
    ("swap", {"first": 2, "second": 1}),
])
def test_started_booking_stays(send, rooms, do, fields):
    book(send)
    book(send, 900, 960, people=9 - 1)
    now(send, 601)
    assert send(do, **fields) == refused("past")
    assert booked(send) == [1, 2]
    assert messages(send) == [("booked", 1), ("booked", 2)]


def test_unknown_second_booking_comes_before_past(send, rooms):
    book(send)
    now(send, 601)
    assert send("swap", first=1, second=9) == refused("unknown_booking")


def test_booking_starting_now_can_be_cancelled(send, rooms):
    book(send)
    now(send, 600)
    assert send("cancel", booking=1) == OK


def test_cancel_series_leaves_started_ones(send, rooms):
    series(send)
    now(send, 601)
    assert send("cancel_series", series=1) == {"ok": True, "cancelled": 2}
    assert booked(send) == [1]
    assert send("cancel_series", series=1) == refused("unknown_series")


def test_block_leaves_started_bookings(send, rooms):
    book(send, 600, 800)
    book(send, 800, 860)
    now(send, 700)
    assert send("block", room="blue", start=700, end=900)["ok"]
    assert booked(send) == [1]


def test_remove_room_tells_only_of_upcoming_ones(send, rooms):
    series(send, times=2)
    now(send, 601)
    assert send("remove_room", room="blue") == OK
    assert messages(send) == [("booked", 1), ("booked", 2), ("cancelled", 2)]
    assert send("cancel", booking=1) == refused("unknown_booking")


def test_waiting_request_ends_once_started(send, rooms):
    book(send)
    book(send, wait=True)
    book(send, 630, 690, wait=True)
    now(send, 601)
    waiting = send("waiting", room="blue")["waiting"]
    assert [w["waiting"] for w in waiting] == [2]
    assert send("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert messages(send) == [("booked", 1)]


def test_free_and_find_begin_now(send, rooms):
    now(send, DAY + 600)
    assert free(send) == [(DAY + 600, 2 * DAY)]  # the present day
    assert free(send, day=0) == []
    assert free(send, day=2) == [(2 * DAY, 3 * DAY)]
    assert send("find", people=1, minutes=60) == {
        "ok": True, "room": "blue", "start": DAY + 600}
    assert send("find", people=1, minutes=60,
                day=0) == refused("nothing_free")


def test_command_added_later_cannot_cancel_the_past(send, rooms, monkeypatch):
    book(send)
    now(send, 601)

    def forget(store, command):
        store.cancel(1)
        return {}

    monkeypatch.setitem(commands.CHANGING, "forget", forget)
    assert send("forget") == refused("past")
    assert booked(send) == [1]


@pytest.mark.parametrize("field,present", [("day", 15), ("week", 2)])
def test_day_and_week_left_out_are_those_of_now(field, present):
    assert day_or_week({}, field, 15 * DAY + 1) == present
