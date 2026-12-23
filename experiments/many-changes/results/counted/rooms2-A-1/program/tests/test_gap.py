import pytest

from test_rooms import OK, refused


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=8)


def book(send, start, end, room="blue", **fields):
    return send("book", room=room, start=start, end=end, person="ann",
                **fields)


def set_gap(send, minutes, room="blue"):
    return send("set_gap", room=room, minutes=minutes)


def before(minutes):
    return {"ok": True, "before": {"minutes": minutes}}


def test_set_gap_answers_with_the_gap_before(send, blue):
    assert set_gap(send, 15) == before(0)
    assert set_gap(send, 0) == before(15)
    assert set_gap(send, 5) == before(0)


@pytest.mark.parametrize("minutes", [-1, 1.5, 15.0, "15", None, True, False])
def test_bad_gap_comes_before_unknown_room_and_changes_nothing(send, blue,
                                                               minutes):
    assert set_gap(send, minutes, room="none") == refused("bad_value")
    assert set_gap(send, minutes) == refused("bad_value")
    assert set_gap(send, 0) == before(0)


def test_minutes_are_required(send, blue):
    assert send("set_gap", room="blue") == refused("bad_value")


def test_gap_of_unknown_room(send):
    assert set_gap(send, 15, room="none") == refused("unknown_room")


@pytest.mark.parametrize("start,end,fits", [
    (500, 585, True), (500, 586, False), (500, 600, False),
    (660, 700, False), (674, 700, False), (675, 700, True),
    (610, 620, False),
])
def test_gap_is_kept_before_and_after(send, blue, start, end, fits):
    book(send, 600, 660)
    set_gap(send, 15)
    answer = book(send, start, end)
    assert answer["ok"] is fits
    assert fits or answer == refused("taken")


def test_gap_holds_only_for_its_room(send, blue):
    send("add_room", room="red", seats=8)
    set_gap(send, 15)
    book(send, 0, 60, room="red")
    assert book(send, 60, 90, room="red")["ok"]


def test_existing_bookings_stay(send, blue):
    book(send, 0, 60)
    book(send, 60, 90)
    set_gap(send, 15)
    listed = send("bookings", room="blue")["bookings"]
    assert [entry["booking"] for entry in listed] == [1, 2]
    assert send("cancel", booking=2) == OK


def test_move_keeps_the_gap_of_the_target_room(send, blue):
    send("add_room", room="red", seats=8)
    set_gap(send, 15, room="red")
    book(send, 0, 60, room="red")
    book(send, 60, 90)
    move = {"booking": 2, "room": "red", "end": 120}
    assert send("move", start=74, **move) == refused("taken")
    assert send("move", start=75, **move)["ok"]


def test_own_old_time_needs_no_gap(send, blue):
    set_gap(send, 15)
    book(send, 600, 660)
    assert send("move", booking=1, room="blue", start=665, end=700)["ok"]


def test_gap_does_not_reach_into_the_opening_hours(send, blue):
    set_gap(send, 15)
    send("set_hours", open=480, close=1080)
    assert book(send, 480, 540)["ok"]
    assert book(send, 1020, 1080)["ok"]
