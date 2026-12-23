import pytest
from conftest import refused

OK = {"ok": True}


def book(send, start, end, room="blue", person="ann"):
    return send("book", room=room, start=start, end=end, person=person)


def test_add_room_and_duplicate(send):
    assert send("add_room", room="blue", seats=4) == OK
    assert send("add_room", room="blue", seats=4) == refused("exists")
    assert send("add_room", room="  blue ", seats=4) == refused("exists")


def test_new_room_name_is_trimmed(send):
    assert send("add_room", room="  red \t", seats=4) == OK
    assert send("bookings", room="red") == {"ok": True, "bookings": []}
    assert send("bookings", room=" red ") == refused("unknown_room")


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_room_names(send, name):
    assert send("add_room", room=name, seats=4) == refused("bad_value")


def test_twelve_characters_after_trimming_are_allowed(send):
    assert send("add_room", room=" " + "a" * 12 + " ", seats=4) == OK


def test_booking_numbers_skip_refusals_and_are_not_reused(blue):
    assert book(blue, 0, 10) == {"ok": True, "booking": 1, "minutes": 10}
    assert book(blue, 5, 15) == refused("taken")
    assert blue("cancel", booking=1) == OK
    assert book(blue, 0, 10) == {"ok": True, "booking": 2, "minutes": 10}


def test_numbers_run_across_rooms(blue):
    blue("add_room", room="red", seats=4)
    assert book(blue, 0, 10)["booking"] == 1
    assert book(blue, 0, 10, room="red")["booking"] == 2


def test_touching_is_allowed_overlap_is_not(blue):
    book(blue, 100, 200)
    assert book(blue, 50, 100)["ok"]
    assert book(blue, 200, 250)["ok"]
    for start, end in [(100, 200), (120, 130), (90, 110), (0, 999)]:
        assert book(blue, start, end) == refused("taken")


@pytest.mark.parametrize("start,end", [
    (-1, 10), (10, 10), (10, 9), (1.5, 10), (0, 10.5), ("0", 10), (0, None),
    (0, float("inf")),
])
def test_bad_times(blue, start, end):
    assert book(blue, start, end) == refused("bad_value")


def test_integral_float_is_whole_and_answered_as_int(blue):
    book(blue, 540.0, 600.0)
    entry = blue("bookings", room="blue")["bookings"][0]
    assert (repr(entry["start"]), repr(entry["end"])) == ("540", "600")


def test_bad_value_comes_before_unknown_room(send):
    assert book(send, 10, 5, room="no") == refused("bad_value")
    assert send("bookings", room="no", first=0) == refused("bad_value")
    assert book(send, 0, 5, room="no") == refused("unknown_room")


@pytest.mark.parametrize("number", [1, 0, 1.5, "1", None, [1]])
def test_unknown_booking(blue, number):
    assert blue("cancel", booking=number) == refused("unknown_booking")


def test_cancel_twice_and_frees_time(blue):
    book(blue, 0, 10)
    assert blue("cancel", booking=1) == OK
    assert blue("cancel", booking=1) == refused("unknown_booking")
    assert blue("bookings", room="blue") == {"ok": True, "bookings": []}


def test_bookings_sorted_by_start_and_limited(blue):
    book(blue, 300, 400, person="bo")
    book(blue, 100, 200)
    first = {"booking": 2, "start": 100, "end": 200, "person": "ann",
             "people": 1}
    second = {"booking": 1, "start": 300, "end": 400, "person": "bo",
              "people": 1}
    assert blue("bookings", room="blue")["bookings"] == [first, second]
    assert blue("bookings", room="blue", first=1)["bookings"] == [first]
    assert blue("bookings", room="blue", first=9)["bookings"] == [first, second]


@pytest.mark.parametrize("first", [0, -1, 1.5, "1", None])
def test_bad_first(blue, first):
    assert blue("bookings", room="blue", first=first) == refused("bad_value")


def test_first_is_ignored_by_commands_without_a_list(send):
    assert send("add_room", room="blue", first=0, seats=4) == OK


@pytest.mark.parametrize("do", ["fly", "", None, 3, ["book"]])
def test_unknown_command(send, do):
    assert send(do, first=0) == refused("unknown_command")


@pytest.mark.parametrize("seats", [0, -1, 1.5, "8", None])
def test_bad_seats(send, seats):
    assert send("add_room", room="blue", seats=seats) == refused("bad_value")
    assert send("rooms") == {"ok": True, "rooms": []}


def test_bad_seats_come_before_exists(blue):
    assert blue("add_room", room="blue", seats=0) == refused("bad_value")


@pytest.mark.parametrize("people", [0, -1, 1.5, "2", None])
def test_bad_people(blue, people):
    answer = blue("book", room="no", start=0, end=1, person="a", people=people)
    assert answer == refused("bad_value")


def test_too_small(blue):
    def with_people(people, room="blue"):
        return blue("book", room=room, start=0, end=10, person="a",
                    people=people)

    assert with_people(5, room="no") == refused("unknown_room")
    assert with_people(5) == refused("too_small")
    assert with_people(4.0) == {"ok": True, "booking": 1, "minutes": 10}
    assert with_people(5) == refused("too_small")  # before taken
    assert with_people(4) == refused("taken")
    entry = blue("bookings", room="blue")["bookings"][0]
    assert repr(entry["people"]) == "4"


def test_rooms_sorted_by_most_seats_then_name_and_limited(send):
    for name, seats in [("b", 8), ("c", 2.0), ("a", 8), ("Z", 8)]:
        send("add_room", room=name, seats=seats)
    expected = [{"room": "Z", "seats": 8}, {"room": "a", "seats": 8},
                {"room": "b", "seats": 8}, {"room": "c", "seats": 2}]
    assert send("rooms") == {"ok": True, "rooms": expected}
    assert repr(send("rooms")["rooms"][-1]["seats"]) == "2"
    assert send("rooms", first=2) == {"ok": True, "rooms": expected[:2]}
    assert send("rooms", first=0) == refused("bad_value")
