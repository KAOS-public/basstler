import pytest

from helpers import refused


def book(send, start, end, room="blue", person="ann", people=1, **fields):
    return send("book", room=room, start=start, end=end, person=person,
                people=people, **fields)


def swap(send, first=1, second=2):
    return send("swap", first=first, second=second)


def entry(booking, start, end, person, people=1):
    return {"booking": booking, "start": start, "end": end, "person": person,
            "people": people}


def listed(send, room="blue"):
    return send("bookings", room=room)["bookings"]


def state(send):
    return (listed(send), listed(send, "red"),
            send("messages", person="ann"), send("messages", person="bob"))


@pytest.fixture
def rooms(blue):
    """The rooms blue (8 seats) and red (4 seats)."""
    blue("add_room", room="red", seats=4)
    return blue


@pytest.fixture
def two(rooms):
    """Booking 1: ann in blue, 0 to 60. Booking 2: bob in red, 100 to 220."""
    book(rooms, 0, 60, people=3)
    book(rooms, 100, 220, room="red", person="bob", people=2)
    return rooms


def test_rooms_and_times_are_exchanged(two):
    assert swap(two) == {"ok": True, "minutes": 180}
    assert listed(two) == [entry(2, 0, 60, "bob", 2)]
    assert listed(two, "red") == [entry(1, 100, 220, "ann", 3)]


def test_minutes_count_one_person_once(rooms):
    book(rooms, 0, 60)
    book(rooms, 60, 180)
    assert swap(rooms) == {"ok": True, "minutes": 180}


def test_both_get_a_moved_message_by_number(rooms):
    book(rooms, 0, 60)
    book(rooms, 100, 160, room="red")
    swap(rooms, 2, 1)
    sent = rooms("messages", person="ann")["messages"][2:]
    assert [(m["kind"], m["booking"], m["room"], m["start"]) for m in sent] == [
        ("moved", 1, "red", 100),
        ("moved", 2, "blue", 0),
    ]


def test_old_places_are_no_obstacle_for_overlapping_times(two):
    two("move", booking=2, room="red", start=30, end=90)
    assert swap(two)["ok"]


def test_series_stays(rooms):
    rooms("book_series", room="blue", start=0, end=60, person="ann",
          every=1, times=1)
    book(rooms, 100, 160, room="red")
    swap(rooms)
    assert rooms("cancel_series", series=1) == {"ok": True, "cancelled": 1}
    assert listed(rooms, "red") == []


@pytest.mark.parametrize("first, second, error", [
    (1, 1, "bad_value"),
    (9, 9, "bad_value"),
    (1, 9, "unknown_booking"),
    (9, 1, "unknown_booking"),
    (1.0, 2, "unknown_booking"),
])
def test_wrong_numbers(two, first, second, error):
    assert swap(two, first, second) == refused(error)


@pytest.mark.parametrize("do, fields, error", [
    ("set_hours", {"open": 60, "close": 1440}, "outside_hours"),
    ("set_quota", {"person": "ann", "minutes": 100}, "over_quota"),
    ("set_quota", {"person": "bob", "minutes": 59}, "over_quota"),
])
def test_rules_hold_for_both_places(two, do, fields, error):
    two(do, **fields)
    before = state(two)
    assert swap(two) == refused(error)
    assert swap(two, 2, 1) == refused(error)
    assert state(two) == before


@pytest.mark.parametrize("first, second", [(1, 2), (2, 1)])
def test_first_error_of_both_places_is_answered(rooms, first, second):
    book(rooms, 0, 60, people=5)
    book(rooms, 100, 160, room="red")
    rooms("set_hours", open=60, close=1440)
    assert swap(rooms, first, second) == refused("too_small")


def test_gap_to_a_third_booking(two):
    book(two, 250, 300, room="red")
    two("set_gap", room="red", minutes=200)
    assert swap(two) == refused("taken")


@pytest.mark.parametrize("gap, ok", [(40, True), (41, False)])
def test_gap_between_the_two_new_places(rooms, gap, ok):
    book(rooms, 0, 60)
    book(rooms, 100, 160)
    rooms("set_gap", room="blue", minutes=gap)
    assert swap(rooms)["ok"] is ok


def test_quota_counts_both_in_their_new_weeks(rooms):
    week = 7 * 1440
    book(rooms, 0, 60)
    book(rooms, week, week + 120)
    rooms("set_quota", person="ann", minutes=120)
    assert swap(rooms)["ok"]
