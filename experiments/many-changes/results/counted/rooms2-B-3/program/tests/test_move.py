import pytest

from test_rooms import OK, refused

DAY = 1440


@pytest.fixture
def two(blue):
    """Rooms `blue` (8 seats) and `red` (2), and booking 1 in `blue`."""
    blue("add_room", room="red", seats=2)
    blue("book", room="blue", start=600, end=660, person="ann", people=2)
    return blue


def move(run, booking=1, room="red", start=600, end=660, **fields):
    return run("move", booking=booking, room=room, start=start, end=end,
               **fields)


def book(run, start, end, room="blue", person="ann", **fields):
    return run("book", room=room, start=start, end=end, person=person,
               **fields)


def listed(run, room):
    return run("bookings", room=room)["bookings"]


def test_move_keeps_number_person_and_people(two):
    answer = move(two, start=700, end=730, person="bob", people=1)
    assert answer == {**OK, "minutes": 30}
    assert listed(two, "blue") == []
    assert listed(two, "red") == [{"booking": 1, "start": 700, "end": 730,
                                   "person": "ann", "people": 2}]
    assert book(two, 600, 660)["booking"] == 2


def test_own_old_time_is_no_obstacle(two):
    assert move(two, room="blue", start=630, end=690)["ok"]
    assert move(two, room="blue", start=630, end=690)["ok"]


def test_another_booking_is_an_obstacle(two):
    book(two, 660, 700)
    assert move(two, room="blue", start=630, end=661) == refused("taken")
    assert move(two, room="blue", start=630, end=660)["ok"]


@pytest.mark.parametrize("fields,error", [
    ({"start": 10, "end": 10, "room": "x", "booking": 9}, "bad_value"),
    ({"room": "x", "booking": 9}, "unknown_room"),
    ({"booking": 9}, "unknown_booking"),
    ({"booking": "1"}, "unknown_booking"),
    ({"start": DAY - 1, "end": DAY + 1}, "outside_hours"),
])
def test_refused_move_changes_nothing(two, fields, error):
    before = listed(two, "blue")
    assert move(two, **fields) == refused(error)
    assert listed(two, "blue") == before
    assert listed(two, "red") == []


def test_order_of_the_errors_of_the_new_place(two):
    two("set_hours", open=480, close=1080)
    book(two, 500, 600, room="red")
    two("add_room", room="tiny", seats=1)
    assert move(two, room="tiny", start=0, end=10) == refused("too_small")
    assert move(two, start=470, end=510) == refused("outside_hours")
    assert move(two, start=500, end=510) == refused("taken")


def test_booking_outside_new_hours_can_be_moved_into_them(two):
    two("set_hours", open=700, close=800)
    assert move(two, start=700, end=800)["ok"]


def test_minutes_count_the_person_over_all_rooms_and_times(two):
    assert book(two, DAY, DAY + 100)["minutes"] == 160
    assert book(two, 0, 5, person="bob")["minutes"] == 5
    assert book(two, 10, 15, person="Ann")["minutes"] == 5
    assert move(two, start=0, end=20)["minutes"] == 120
    two("cancel", booking=2)
    assert book(two, 100, 101, room="red")["minutes"] == 21
