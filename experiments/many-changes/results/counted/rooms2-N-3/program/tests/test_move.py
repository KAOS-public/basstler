import pytest

from helpers import move, refused


def book(send, start, end, room="blue", person="ann", people=1):
    return send("book", room=room, start=start, end=end, person=person,
                people=people)


def moved(minutes):
    return {"ok": True, "minutes": minutes}


def listed(send, room="blue"):
    return send("bookings", room=room)["bookings"]


@pytest.fixture
def two_rooms(blue):
    """blue (8 seats) and red (4 seats); booking 1 is in blue, 0 to 60."""
    blue("add_room", room="red", seats=4)
    book(blue, 0, 60, people=3)
    return blue


def test_move_keeps_number_person_and_people(two_rooms):
    assert move(two_rooms, 600, 690, room="red") == moved(90)
    assert listed(two_rooms) == []
    assert listed(two_rooms, "red") == [
        {"booking": 1, "start": 600, "end": 690, "person": "ann", "people": 3}
    ]


@pytest.mark.parametrize("start, end", [(0, 60), (30, 90), (0, 120)])
def test_own_old_time_is_no_obstacle(two_rooms, start, end):
    assert move(two_rooms, start, end) == moved(end - start)


def test_old_time_is_free_and_new_time_taken_afterwards(two_rooms):
    move(two_rooms, 100, 160)
    assert book(two_rooms, 100, 160) == refused("taken")
    assert book(two_rooms, 0, 60)["booking"] == 2


def test_minutes_of_the_person_over_all_rooms_and_times(two_rooms):
    assert book(two_rooms, 1440, 1450, room="red")["minutes"] == 70
    assert book(two_rooms, 100, 200, person="bob")["minutes"] == 100
    assert move(two_rooms, 300, 320) == moved(30)
    two_rooms("cancel", booking=2)
    assert move(two_rooms, 300, 325) == moved(25)


@pytest.mark.parametrize("changes, error", [
    ({"start": 60, "end": 60}, "bad_value"),
    ({"start": -1}, "bad_value"),
    ({"room": "green"}, "unknown_room"),
    ({"booking": 9}, "unknown_booking"),
    ({"booking": 1.0}, "unknown_booking"),
    ({"room": "red", "booking": 2}, "too_small"),
    ({"start": 400, "end": 460}, "outside_hours"),
    ({"start": 1430, "end": 1450}, "outside_hours"),
    ({"start": 630, "end": 690}, "taken"),
])
def test_refused_move_changes_nothing(two_rooms, changes, error):
    book(two_rooms, 600, 660, people=5)
    two_rooms("set_hours", open=480, close=1440)
    before = listed(two_rooms), listed(two_rooms, "red")
    request = {"booking": 1, "room": "blue", "start": 700, "end": 760}
    assert two_rooms("move", **{**request, **changes}) == refused(error)
    assert (listed(two_rooms), listed(two_rooms, "red")) == before


@pytest.mark.parametrize("changes, error", [
    ({"start": 5, "end": 5, "room": "green"}, "bad_value"),
    ({"room": "green", "booking": 9}, "unknown_room"),
    ({"booking": 9, "start": 0, "end": 2000}, "unknown_booking"),
    ({"room": "red", "start": 0, "end": 2000}, "too_small"),
    ({"start": 1400, "end": 1500}, "outside_hours"),
])
def test_order_of_errors(two_rooms, changes, error):
    book(two_rooms, 1400, 1440, people=5)
    request = {"booking": 2, "room": "blue", "start": 100, "end": 160}
    assert two_rooms("move", **{**request, **changes}) == refused(error)
