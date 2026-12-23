import pytest

from test_rooms import OK, refused


def book(run, room="blue", start=0, end=10, **fields):
    return run("book", room=room, start=start, end=end, person="ann",
               **fields)


@pytest.mark.parametrize("seats", [0, -1, 1.5, "8", None, float("inf")])
def test_bad_seats_come_before_exists(blue, seats):
    assert blue("add_room", room="blue", seats=seats) == refused("bad_value")


def test_whole_float_seats_and_people(run):
    assert run("add_room", room="blue", seats=2.0) == OK
    book(run, people=2.0)
    assert repr(run("rooms")["rooms"][0]["seats"]) == "2"
    entry = run("bookings", room="blue")["bookings"][0]
    assert repr(entry["people"]) == "2"


@pytest.mark.parametrize("people", [0, -1, 1.5, "1", None])
def test_bad_people_come_before_unknown_room(run, people):
    assert book(run, people=people) == refused("bad_value")


def test_as_many_people_as_seats_fit(blue):
    assert book(blue, people=8) == {"ok": True, "booking": 1, "minutes": 10}


def test_too_small_comes_before_taken_and_uses_no_number(blue):
    book(blue)
    assert book(blue, people=9) == refused("too_small")
    assert book(blue, start=10, end=20)["booking"] == 2


def test_rooms_sorted_by_most_seats_then_name(run):
    assert run("rooms") == {"ok": True, "rooms": []}
    for room, seats in [("c", 10), ("b", 2), ("a", 10), ("d", 9)]:
        run("add_room", room=room, seats=seats)
    expected = [{"room": "a", "seats": 10}, {"room": "c", "seats": 10},
                {"room": "d", "seats": 9}, {"room": "b", "seats": 2}]
    assert run("rooms") == {"ok": True, "rooms": expected}
    assert run("rooms", first=2) == {"ok": True, "rooms": expected[:2]}


def test_bad_first_for_rooms(run):
    assert run("rooms", first=0) == refused("bad_value")
