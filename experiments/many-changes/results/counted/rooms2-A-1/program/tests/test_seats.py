import pytest

from test_rooms import OK, refused

NOT_A_COUNT = [0, -1, 1.5, 8.0, "8", None, True, [8]]


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=8)


def book(send, room="blue", start=0, end=60, **fields):
    return send("book", room=room, start=start, end=end, person="ann",
                **fields)


@pytest.mark.parametrize("seats", NOT_A_COUNT)
def test_bad_seats(send, seats):
    assert send("add_room", room="blue", seats=seats) == refused("bad_value")
    assert send("rooms") == {"ok": True, "rooms": []}


def test_seats_are_required(send):
    assert send("add_room", room="blue") == refused("bad_value")


def test_bad_seats_come_before_exists(send, blue):
    assert send("add_room", room="blue", seats=0) == refused("bad_value")


@pytest.mark.parametrize("people", NOT_A_COUNT)
def test_bad_people_comes_before_unknown_room(send, people):
    assert book(send, room="none", people=people) == refused("bad_value")


def test_as_many_people_as_seats_fit(send, blue):
    assert book(send, people=9) == refused("too_small")
    assert book(send, people=8) == {"ok": True, "booking": 1, "minutes": 60}


def test_too_small_comes_after_unknown_room_and_before_taken(send, blue):
    book(send)
    assert book(send, room="none", people=9) == refused("unknown_room")
    assert book(send, people=9) == refused("too_small")


def test_bookings_list_people(send, blue):
    book(send, people=3)
    book(send, start=60, end=90)
    listed = send("bookings", room="blue")["bookings"]
    assert [entry["people"] for entry in listed] == [3, 1]


def test_rooms_are_listed_most_seats_first_then_by_name(send):
    for name, seats in [("red", 8), ("big", 20), ("tiny", 1), ("blue", 8)]:
        assert send("add_room", room=name, seats=seats) == OK
    listed = [{"room": "big", "seats": 20}, {"room": "blue", "seats": 8},
              {"room": "red", "seats": 8}, {"room": "tiny", "seats": 1}]
    assert send("rooms") == {"ok": True, "rooms": listed}
    assert send("rooms", first=2) == {"ok": True, "rooms": listed[:2]}


def test_bad_first_for_rooms(send):
    assert send("rooms", first=0) == refused("bad_value")


@pytest.mark.parametrize("fields", [{"start": False, "end": 60},
                                    {"start": 0, "end": True}])
def test_true_and_false_are_no_times(send, blue, fields):
    assert book(send, **fields) == refused("bad_value")
