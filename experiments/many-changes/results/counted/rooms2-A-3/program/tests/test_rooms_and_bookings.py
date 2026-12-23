import pytest
from conftest import OK, refused


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=8)

    def book(start, end, room="blue", person="ann"):
        return send("book", room=room, start=start, end=end, person=person)

    return book


def listed(send, **fields):
    reply = send("bookings", room="blue", **fields)
    return [entry["booking"] for entry in reply["bookings"]]


def test_add_room_once(send):
    assert send("add_room", room="blue", seats=8) == OK
    assert send("add_room", room="blue", seats=8) == refused("exists")


def test_room_name_is_stripped_when_made(send):
    assert send("add_room", room="  blue \t", seats=8) == OK
    assert send("add_room", room="blue", seats=8) == refused("exists")
    assert send("bookings", room="blue") == {"ok": True, "bookings": []}
    assert send("bookings", room=" blue") == refused("unknown_room")


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_room_name(send, name):
    assert send("add_room", room=name, seats=8) == refused("bad_value")


def test_longest_room_name_after_stripping(send):
    assert send("add_room", room=" " + "a" * 12 + " ", seats=8) == OK


def test_bookings_are_numbered_and_sorted_by_start(send, blue):
    assert blue(600, 660) == {"ok": True, "booking": 1, "minutes": 60}
    assert blue(540, 600, person="bo") == {
        "ok": True, "booking": 2, "minutes": 60}
    assert send("bookings", room="blue") == {"ok": True, "bookings": [
        {"booking": 2, "start": 540, "end": 600, "person": "bo", "people": 1},
        {"booking": 1, "start": 600, "end": 660, "person": "ann", "people": 1},
    ]}


@pytest.mark.parametrize("start, end", [
    (540, 600), (500, 541), (599, 700), (550, 560), (500, 700)])
def test_overlap_is_taken(blue, start, end):
    blue(540, 600)
    assert blue(start, end) == refused("taken")


def test_refused_booking_uses_no_number(send, blue):
    blue(0, 10)
    blue(5, 15)
    assert blue(10, 20) == {"ok": True, "booking": 2, "minutes": 20}


def test_other_room_is_independent(send, blue):
    send("add_room", room="red", seats=8)
    blue(0, 10)
    assert blue(0, 10, room="red") == {
        "ok": True, "booking": 2, "minutes": 20}
    assert listed(send) == [1]


@pytest.mark.parametrize("start, end", [
    (-1, 10), (10, 10), (10, 9), (1.5, 10), (0, 10.5), ("0", 10),
    (0, None), (float("inf"), 10), (float("nan"), 10)])
def test_bad_times(blue, start, end):
    assert blue(start, end) == refused("bad_value")


def test_integral_float_is_a_whole_number(send, blue):
    blue(0.0, 10.0)
    assert '"start": 0,' in __import__("json").dumps(
        send("bookings", room="blue"))


def test_bad_value_comes_before_unknown_room(send, blue):
    assert blue(10, 5, room="red") == refused("bad_value")
    assert send("bookings", room="red", first=0) == refused("bad_value")
    assert blue(0, 5, room="red") == refused("unknown_room")


def test_cancel(send, blue):
    blue(0, 10)
    assert send("cancel", booking=1) == OK
    assert send("cancel", booking=1) == refused("unknown_booking")
    assert listed(send) == []
    assert blue(0, 10) == {"ok": True, "booking": 2, "minutes": 10}


@pytest.mark.parametrize("number", [7, 0, -1, "1", None, [1], {}])
def test_cancel_unknown_booking(send, blue, number):
    blue(0, 10)
    assert send("cancel", booking=number) == refused("unknown_booking")


@pytest.mark.parametrize("first, numbers", [
    (1, [1]), (2, [1, 2]), (9, [1, 2, 3]), (10**30, [1, 2, 3])])
def test_first(send, blue, first, numbers):
    for start in (0, 10, 20):
        blue(start, start + 10)
    assert listed(send, first=first) == numbers


@pytest.mark.parametrize("first", [0, -1, 1.5, "1", None])
def test_bad_first(send, blue, first):
    assert send("bookings", room="blue", first=first) == refused("bad_value")


@pytest.mark.parametrize("do", ["fly", "", None, 3, ["book"], {}])
def test_unknown_command(send, do):
    assert send(do, first=0) == refused("unknown_command")
