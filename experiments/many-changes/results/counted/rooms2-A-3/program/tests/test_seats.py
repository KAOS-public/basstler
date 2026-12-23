import pytest
from conftest import OK, refused

BAD_SEAT_COUNTS = [0, -1, 1.5, "8", None, True, [8], float("inf")]


def book(send, start=0, room="blue", **fields):
    return send("book", room=room, start=start, end=start + 10,
                person="ann", **fields)


def people_listed(send):
    reply = send("bookings", room="blue")
    return [entry["people"] for entry in reply["bookings"]]


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=8)


@pytest.mark.parametrize("seats", BAD_SEAT_COUNTS)
def test_bad_seats(send, seats):
    assert send("add_room", room="blue", seats=seats) == refused("bad_value")
    assert send("rooms") == {"ok": True, "rooms": []}


def test_seats_are_required(send):
    assert send("add_room", room="blue") == refused("bad_value")


def test_bad_seats_come_before_exists(send, blue):
    assert send("add_room", room="blue", seats=0) == refused("bad_value")


@pytest.mark.parametrize("people", BAD_SEAT_COUNTS)
def test_bad_people(send, blue, people):
    assert book(send, people=people) == refused("bad_value")


def test_people_default_to_one(send, blue):
    book(send)
    book(send, start=10, people=8.0)
    assert people_listed(send) == [1, 8]


def test_more_people_than_seats(send, blue):
    assert book(send, people=9) == refused("too_small")
    assert book(send, people=8) == {"ok": True, "booking": 1, "minutes": 10}


def test_order_of_errors(send, blue):
    book(send)
    assert book(send, people=9) == refused("too_small")
    assert book(send, people=8) == refused("taken")
    assert book(send, room="red", people=9) == refused("unknown_room")
    assert book(send, room="red", people=0) == refused("bad_value")


def test_rooms_are_sorted_by_most_seats_then_name(send):
    for name, seats in [("c", 10), ("b", 2), ("d", 9), ("a", 10)]:
        assert send("add_room", room=name, seats=seats) == OK
    expected = [{"room": "a", "seats": 10}, {"room": "c", "seats": 10},
                {"room": "d", "seats": 9}, {"room": "b", "seats": 2}]
    assert send("rooms") == {"ok": True, "rooms": expected}
    assert send("rooms", first=2) == {"ok": True, "rooms": expected[:2]}


def test_bad_first_for_rooms(send):
    assert send("rooms", first=0) == refused("bad_value")


def test_refused_room_keeps_its_seats(send, blue):
    assert send("add_room", room="blue", seats=2) == refused("exists")
    assert send("rooms") == {
        "ok": True, "rooms": [{"room": "blue", "seats": 8}]}
