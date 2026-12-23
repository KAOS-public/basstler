import pytest

DAY = 1440


def refused(code):
    return {"ok": False, "error": code}


def moved(minutes):
    return {"ok": True, "minutes": minutes}


def book(ask, start, end, room="blue", person="ann", **fields):
    return ask(
        "book", room=room, start=start, end=end, person=person, **fields
    )


def move(ask, start=600, end=660, room="red", booking=1):
    return ask("move", booking=booking, room=room, start=start, end=end)


def listed(ask, room):
    return ask("bookings", room=room)["bookings"]


@pytest.fixture
def two_rooms(blue):
    """"blue" (8 seats) holds booking 1 of 3 people; "red" (4) is empty."""
    blue("add_room", room="red", seats=4)
    book(blue, 540, 600, people=3)
    return blue


def state(ask):
    return listed(ask, "blue"), listed(ask, "red")


def test_move_keeps_number_person_and_people(two_rooms):
    assert move(two_rooms, 600, 690) == moved(90)
    assert listed(two_rooms, "blue") == []
    assert listed(two_rooms, "red") == [
        {"booking": 1, "start": 600, "end": 690, "person": "ann", "people": 3},
    ]
    assert book(two_rooms, 540, 600)["booking"] == 2


@pytest.mark.parametrize("start, end", [(540, 600), (570, 630), (500, 700)])
def test_own_old_time_is_no_obstacle(two_rooms, start, end):
    assert move(two_rooms, start, end, room="blue") == moved(end - start)
    assert [b["start"] for b in listed(two_rooms, "blue")] == [start]


def test_whole_floats_are_whole_numbers(two_rooms):
    assert move(two_rooms, 600.0, 660.0, booking=1.0) == moved(60)
    entry = listed(two_rooms, "red")[0]
    assert (entry["booking"], entry["start"]) == (1, 600)


@pytest.mark.parametrize("fields, code", [
    ({"start": -1}, "bad_value"),
    ({"end": 600}, "bad_value"),
    ({"end": 10, "room": "none", "booking": 9}, "bad_value"),
    ({"room": "none", "booking": 9}, "unknown_room"),
    ({"booking": 9}, "unknown_booking"),
    ({"booking": "1"}, "unknown_booking"),
    ({"booking": True}, "unknown_booking"),
    ({"booking": [1]}, "unknown_booking"),
    ({"start": DAY - 1, "end": DAY + 1}, "outside_hours"),
])
def test_refused_move_changes_nothing(two_rooms, fields, code):
    old = state(two_rooms)
    assert move(two_rooms, **fields) == refused(code)
    assert state(two_rooms) == old


def test_rules_of_a_new_booking_hold(two_rooms):
    book(two_rooms, 600, 660, room="red", person="bob")
    book(two_rooms, 700, 760, people=5)
    old = state(two_rooms)
    assert move(two_rooms, 630, 690) == refused("taken")
    assert move(two_rooms, booking=3) == refused("too_small")
    two_rooms("set_hours", open=480, close=720)
    assert move(two_rooms, 0, 60) == refused("outside_hours")
    assert state(two_rooms) == old


def test_minutes_are_the_persons_over_all_rooms_and_times(two_rooms):
    assert book(two_rooms, DAY, DAY + 30, room="red")["minutes"] == 90
    assert book(two_rooms, 0, 500, person="bob")["minutes"] == 500
    assert move(two_rooms, 600, 620) == moved(50)


def test_cancelled_bookings_do_not_count(two_rooms):
    two_rooms("cancel", booking=1)
    assert book(two_rooms, 0, 10)["minutes"] == 10


def test_true_cancels_nothing(two_rooms):
    assert two_rooms("cancel", booking=True) == refused("unknown_booking")
    assert len(listed(two_rooms, "blue")) == 1
