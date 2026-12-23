import pytest
from conftest import OK, refused

from values import MINUTES_PER_WEEK, week_number

DAY = 1440


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=8)


def book(send, start=600, end=660, room="blue", person="ann", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def series(send, **fields):
    command = {"room": "blue", "start": 600, "end": 660, "person": "ann",
               "every": 1, "times": 3, **fields}
    return send("book_series", **command)


def now(send, time):
    return send("now", time=time)


def booked(send, room="blue"):
    return [b["booking"] for b in send("bookings", room=room)["bookings"]]


def told(send, person="ann"):
    return [(m["kind"], m["booking"])
            for m in send("messages", person=person)["messages"]]


def test_time_never_goes_back(send):
    assert now(send, 0) == OK
    assert now(send, 600.0) == OK
    assert now(send, 600) == OK
    assert now(send, 599) == refused("bad_value")


@pytest.mark.parametrize("value", [-1, 1.5, "600", None, True, [1]])
def test_bad_time(send, value):
    assert now(send, value) == refused("bad_value")


def test_time_left_out(send):
    assert send("now") == refused("bad_value")


@pytest.mark.parametrize("command, fields", [
    ("book", {"person": "bo"}),
    ("book", {"person": "bo", "wait": True}),
    ("book_series", {"person": "bo", "every": 1, "times": 2}),
    ("move", {"booking": 1}),
    ("block", {})])
def test_nothing_new_starts_before_now(send, blue, command, fields):
    book(send, 900, 960)
    now(send, 600)
    place = {"room": "red", "end": 700, **fields}
    assert send(command, start=599, **place) == refused("past")
    assert booked(send) == [1] and booked(send, "red") == []
    assert send("blocks", room="red")["blocks"] == []
    assert send("waiting", room="red")["waiting"] == []
    assert send(command, start=600, **place)["ok"]


def test_order_of_errors(send, blue):
    send("set_hours", open=700, close=800)
    now(send, 700)
    assert book(send, room="green") == refused("unknown_room")
    assert book(send, people=9) == refused("past")
    assert send("move", booking=1, room="blue", start=0,
                end=10) == refused("unknown_booking")
    assert send("block", room="green", start=0,
                end=10) == refused("unknown_room")


@pytest.mark.parametrize("command, fields", [
    ("cancel", {"booking": 1}),
    ("move", {"booking": 1, "room": "blue", "start": 900, "end": 960}),
    # The new place would be too small, but `past` comes first.
    ("move", {"booking": 1, "room": "tiny", "start": 900, "end": 960}),
    ("swap", {"first": 1, "second": 2}),
    ("swap", {"first": 2, "second": 1})])
def test_started_booking_stays(send, blue, command, fields):
    send("add_room", room="tiny", seats=1)
    book(send, people=2)
    book(send, 900, 960, room="red")
    now(send, 601)
    assert send(command, **fields) == refused("past")
    assert booked(send) == [1] and booked(send, "red") == [2]


def test_booking_starting_now_can_be_cancelled(send, blue):
    book(send)
    now(send, 600)
    assert send("cancel", booking=1) == OK


def test_cancel_series_leaves_started_bookings(send, blue):
    series(send)
    now(send, 601)
    assert send("cancel_series", series=1) == {"ok": True, "cancelled": 2}
    assert booked(send) == [1]
    assert send("cancel_series", series=1) == refused("unknown_series")


def test_block_leaves_started_bookings(send, blue):
    book(send, 600, 700)
    book(send, 700, 800)
    now(send, 650)
    assert send("block", room="blue", start=650, end=750)["ok"]
    assert booked(send) == [1]
    assert told(send)[2:] == [("cancelled", 2)]


def test_remove_room_is_silent_about_started_bookings(send, blue):
    book(send)
    book(send, 900, 960)
    now(send, 601)
    assert send("remove_room", room="blue") == OK
    assert told(send)[2:] == [("cancelled", 2)]
    assert send("cancel", booking=1) == refused("unknown_booking")


def test_waiting_request_ends_when_its_start_has_passed(send, blue):
    book(send, person="bo")
    book(send, wait=True)
    book(send, 630, 690, wait=True)
    now(send, 600)
    assert len(send("waiting", room="blue")["waiting"]) == 2
    now(send, 601)
    assert [w["waiting"]
            for w in send("waiting", room="blue")["waiting"]] == [2]
    assert send("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert told(send) == []


def test_free_and_find_start_now(send, blue):
    now(send, DAY + 600)
    assert send("free", room="blue")["free"] == [
        {"start": DAY + 600, "end": 2 * DAY}]
    assert send("free", room="blue", day=0)["free"] == []
    assert send("find", people=1, minutes=60) == {
        "ok": True, "room": "blue", "start": DAY + 600}
    assert send("find", people=1, minutes=60,
                day=0) == refused("nothing_free")


def test_week_left_out_is_the_present_one():
    assert week_number({}, 2 * MINUTES_PER_WEEK) == 2
    assert week_number({"week": 0}, 2 * MINUTES_PER_WEEK) == 0
