import pytest

from helpers import OK, refused


def book(send, start, end, room="blue", person="ann"):
    return send("book", room=room, start=start, end=end, person=person)


def numbers(send, **fields):
    listed = send("bookings", room="blue", **fields)["bookings"]
    return [entry["booking"] for entry in listed]


def test_book_and_list_sorted_by_start(blue):
    assert book(blue, 600, 660, person="bob") == {
        "ok": True, "booking": 1, "minutes": 60}
    assert book(blue, 540, 600) == {"ok": True, "booking": 2, "minutes": 60}
    assert blue("bookings", room="blue") == {"ok": True, "bookings": [
        {"booking": 2, "start": 540, "end": 600, "person": "ann",
         "people": 1},
        {"booking": 1, "start": 600, "end": 660, "person": "bob",
         "people": 1},
    ]}


@pytest.mark.parametrize(
    "start, end",
    [(540, 600), (500, 541), (599, 700), (550, 560), (500, 700)],
)
def test_overlap_is_taken(blue, start, end):
    book(blue, 540, 600)
    assert book(blue, start, end) == refused("taken")


@pytest.mark.parametrize("start, end", [(500, 540), (600, 700)])
def test_touching_is_allowed(blue, start, end):
    book(blue, 540, 600)
    assert book(blue, start, end)["ok"]


def test_rooms_are_independent_and_share_numbering(blue):
    blue("add_room", room="red", seats=8)
    assert book(blue, 0, 10)["booking"] == 1
    assert book(blue, 0, 10, room="red")["booking"] == 2
    assert numbers(blue) == [1]


def test_refused_booking_uses_no_number(blue):
    book(blue, 0, 10)
    book(blue, 0, 10)
    assert book(blue, 10, 20)["booking"] == 2


@pytest.mark.parametrize(
    "start, end",
    [(-1, 5), (5, 5), (6, 5), (1.5, 5), (1, 5.0), ("1", 5), (1, None)],
)
def test_bad_times(blue, start, end):
    assert book(blue, start, end) == refused("bad_value")


def test_bad_value_comes_before_unknown_room(send):
    assert book(send, 5, 5) == refused("bad_value")
    assert book(send, 0, 5) == refused("unknown_room")


def test_bookings_of_unknown_room(send):
    assert send("bookings", room="blue") == refused("unknown_room")


def test_cancel_frees_the_time_but_not_the_number(blue):
    book(blue, 0, 10)
    assert blue("cancel", booking=1) == OK
    assert numbers(blue) == []
    assert blue("cancel", booking=1) == refused("unknown_booking")
    assert book(blue, 0, 10)["booking"] == 2


@pytest.mark.parametrize("number", [0, 2, -1, 1.0, "1", [1]])
def test_cancel_unknown_booking(blue, number):
    book(blue, 0, 10)
    assert blue("cancel", booking=number) == refused("unknown_booking")
    assert numbers(blue) == [1]


@pytest.mark.parametrize(
    "first, expected", [(1, [1]), (2, [1, 2]), (9, [1, 2, 3])]
)
def test_first_shortens_the_list(blue, first, expected):
    for start in (0, 10, 20):
        book(blue, start, start + 10)
    assert numbers(blue, first=first) == expected


@pytest.mark.parametrize("first", [0, -1, 1.5, "1", None])
def test_bad_first(blue, first):
    answer = blue("bookings", room="blue", first=first)
    assert answer == refused("bad_value")


def test_bad_first_comes_before_unknown_room(send):
    assert send("bookings", room="red", first=0) == refused("bad_value")


def test_first_means_nothing_to_commands_without_a_list(send):
    assert send("add_room", room="blue", seats=8, first=0) == OK


def book_people(send, people, room="blue", start=0):
    return send("book", room=room, start=start, end=start + 10,
                person="ann", people=people)


def test_people_up_to_the_seats_are_listed(blue):
    assert book_people(blue, 8)["ok"]
    assert blue("bookings", room="blue")["bookings"][0]["people"] == 8


def test_more_people_than_seats_is_too_small(blue):
    assert book_people(blue, 9) == refused("too_small")
    assert numbers(blue) == []
    assert book_people(blue, 1)["booking"] == 1


@pytest.mark.parametrize("people", [0, -1, 1.5, "1", None])
def test_bad_people(blue, people):
    assert book_people(blue, people) == refused("bad_value")


def test_order_of_errors_around_too_small(blue):
    book_people(blue, 1)
    assert book_people(blue, 9) == refused("too_small")
    assert book_people(blue, 9, room="red") == refused("unknown_room")
    assert book_people(blue, 0, room="red") == refused("bad_value")
