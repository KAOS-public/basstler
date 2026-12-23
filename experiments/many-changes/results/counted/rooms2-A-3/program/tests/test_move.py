import pytest
from conftest import OK, refused


@pytest.fixture
def rooms(send):
    """Booking 1 (ann, 4 people) in blue and booking 2 (bo) in red."""
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=4)
    send("add_room", room="tiny", seats=2)
    send("book", room="blue", start=600, end=660, person="ann", people=4)
    send("book", room="red", start=600, end=660, person="bo")


def move(send, booking=1, room="blue", start=700, end=730):
    return send("move", booking=booking, room=room, start=start, end=end)


def state(send):
    return [send("bookings", room=room) for room in ("blue", "red", "tiny")]


def test_move_keeps_number_person_and_people(send, rooms):
    assert move(send, room="red") == {"ok": True, "minutes": 30}
    assert send("bookings", room="blue")["bookings"] == []
    assert send("bookings", room="red")["bookings"][1] == {
        "booking": 1, "start": 700, "end": 730, "person": "ann", "people": 4}


@pytest.mark.parametrize("start, end", [(600, 660), (630, 690), (590, 670)])
def test_own_old_time_is_no_obstacle(send, rooms, start, end):
    assert move(send, start=start, end=end) == {
        "ok": True, "minutes": end - start}


def test_integral_float_names_the_booking(send, rooms):
    assert move(send, booking=1.0)["ok"]
    assert send("cancel", booking=1) == OK


@pytest.mark.parametrize("fields, error", [
    ({"start": 700, "end": 700, "room": "green"}, "bad_value"),
    ({"room": "green", "booking": 9}, "unknown_room"),
    ({"booking": 9, "room": "tiny"}, "unknown_booking"),
    ({"booking": "1"}, "unknown_booking"),
    ({"booking": [1]}, "unknown_booking"),
    ({"room": "tiny", "start": 0, "end": 10}, "too_small"),
    ({"start": 0, "end": 10}, "outside_hours"),
    ({"room": "red", "start": 630, "end": 690}, "taken")])
def test_refused_move_changes_nothing(send, rooms, fields, error):
    send("set_hours", open=480, close=1080)
    before = state(send)
    assert move(send, **fields) == refused(error)
    assert state(send) == before


def test_move_uses_no_number(send, rooms):
    move(send)
    assert send("book", room="blue", start=0, end=10,
                person="cy")["booking"] == 3


def test_minutes_cover_all_rooms_and_times_of_the_person(send, rooms):
    reply = send("book", room="red", start=2000, end=2005, person="ann")
    assert reply == {"ok": True, "booking": 3, "minutes": 65}
    assert move(send, end=800) == {"ok": True, "minutes": 105}
    send("cancel", booking=3)
    assert move(send) == {"ok": True, "minutes": 30}


def test_person_that_cannot_be_hashed(send, rooms):
    reply = send("book", room="blue", start=0, end=10, person=["cy"])
    assert reply == {"ok": True, "booking": 3, "minutes": 10}
