import pytest

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def before(minutes):
    return {"ok": True, "before": {"minutes": minutes}}


def book(ask, start, end, room="blue", **fields):
    return ask(
        "book", room=room, start=start, end=end, person="ann", **fields
    )


@pytest.fixture
def gapped(blue):
    """"blue" asks for 15 minutes and holds booking 1 from 600 to 660."""
    blue("set_gap", room="blue", minutes=15)
    book(blue, 600, 660)
    return blue


def test_set_gap_answers_with_the_gap_valid_until_then(blue):
    assert blue("set_gap", room="blue", minutes=15) == before(0)
    assert blue("set_gap", room="blue", minutes=5.0) == before(15)
    assert blue("set_gap", room="blue", minutes=0) == before(5)


@pytest.mark.parametrize("fields", [
    {}, {"minutes": -1}, {"minutes": 1.5}, {"minutes": "15"},
    {"minutes": True}, {"minutes": None},
])
def test_bad_minutes_change_nothing(blue, fields):
    assert blue("set_gap", room="blue", **fields) == refused("bad_value")
    assert blue("set_gap", room="blue", minutes=0) == before(0)


def test_order_of_errors(ask):
    assert ask("set_gap", room="none", minutes=-1) == refused("bad_value")
    assert ask("set_gap", room="none", minutes=1) == refused("unknown_room")


@pytest.mark.parametrize("start, end", [
    (500, 586), (500, 600), (660, 700), (674, 700), (630, 640),
])
def test_booking_closer_than_the_gap_is_taken(gapped, start, end):
    assert book(gapped, start, end) == refused("taken")


@pytest.mark.parametrize("start, end", [(500, 585), (675, 700)])
def test_booking_may_leave_exactly_the_gap(gapped, start, end):
    assert book(gapped, start, end)["ok"]


def test_gap_belongs_to_one_room(gapped):
    gapped("add_room", room="red", seats=8)
    assert book(gapped, 600, 660, room="red")["ok"]
    assert book(gapped, 660, 700, room="red")["ok"]


def test_move_keeps_the_gap_of_the_new_room(gapped):
    gapped("add_room", room="red", seats=8)
    book(gapped, 0, 60, room="red")
    move = {"booking": 2, "room": "blue"}
    assert gapped("move", start=674, end=700, **move) == refused("taken")
    assert gapped("move", start=675, end=700, **move)["ok"]


def test_own_old_time_needs_no_gap(gapped):
    answer = gapped("move", booking=1, room="blue", start=665, end=700)
    assert answer["ok"]


def test_existing_bookings_stay(blue):
    book(blue, 0, 60)
    book(blue, 60, 120)
    assert blue("set_gap", room="blue", minutes=30) == before(0)
    assert len(blue("bookings", room="blue")["bookings"]) == 2
    assert blue("cancel", booking=1) == OK
