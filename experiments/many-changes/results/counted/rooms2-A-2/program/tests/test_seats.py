import pytest

BAD_VALUE = {"ok": False, "error": "bad_value"}
TOO_SMALL = {"ok": False, "error": "too_small"}

NOT_A_COUNT = [0, -1, 1.5, "2", None, True]


def book(ask, **fields):
    return ask("book", room="blue", start=0, end=10, person="ann", **fields)


def room_list(*rooms):
    return {"ok": True, "rooms": [{"room": r, "seats": s} for r, s in rooms]}


@pytest.mark.parametrize("seats", NOT_A_COUNT)
def test_bad_seats(ask, seats):
    assert ask("add_room", room="blue", seats=seats) == BAD_VALUE
    assert ask("rooms") == room_list()


def test_seats_are_required(ask):
    assert ask("add_room", room="blue") == BAD_VALUE


def test_bad_seats_come_before_exists(blue):
    assert blue("add_room", room="blue", seats=0) == BAD_VALUE


@pytest.mark.parametrize("people", NOT_A_COUNT)
def test_bad_people(blue, people):
    assert book(blue, people=people) == BAD_VALUE


@pytest.mark.parametrize("fields, people", [
    ({}, 1), ({"people": 8}, 8), ({"people": 3.0}, 3),
])
def test_bookings_list_people(blue, fields, people):
    assert book(blue, **fields)["ok"]
    assert blue("bookings", room="blue")["bookings"][0]["people"] == people


def test_too_many_people_book_nothing(blue):
    assert book(blue, people=9) == TOO_SMALL
    assert blue("bookings", room="blue")["bookings"] == []
    assert book(blue)["booking"] == 1


def test_too_small_comes_before_taken(blue):
    book(blue)
    assert book(blue, people=9) == TOO_SMALL


def test_bad_value_and_unknown_room_come_before_too_small(ask):
    assert book(ask, people=0) == BAD_VALUE
    assert book(ask, people=9) == {"ok": False, "error": "unknown_room"}


def test_rooms_are_sorted_by_most_seats_then_name(ask):
    for name, seats in [("red", 8), ("big", 20), ("blue", 8), ("tiny", 2.0)]:
        ask("add_room", room=name, seats=seats)
    ordered = [("big", 20), ("blue", 8), ("red", 8), ("tiny", 2)]
    assert ask("rooms") == room_list(*ordered)
    assert ask("rooms", first=2) == room_list(*ordered[:2])


def test_bad_first_for_rooms(ask):
    assert ask("rooms", first=0) == BAD_VALUE
