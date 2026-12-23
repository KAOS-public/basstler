import pytest

from test_rooms import OK, refused

DAY = 1440


def book(run, start, end, room="blue"):
    return run("book", room=room, start=start, end=end, person="ann")


def set_gap(run, minutes, room="blue"):
    return run("set_gap", room=room, minutes=minutes)


@pytest.fixture
def gapped(blue):
    """`blue` with booking 1 from 600 to 660 and a gap of 15."""
    book(blue, 600, 660)
    set_gap(blue, 15)
    return blue


def test_set_gap_answers_the_gap_before(blue):
    assert set_gap(blue, 15.0) == {**OK, "before": 0}
    assert repr(set_gap(blue, 0)["before"]) == "15"


@pytest.mark.parametrize("minutes", [-1, 1.5, "5", None, float("inf")])
def test_bad_gap_changes_nothing(gapped, minutes):
    assert set_gap(gapped, minutes) == refused("bad_value")
    assert set_gap(gapped, 0)["before"] == 15


def test_room_of_the_gap_must_exist(blue):
    assert set_gap(blue, 5, room=" blue ") == refused("unknown_room")
    assert set_gap(blue, -1, room="red") == refused("bad_value")


@pytest.mark.parametrize("start,end", [
    (500, 586), (500, 600), (660, 700), (674, 700)])
def test_too_close_is_taken(gapped, start, end):
    assert book(gapped, start, end) == refused("taken")


@pytest.mark.parametrize("start,end", [(500, 585), (675, 700)])
def test_exactly_the_gap_is_enough(gapped, start, end):
    assert book(gapped, start, end)["booking"] == 2


def test_gap_counts_across_days(blue):
    set_gap(blue, 15)
    book(blue, DAY - 60, DAY)
    assert book(blue, DAY, DAY + 60) == refused("taken")


def test_gap_belongs_to_one_room(gapped):
    gapped("add_room", room="red", seats=2)
    book(gapped, 600, 660, room="red")
    assert book(gapped, 660, 700, room="red")["ok"]


def test_existing_close_bookings_stay(blue):
    book(blue, 600, 660)
    book(blue, 660, 700)
    set_gap(blue, 15)
    assert len(blue("bookings", room="blue")["bookings"]) == 2


def test_move_keeps_the_gap_but_not_to_itself(gapped):
    book(gapped, 700, 730)

    def move(start, end):
        return gapped("move", booking=1, room="blue", start=start, end=end)

    assert move(626, 686) == refused("taken")
    assert move(625, 685)["ok"]


def test_move_uses_the_gap_of_the_new_room(gapped):
    gapped("add_room", room="red", seats=2)
    book(gapped, 600, 660, room="red")
    move = {"booking": 2, "room": "blue", "start": 660, "end": 700}
    assert gapped("move", **move) == refused("taken")
    assert gapped("move", **{**move, "start": 675})["ok"]
