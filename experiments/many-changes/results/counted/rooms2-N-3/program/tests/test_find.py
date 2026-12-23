import pytest

from helpers import OK, refused

DAY = 1440


def find(send, people=1, minutes=60, **fields):
    return send("find", people=people, minutes=minutes, **fields)


def found(room, start):
    return {**OK, "room": room, "start": start}


def book(send, start, end, room="blue", **fields):
    return send(
        "book", room=room, start=start, end=end, person="ann", **fields
    )


def test_day_may_be_left_out_or_given(blue):
    assert find(blue) == found("blue", 0)
    assert find(blue, day=2) == found("blue", 2 * DAY)


def test_earliest_stretch_that_is_long_enough(blue):
    blue("set_hours", open=480, close=1080)
    book(blue, 530, 600)
    assert find(blue, minutes=50) == found("blue", 480)
    assert find(blue, minutes=51) == found("blue", 600)


def test_gap_and_blocks_count(blue):
    blue("set_gap", room="blue", minutes=15)
    book(blue, 60, 120)
    blue("block", room="blue", start=150, end=200)
    assert find(blue, minutes=46) == found("blue", 215)


def test_earlier_time_wins_over_larger_room(blue):
    blue("add_room", room="red", seats=20)
    book(blue, 0, 60, room="red")
    assert find(blue) == found("blue", 0)


@pytest.mark.parametrize("name, seats, first", [
    ("red", 2, "blue"),
    ("red", 9, "red"),
    ("aqua", 8, "aqua"),
    ("red", 8, "blue"),
])
def test_same_time_takes_first_room_of_lists(blue, name, seats, first):
    blue("add_room", room=name, seats=seats)
    assert find(blue) == found(first, 0)


def test_room_needs_enough_seats(blue):
    blue("add_room", room="red", seats=2)
    assert find(blue, people=3) == found("blue", 0)
    assert find(blue, people=8) == found("blue", 0)
    assert find(blue, people=9) == refused("nothing_free")


def test_no_rooms(send):
    assert find(send) == refused("nothing_free")


def test_too_long_for_the_day(blue):
    assert find(blue, minutes=DAY) == found("blue", 0)
    assert find(blue, minutes=DAY + 1) == refused("nothing_free")


def test_quota_does_not_matter(blue):
    blue("set_quota", person="ann", minutes=0)
    assert find(blue, person="ann") == found("blue", 0)


def test_find_books_nothing(blue):
    find(blue)
    assert blue("bookings", room="blue") == {**OK, "bookings": []}


@pytest.mark.parametrize("fields", [
    {"people": 0}, {"people": 1.0}, {"people": "1"}, {"minutes": 0},
    {"minutes": 1.5}, {"minutes": None}, {"day": -1}, {"day": None},
])
def test_bad_value_comes_before_nothing_free(send, fields):
    assert find(send, **fields) == refused("bad_value")
