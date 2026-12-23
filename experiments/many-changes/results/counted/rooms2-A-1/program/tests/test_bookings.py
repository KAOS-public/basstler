import pytest

from test_rooms import OK, refused


@pytest.fixture
def book(send):
    send("add_room", room="blue", seats=8)

    def book_span(start, end, room="blue", person="ann"):
        return send("book", room=room, start=start, end=end, person=person)

    return book_span


def numbers(answer):
    return [entry["booking"] for entry in answer["bookings"]]


def test_booking_numbers_count_up_and_skip_nothing(book):
    assert book(540, 600) == {"ok": True, "booking": 1, "minutes": 60}
    assert book(540, 600) == refused("taken")
    assert book(600, 660) == {"ok": True, "booking": 2, "minutes": 120}


@pytest.mark.parametrize("start,end", [(540, 600), (500, 541), (599, 700),
                                       (550, 560), (500, 700)])
def test_overlap_is_taken(book, start, end):
    book(540, 600)
    assert book(start, end) == refused("taken")


def test_touching_and_other_room_are_free(send, book):
    send("add_room", room="red", seats=8)
    book(540, 600)
    assert book(480, 540)["ok"]
    assert book(600, 601)["ok"]
    assert book(540, 600, room="red")["ok"]


@pytest.mark.parametrize("start,end", [(-1, 5), (5, 5), (6, 5), (1.5, 5),
                                       (1, 5.0), ("1", 5), (1, None)])
def test_bad_times(book, start, end):
    assert book(start, end) == refused("bad_value")


def test_bad_value_comes_before_unknown_room(book):
    assert book(5, 5, room="none") == refused("bad_value")
    assert book(1, 5, room="none") == refused("unknown_room")


def test_bookings_are_sorted_by_start(send, book):
    book(600, 660, person="bob")
    book(0, 60)
    assert send("bookings", room="blue") == {"ok": True, "bookings": [
        {"booking": 2, "start": 0, "end": 60, "person": "ann",
         "people": 1},
        {"booking": 1, "start": 600, "end": 660, "person": "bob",
         "people": 1},
    ]}


def test_cancel_frees_the_time(send, book):
    book(540, 600)
    assert send("cancel", booking=1) == OK
    assert send("cancel", booking=1) == refused("unknown_booking")
    assert book(540, 600) == {"ok": True, "booking": 2, "minutes": 60}
    assert numbers(send("bookings", room="blue")) == [2]


@pytest.mark.parametrize("number", [7, 0, "1", 1.0, True, [1], {}, None])
def test_cancel_unknown_booking(send, book, number):
    book(540, 600)
    assert send("cancel", booking=number) == refused("unknown_booking")


@pytest.mark.parametrize("first,expected", [(1, [2]), (2, [2, 1]),
                                            (10**30, [2, 1])])
def test_first_shortens_the_list(send, book, first, expected):
    book(600, 660)
    book(0, 60)
    assert numbers(send("bookings", room="blue", first=first)) == expected


@pytest.mark.parametrize("first", [0, -1, 1.5, "1", None])
def test_bad_first_comes_before_unknown_room(send, first):
    answer = send("bookings", room="none", first=first)
    assert answer == refused("bad_value")


def test_bookings_of_unknown_room(send):
    assert send("bookings", room="none") == refused("unknown_room")


@pytest.mark.parametrize("do", ["fly", "", 5, ["book"], None])
def test_unknown_command(send, do):
    assert send(do, first=0) == refused("unknown_command")
