"""Requirement 19: usage."""

import pytest

from test_rooms import OK, refused

WEEK = 7 * 1440


@pytest.fixture
def rooms(send):
    for name, seats in [("red", 4), ("blue", 8), ("green", 4)]:
        send("add_room", room=name, seats=seats)


@pytest.fixture
def hall(send, rooms):
    assert send("join", room="hall", parts=["blue", "red"]) == OK


def book(send, room, start=600, minutes=60):
    answer = send("book", room=room, start=start, end=start + minutes,
                  person="ann")
    assert answer["ok"], answer


def usage(send, **fields):
    answer = send("usage", **fields)
    assert answer["ok"], answer
    return [(entry["room"], entry["minutes"]) for entry in answer["rooms"]]


def test_answer_shape(send):
    send("add_room", room="blue", seats=8)
    book(send, "blue", minutes=120)
    assert send("usage", week=0) == {
        "ok": True, "rooms": [{"room": "blue", "minutes": 120}]}


def test_no_rooms(send):
    assert usage(send, week=0) == []


def test_every_room_in_listing_order(send, rooms):
    assert usage(send, week=0) == [("blue", 0), ("green", 0), ("red", 0)]


def test_only_bookings_of_that_week_are_added_up(send, rooms):
    book(send, "blue", 0, 10)
    book(send, "blue", WEEK - 20, 20)
    book(send, "blue", WEEK, 40)
    assert usage(send, week=0)[0] == ("blue", 30)
    assert usage(send, week=1)[0] == ("blue", 40)
    assert usage(send, week=2)[0] == ("blue", 0)


def test_week_left_out_is_the_present_one(send, rooms):
    book(send, "blue", WEEK, 40)
    send("now", time=WEEK)
    assert usage(send)[0] == ("blue", 40)


def test_past_bookings_count(send, rooms):
    book(send, "blue")
    send("now", time=WEEK)
    assert usage(send, week=0)[0] == ("blue", 60)


def test_joined_room_counts_for_itself_and_its_parts(send, hall):
    book(send, "hall", 0, 30)
    book(send, "blue", 100, 50)
    assert usage(send, week=0) == [
        ("hall", 30), ("blue", 80), ("green", 0), ("red", 30)]


def test_joined_rooms_sharing_a_part(send, hall):
    send("join", room="lobby", parts=["red", "green"])
    book(send, "hall", 0, 30)
    book(send, "lobby", 100, 50)
    assert dict(usage(send, week=0)) == {
        "hall": 30, "lobby": 50, "blue": 30, "green": 50, "red": 80}


def test_cancelled_waiting_and_blocked_do_not_count(send, rooms):
    book(send, "blue")
    send("book", room="blue", start=600, end=660, person="bob", wait=True)
    send("block", room="red", start=0, end=60)
    assert dict(usage(send, week=0)) == {"blue": 60, "green": 0, "red": 0}
    send("cancel_waiting", waiting=1)
    send("cancel", booking=1)
    assert usage(send, week=0)[0] == ("blue", 0)


def test_first_shortens_the_list(send, rooms):
    assert usage(send, week=0, first=1) == [("blue", 0)]


@pytest.mark.parametrize("fields", [{"week": -1}, {"week": 1.0},
                                    {"week": True}, {"week": None},
                                    {"first": 0}])
def test_bad_value(send, fields):
    assert send("usage", **fields) == refused("bad_value")
