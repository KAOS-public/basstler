import pytest
from conftest import refused

WEEK = 7 * 1440


@pytest.fixture
def rooms(send):
    for name, seats in (("blue", 4), ("red", 6)):
        send("add_room", room=name, seats=seats)
    send("join", room="both", parts=["blue", "red"])
    return send


def book(send, room, start, minutes=60, **fields):
    return send("book", room=room, start=start, end=start + minutes,
               person="Ann", **fields)


def usage(send, **fields):
    found = send("usage", **fields)
    return [(entry["room"], entry["minutes"]) for entry in found["rooms"]]


def test_every_room_is_listed_in_room_order(rooms):
    assert rooms("usage", week=0) == {"ok": True, "rooms": [
        {"room": "both", "minutes": 0}, {"room": "red", "minutes": 0},
        {"room": "blue", "minutes": 0}]}


def test_without_rooms_the_list_is_empty(send):
    assert send("usage", week=0) == {"ok": True, "rooms": []}


def test_joined_booking_counts_for_parts_but_not_the_other_way(rooms):
    book(rooms, "both", 0, 60)
    book(rooms, "blue", 100, 30)
    assert usage(rooms, week=0) == [("both", 60), ("red", 60), ("blue", 90)]


def test_only_bookings_of_the_week_count(rooms):
    book(rooms, "blue", WEEK - 60)
    book(rooms, "blue", WEEK, 30)
    assert usage(rooms, week=0)[2] == ("blue", 60)
    assert usage(rooms, week=1.0)[2] == ("blue", 30)


def test_week_left_out_is_the_present_one(rooms):
    book(rooms, "blue", WEEK, 30)
    assert usage(rooms)[2] == ("blue", 0)
    rooms("now", time=WEEK + 100)
    assert usage(rooms)[2] == ("blue", 30)


def test_cancelled_blocked_and_waiting_do_not_count(rooms):
    book(rooms, "blue", 0)
    book(rooms, "blue", 0, wait=True)
    rooms("block", room="red", start=200, end=300)
    assert usage(rooms, week=0) == [("both", 0), ("red", 0), ("blue", 60)]
    rooms("cancel", booking=1)
    # The answer to the cancel came before the waiting request was booked.
    assert usage(rooms, week=0)[2] == ("blue", 60)
    rooms("cancel", booking=2)
    assert usage(rooms, week=0)[2] == ("blue", 0)


def test_removed_joined_room_no_longer_counts(rooms):
    book(rooms, "both", 0)
    rooms("remove_room", room="red")
    assert usage(rooms, week=0) == [("blue", 0)]


def test_first_limits_the_list(rooms):
    assert usage(rooms, week=0, first=1) == [("both", 0)]


@pytest.mark.parametrize("fields", [
    {"week": -1}, {"week": None}, {"week": 0.5}, {"week": "0"}, {"first": 0}])
def test_bad_values(rooms, fields):
    assert rooms("usage", **fields) == refused("bad_value")


def test_started_bookings_and_those_outside_the_hours_count(rooms):
    book(rooms, "blue", 0)
    rooms("now", time=30)
    rooms("set_hours", open=600, close=700)
    assert usage(rooms, week=0)[2] == ("blue", 60)


def test_booking_made_from_a_waiting_request_counts(rooms):
    book(rooms, "blue", 0)
    book(rooms, "blue", 60)
    book(rooms, "blue", 70, wait=True)
    rooms("set_gap", room="blue", minutes=30)
    rooms("cancel", booking=2)
    assert usage(rooms, week=0)[2] == ("blue", 60)
    rooms("set_gap", room="blue", minutes=0)
    assert usage(rooms, week=0)[2] == ("blue", 120)
