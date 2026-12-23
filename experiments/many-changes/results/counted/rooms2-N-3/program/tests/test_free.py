import pytest

from helpers import OK, refused

DAY = 1440


def book(send, start, end, room="blue"):
    return send("book", room=room, start=start, end=end, person="ann")


def free(send, **fields):
    return send("free", **{"room": "blue", **fields})


def stretches(*times):
    return {**OK, "free": [{"start": s, "end": e} for s, e in times]}


def test_empty_room_is_free_all_day(blue):
    assert free(blue, day=0) == stretches((0, DAY))
    assert free(blue, day=2) == stretches((2 * DAY, 3 * DAY))


def test_day_may_be_left_out(blue):
    book(blue, 0, 60)
    assert free(blue) == stretches((60, DAY))


def test_bookings_cut_the_opening_hours(blue):
    blue("set_hours", open=480, close=1080)
    book(blue, DAY + 600, DAY + 660)
    book(blue, DAY + 540, DAY + 600)
    assert free(blue, day=1) == stretches(
        (DAY + 480, DAY + 540), (DAY + 660, DAY + 1080)
    )
    assert free(blue, day=0) == stretches((480, 1080))


def test_gap_is_kept_free_around_bookings(blue):
    book(blue, 100, 160)
    book(blue, 180, 200)
    blue("set_gap", room="blue", minutes=15)
    assert free(blue) == stretches((0, 85), (215, DAY))


def test_gap_reaches_over_midnight(blue):
    blue("set_gap", room="blue", minutes=15)
    book(blue, DAY - 60, DAY)
    book(blue, 2 * DAY, 2 * DAY + 60)
    assert free(blue, day=1) == stretches((DAY + 15, 2 * DAY - 15))


def test_bookings_outside_new_hours(blue):
    book(blue, 0, 60)
    book(blue, 450, 500)
    book(blue, 1100, 1200)
    blue("set_hours", open=480, close=1080)
    blue("set_gap", room="blue", minutes=30)
    assert free(blue) == stretches((530, 1070))


def test_full_day_has_nothing_free(blue):
    book(blue, 0, DAY)
    assert free(blue) == stretches()


def test_other_rooms_do_not_matter(blue):
    blue("add_room", room="red", seats=1)
    book(blue, 0, 60, room="red")
    assert free(blue) == stretches((0, DAY))


def test_cancelled_booking_blocks_nothing(blue):
    book(blue, 0, 60)
    blue("cancel", booking=1)
    assert free(blue) == stretches((0, DAY))


def test_exactly_the_free_times_can_be_booked(blue):
    blue("set_hours", open=10, close=100)
    blue("set_gap", room="blue", minutes=5)
    book(blue, 40, 50)
    assert free(blue) == stretches((10, 35), (55, 100))
    assert book(blue, 34, 36) == refused("taken")
    assert book(blue, 54, 56) == refused("taken")
    assert book(blue, 10, 35)["ok"]


def test_first_shortens_the_list(blue):
    book(blue, 100, 160)
    assert free(blue, first=1) == stretches((0, 100))


@pytest.mark.parametrize("fields", [
    {"day": -1}, {"day": 1.0}, {"day": "0"}, {"day": None}, {"first": 0},
])
def test_bad_value_comes_before_unknown_room(blue, fields):
    assert free(blue, room="red", **fields) == refused("bad_value")


def test_unknown_room(blue):
    assert free(blue, room="red") == refused("unknown_room")
