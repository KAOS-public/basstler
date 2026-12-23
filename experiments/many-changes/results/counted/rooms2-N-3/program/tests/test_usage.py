import pytest

from helpers import OK, refused

DAY = 1440
WEEK = 7 * DAY


@pytest.fixture
def hall(send):
    """blue, red and green; hall joins blue and red, wing red and green."""
    for room, seats in [("blue", 8), ("red", 4), ("green", 2)]:
        send("add_room", room=room, seats=seats)
    send("join", room="hall", parts=["blue", "red"])
    send("join", room="wing", parts=["red", "green"])
    return send


def book(send, room, start, end, **fields):
    return send("book", room=room, start=start, end=end, person="ann",
                **fields)


def used(send, **fields):
    answer = send("usage", **fields)
    assert set(answer) == {"ok", "rooms"}
    return [(entry["room"], entry["minutes"]) for entry in answer["rooms"]]


def test_no_rooms(send):
    assert send("usage", week=0) == {**OK, "rooms": []}


def test_every_room_is_listed_in_the_order_of_rooms(hall):
    assert used(hall, week=0) == [
        ("hall", 0), ("blue", 0), ("wing", 0), ("red", 0), ("green", 0)
    ]


def test_joined_room_counts_for_its_parts_only(hall):
    book(hall, "hall", 0, 60)
    assert dict(used(hall)) == {
        "hall": 60, "blue": 60, "red": 60, "wing": 0, "green": 0
    }


def test_part_does_not_count_for_the_joined_room(hall):
    book(hall, "red", 0, 30)
    book(hall, "red", 100, 120)
    assert dict(used(hall)) == {
        "hall": 0, "blue": 0, "red": 50, "wing": 0, "green": 0
    }


def test_bookings_from_before_the_join(blue):
    blue("add_room", room="red", seats=1)
    book(blue, "blue", 0, 60)
    blue("join", room="hall", parts=["blue", "red"])
    assert dict(used(blue)) == {"hall": 0, "blue": 60, "red": 0}


def test_only_the_week_asked_for(blue):
    book(blue, "blue", WEEK - 10, WEEK)
    book(blue, "blue", WEEK, WEEK + 20)
    book(blue, "blue", 2 * WEEK, 2 * WEEK + 30)
    assert used(blue, week=0) == [("blue", 10)]
    assert used(blue, week=1) == [("blue", 20)]
    assert used(blue, week=3) == [("blue", 0)]


def test_week_of_the_present_time_when_left_out(blue):
    book(blue, "blue", WEEK, WEEK + 20)
    assert used(blue) == [("blue", 0)]
    blue("now", time=WEEK + 500)
    assert used(blue) == [("blue", 20)]


def test_cancelled_waiting_and_blocked_do_not_count(blue):
    book(blue, "blue", 0, 60)
    book(blue, "blue", 0, 60, wait=True)
    blue("block", room="blue", start=100, end=200)
    assert used(blue) == [("blue", 60)]
    blue("cancel", booking=1)
    # The cancel let the waiting request become booking 2.
    assert used(blue) == [("blue", 60)]
    blue("cancel", booking=2)
    assert used(blue) == [("blue", 0)]


def test_first_shortens_the_list(hall):
    assert used(hall, first=2) == [("hall", 0), ("blue", 0)]


@pytest.mark.parametrize("fields", [
    {"week": -1}, {"week": 1.0}, {"week": "0"}, {"week": None}, {"first": 0},
])
def test_bad_value(blue, fields):
    assert blue("usage", **fields) == refused("bad_value")
