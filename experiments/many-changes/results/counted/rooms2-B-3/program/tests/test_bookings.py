import pytest

from test_rooms import OK, refused


def book(run, start, end, room="blue", person="ann"):
    return run("book", room=room, start=start, end=end, person=person)


def numbers(answer):
    return [entry["booking"] for entry in answer["bookings"]]


def test_book_and_list_sorted_by_start(blue):
    assert book(blue, 600, 660, person="bob") == {"ok": True, "booking": 1, "minutes": 60}
    assert book(blue, 540, 600) == {"ok": True, "booking": 2, "minutes": 60}
    assert blue("bookings", room="blue") == {"ok": True, "bookings": [
        {"booking": 2, "start": 540, "end": 600, "person": "ann", "people": 1},
        {"booking": 1, "start": 600, "end": 660, "person": "bob", "people": 1},
    ]}


@pytest.mark.parametrize("start,end", [
    (540, 600), (500, 541), (599, 700), (550, 560), (500, 700)])
def test_overlap_is_taken(blue, start, end):
    book(blue, 540, 600)
    assert book(blue, start, end) == refused("taken")


def test_other_room_is_free(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 540, 600)
    assert book(blue, 540, 600, room="red")["ok"]
    assert numbers(blue("bookings", room="red")) == [2]


def test_refused_booking_uses_no_number(blue):
    book(blue, 0, 10)
    book(blue, 0, 10)
    assert book(blue, 10, 20)["booking"] == 2


def test_cancel_frees_the_time_and_keeps_the_number_used(blue):
    book(blue, 0, 10)
    assert blue("cancel", booking=1) == OK
    assert blue("cancel", booking=1) == refused("unknown_booking")
    assert book(blue, 0, 10)["booking"] == 2


@pytest.mark.parametrize("number", [0, 7, 1.5, "1", None, [1], {}])
def test_unknown_booking(blue, number):
    book(blue, 0, 10)
    assert blue("cancel", booking=number) == refused("unknown_booking")


@pytest.mark.parametrize("start,end", [
    (-1, 10), (10, 10), (10, 9), (1.5, 10), (0, "10"), (None, 10),
    (0, float("inf"))])
def test_bad_times_come_before_unknown_room(run, start, end):
    assert book(run, start, end) == refused("bad_value")


def test_whole_float_is_a_whole_number(blue):
    book(blue, 0.0, 10.0)
    entry = blue("bookings", room="blue")["bookings"][0]
    assert (repr(entry["start"]), repr(entry["end"])) == ("0", "10")


@pytest.mark.parametrize("command", ["book", "bookings"])
def test_unknown_room(run, command):
    answer = run(command, room="x", start=0, end=1, person="ann")
    assert answer == refused("unknown_room")


def test_first_cuts_the_list(blue):
    book(blue, 20, 30)
    book(blue, 0, 10)
    assert numbers(blue("bookings", room="blue", first=1)) == [2]
    assert numbers(blue("bookings", room="blue", first=9)) == [2, 1]


@pytest.mark.parametrize("first", [0, -1, 1.5, "1", None])
def test_bad_first_comes_before_unknown_room(run, first):
    assert run("bookings", room="x", first=first) == refused("bad_value")


def test_first_is_ignored_by_commands_that_write(run):
    assert run("add_room", room="blue", seats=8, first=0) == OK
