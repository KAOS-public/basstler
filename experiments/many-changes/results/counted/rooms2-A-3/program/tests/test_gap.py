import pytest
from conftest import refused


@pytest.fixture
def blue(send):
    """Booking 1 in blue from 600 to 660."""
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=8)
    book(send, 600, 660)


def book(send, start, end, room="blue", **fields):
    return send("book", room=room, start=start, end=end, person="ann",
                **fields)


def gap(send, minutes=15, room="blue"):
    return send("set_gap", room=room, minutes=minutes)


def test_set_gap_answers_the_gap_valid_until_then(send, blue):
    assert gap(send) == {"ok": True, "before": 0}
    assert gap(send, 30.0) == {"ok": True, "before": 15}
    assert gap(send, 0) == {"ok": True, "before": 30}
    assert gap(send, room="red") == {"ok": True, "before": 0}


@pytest.mark.parametrize("minutes", [-1, 1.5, "15", None, True, [15]])
def test_bad_gap_changes_nothing(send, blue, minutes):
    assert gap(send, minutes) == refused("bad_value")
    assert gap(send) == {"ok": True, "before": 0}


def test_minutes_are_required(send, blue):
    assert send("set_gap", room="blue") == refused("bad_value")


def test_order_of_errors(send, blue):
    assert gap(send, -1, room="green") == refused("bad_value")
    assert gap(send, room="green") == refused("unknown_room")


@pytest.mark.parametrize("start, end, fits", [
    (500, 585, True), (500, 586, False), (500, 600, False),
    (675, 700, True), (674, 700, False), (660, 700, False),
    (610, 620, False)])
def test_gap_before_and_after(send, blue, start, end, fits):
    gap(send)
    reply = book(send, start, end)
    assert reply.get("error") == (None if fits else "taken")


def test_gap_of_zero_allows_touching(send, blue):
    gap(send)
    gap(send, 0)
    assert book(send, 660, 700)["ok"]


def test_gap_holds_only_in_its_room(send, blue):
    gap(send)
    book(send, 600, 660, room="red")
    assert book(send, 660, 700, room="red")["ok"]


def test_existing_bookings_stay(send, blue):
    book(send, 660, 700)
    gap(send)
    assert len(send("bookings", room="blue")["bookings"]) == 2


@pytest.mark.parametrize("start, fits", [(674, False), (675, True)])
def test_move_keeps_the_gap(send, blue, start, fits):
    book(send, 600, 660, room="red")
    gap(send)
    reply = send("move", booking=2, room="blue", start=start, end=700)
    assert reply.get("error") == (None if fits else "taken")


def test_own_old_time_needs_no_gap(send, blue):
    gap(send)
    assert send("move", booking=1, room="blue", start=665, end=700)["ok"]


def test_other_errors_come_before_the_gap(send, blue):
    gap(send)
    send("set_hours", open=600, close=1080)
    assert book(send, 660, 700, people=9) == refused("too_small")
    assert book(send, 590, 600) == refused("outside_hours")
