import pytest

from helpers import OK, move, refused

DAY = 1440


def book(send, start=600, end=660, room="blue", person="ann", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def plan(send, **fields):
    return send("plan", **fields)


def listed(send, field="booking", **fields):
    return [entry[field] for entry in plan(send, **fields)["bookings"]]


def test_entry_has_all_fields(blue):
    book(blue, people=3)
    entry = {
        "booking": 1, "room": "blue", "start": 600, "end": 660,
        "person": "ann", "people": 3, "confirmed": False,
    }
    assert plan(blue, day=0) == {**OK, "bookings": [entry]}


def test_day_without_bookings(send):
    assert plan(send, day=0) == {**OK, "bookings": []}


def test_only_bookings_of_that_day(blue):
    book(blue, DAY - 60, DAY)
    book(blue, DAY, DAY + 60)
    book(blue, 2 * DAY, 2 * DAY + 60)
    assert listed(blue, day=0) == [1]
    assert listed(blue, day=1) == [2]


def test_day_left_out_is_that_of_now(blue):
    book(blue, DAY + 600, DAY + 660)
    blue("now", time=DAY + 700)
    assert listed(blue) == [1]


def test_sorted_by_start_then_by_the_order_of_rooms(blue):
    blue("add_room", room="red", seats=20)
    blue("add_room", room="aqua", seats=8)
    book(blue, 600, 660)
    book(blue, 600, 660, room="aqua")
    book(blue, 600, 660, room="red")
    book(blue, 300, 360)
    assert listed(blue) == [4, 3, 2, 1]


def test_joined_room_is_listed_once(blue):
    blue("add_room", room="red", seats=2)
    blue("join", room="hall", parts=["blue", "red"])
    book(blue, room="hall")
    assert listed(blue, "room") == ["hall"]


def test_confirmed_follows_confirm_and_move(blue):
    book(blue)
    blue("confirm", booking=1)
    assert listed(blue, "confirmed") == [True]
    move(blue, 700, 760)
    assert listed(blue, "confirmed") == [False]


def test_first_shortens_the_list(blue):
    book(blue, 600, 660)
    book(blue, 300, 360)
    assert listed(blue, first=1) == [2]


@pytest.mark.parametrize("fields", [
    {"day": -1}, {"day": 1.5}, {"day": None}, {"first": 0},
])
def test_bad_values(send, fields):
    assert plan(send, **fields) == refused("bad_value")
