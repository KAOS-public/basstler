import pytest

from helpers import OK, refused


def test_add_room_once(send):
    assert send("add_room", room="blue", seats=8) == OK
    assert send("add_room", room="blue", seats=8) == refused("exists")


def test_blanks_around_a_new_name_are_dropped(send):
    assert send("add_room", room="  blue ", seats=8) == OK
    assert send("add_room", room="blue", seats=8) == refused("exists")
    assert send("bookings", room="blue") == {"ok": True, "bookings": []}


@pytest.mark.parametrize("name", ["a", "a" * 12, "  " + "a" * 12 + "  "])
def test_accepted_name_lengths(send, name):
    assert send("add_room", room=name, seats=8) == OK


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_refused_name_lengths(send, name):
    assert send("add_room", room=name, seats=8) == refused("bad_value")


@pytest.mark.parametrize("do", ["fly", "", 5, ["book"], None])
def test_unknown_command(send, do):
    assert send(do, first=0) == refused("unknown_command")


@pytest.mark.parametrize("seats", [0, -1, 1.5, 8.0, "8", None])
def test_bad_seats(send, seats):
    assert send("add_room", room="blue", seats=seats) == refused("bad_value")
    assert send("rooms") == {"ok": True, "rooms": []}


def test_bad_seats_come_before_exists(blue):
    assert blue("add_room", room="blue", seats=0) == refused("bad_value")


def test_rooms_are_sorted_by_most_seats_then_name(send):
    for name, seats in [("red", 8), ("big", 20), (" blue ", 8), ("tiny", 1)]:
        send("add_room", room=name, seats=seats)
    assert send("rooms") == {"ok": True, "rooms": [
        {"room": "big", "seats": 20},
        {"room": "blue", "seats": 8},
        {"room": "red", "seats": 8},
        {"room": "tiny", "seats": 1},
    ]}
    assert send("rooms", first=2) == {"ok": True, "rooms": [
        {"room": "big", "seats": 20},
        {"room": "blue", "seats": 8},
    ]}


def test_bad_first_for_rooms(send):
    assert send("rooms", first=0) == refused("bad_value")
