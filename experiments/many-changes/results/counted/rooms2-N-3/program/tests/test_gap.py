import pytest

from helpers import OK, refused


def book(send, start, end, room="blue", people=1):
    return send("book", room=room, start=start, end=end, person="ann",
                people=people)


def set_gap(send, minutes, room="blue"):
    return send("set_gap", room=room, minutes=minutes)


def before(minutes):
    return {**OK, "before": minutes}


@pytest.fixture
def gapped(blue):
    """blue has a gap of 15 and booking 1 from 100 to 160."""
    set_gap(blue, 15)
    book(blue, 100, 160)
    return blue


def test_set_gap_answers_with_the_gap_until_then(blue):
    assert set_gap(blue, 15) == before(0)
    assert set_gap(blue, 0) == before(15)
    assert set_gap(blue, 5) == before(0)


@pytest.mark.parametrize("minutes", [-1, 1.5, 15.0, "15", None])
def test_bad_gap_changes_nothing(blue, minutes):
    set_gap(blue, 10)
    assert set_gap(blue, minutes) == refused("bad_value")
    assert set_gap(blue, 0) == before(10)


def test_order_of_errors(blue):
    assert set_gap(blue, -1, room="red") == refused("bad_value")
    assert set_gap(blue, 1, room="red") == refused("unknown_room")


@pytest.mark.parametrize("start, end", [
    (40, 86), (40, 100), (160, 200), (174, 200), (120, 130),
])
def test_booking_too_close_is_taken(gapped, start, end):
    assert book(gapped, start, end) == refused("taken")


@pytest.mark.parametrize("start, end", [(40, 85), (175, 200)])
def test_booking_may_leave_exactly_the_gap(gapped, start, end):
    assert book(gapped, start, end)["ok"]


def test_gap_holds_over_midnight(blue):
    set_gap(blue, 15)
    book(blue, 1400, 1440)
    assert book(blue, 1440, 1500) == refused("taken")
    assert book(blue, 1455, 1500)["ok"]


def test_gap_belongs_to_one_room(gapped):
    gapped("add_room", room="red", seats=4)
    book(gapped, 100, 160, room="red")
    assert book(gapped, 160, 200, room="red")["ok"]


def test_existing_bookings_stay(blue):
    book(blue, 0, 60)
    book(blue, 60, 120)
    set_gap(blue, 30)
    listed = blue("bookings", room="blue")["bookings"]
    assert [entry["booking"] for entry in listed] == [1, 2]


def test_move_keeps_the_gap(gapped):
    book(gapped, 300, 360)
    request = {"booking": 2, "room": "blue"}
    assert gapped("move", start=174, end=200, **request) == refused("taken")
    assert gapped("move", start=175, end=200, **request)["ok"]


def test_own_old_time_is_no_obstacle_for_the_gap(gapped):
    assert gapped("move", booking=1, room="blue", start=165, end=200)["ok"]


def test_too_small_and_outside_hours_come_before_taken(gapped):
    gapped("set_hours", open=100, close=1440)
    assert book(gapped, 90, 100, people=9) == refused("too_small")
    assert book(gapped, 90, 100) == refused("outside_hours")
