import pytest

from test_rooms import refused


@pytest.fixture
def rooms(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=4)


def book(send, start, end, room="blue", person="ann", people=1):
    return send("book", room=room, start=start, end=end, person=person,
                people=people)


def move(send, booking=1, room="red", start=600, end=660):
    return send("move", booking=booking, room=room, start=start, end=end)


def listed(send, room):
    return send("bookings", room=room)["bookings"]


def moved(minutes):
    return {"ok": True, "minutes": minutes}


def test_move_keeps_number_person_and_people(send, rooms):
    book(send, 0, 60, people=3)
    assert move(send) == moved(60)
    assert listed(send, "blue") == []
    assert listed(send, "red") == [
        {"booking": 1, "start": 600, "end": 660, "person": "ann", "people": 3}
    ]


def test_own_old_time_is_no_obstacle(send, rooms):
    book(send, 600, 660)
    assert move(send, room="blue", start=630, end=720) == moved(90)
    assert move(send, room="blue", start=630, end=720) == moved(90)


def test_move_uses_no_number(send, rooms):
    book(send, 0, 60)
    move(send)
    assert book(send, 0, 60)["booking"] == 2


@pytest.mark.parametrize("fields,error", [
    ({"start": 660}, "bad_value"),
    ({"start": 1.5}, "bad_value"),
    ({"start": 5, "end": 5, "room": "none"}, "bad_value"),
    ({"room": "none"}, "unknown_room"),
    ({"room": "none", "booking": 9}, "unknown_room"),
    ({"booking": 9}, "unknown_booking"),
    ({"booking": True}, "unknown_booking"),
    ({"booking": [1]}, "unknown_booking"),
    ({"start": 0, "end": 60}, "outside_hours"),
    ({"start": 700, "end": 760}, "taken"),
])
def test_refused_move_changes_nothing(send, rooms, fields, error):
    book(send, 500, 560)
    book(send, 700, 760, room="red")
    send("set_hours", open=480, close=1080)
    before = listed(send, "blue"), listed(send, "red")
    assert move(send, **fields) == refused(error)
    assert (listed(send, "blue"), listed(send, "red")) == before


def test_too_small_comes_before_outside_hours(send, rooms):
    book(send, 500, 560, people=5)
    send("set_hours", open=480, close=1080)
    assert move(send, start=0, end=60) == refused("too_small")
    assert listed(send, "blue")[0]["start"] == 500


def test_minutes_are_those_of_the_person_over_all_rooms_and_days(send, rooms):
    assert book(send, 0, 60)["minutes"] == 60
    assert book(send, 0, 100, room="red", person="bob")["minutes"] == 100
    assert book(send, 1440, 1470, room="red")["minutes"] == 90
    assert move(send, booking=1, start=600, end=610) == moved(40)
    send("cancel", booking=3)
    assert book(send, 0, 5)["minutes"] == 15


@pytest.mark.parametrize("person", [["ann", "bob"], {"name": "ann"}])
def test_minutes_of_a_person_that_does_not_hash(send, rooms, person):
    book(send, 0, 60, person=person)
    assert move(send) == moved(60)


def test_minutes_count_each_person_once(send, rooms):
    book(send, 0, 60)
    book(send, 60, 90)
    book(send, 90, 100, person="bob")
    store_minutes = send.store.minutes_of_persons
    assert store_minutes([1, 2]) == 90
    assert store_minutes([1, 2, 3]) == 100
