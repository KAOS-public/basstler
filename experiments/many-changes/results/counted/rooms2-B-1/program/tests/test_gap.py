import pytest
from conftest import book, move, refused

DAY = 1440


def set_gap(send, minutes, room="blue"):
    return send("set_gap", room=room, minutes=minutes)


def test_set_gap_answers_the_gap_before(blue):
    assert set_gap(blue, 15.0) == {"ok": True, "before": 0}
    answer = set_gap(blue, 0)
    assert answer == {"ok": True, "before": 15}
    assert repr(answer["before"]) == "15"


@pytest.mark.parametrize("minutes", [-1, 1.5, "15", None, float("inf")])
def test_bad_gap_changes_nothing(blue, minutes):
    set_gap(blue, 15)
    assert set_gap(blue, minutes) == refused("bad_value")
    assert set_gap(blue, 0)["before"] == 15


def test_unknown_room_comes_after_bad_value(blue):
    assert set_gap(blue, -1, room="no") == refused("bad_value")
    assert set_gap(blue, 5, room="no") == refused("unknown_room")
    assert set_gap(blue, 5, room=" blue ") == refused("unknown_room")


@pytest.mark.parametrize("start,end,allowed", [
    (50, 85, True), (50, 86, False), (215, 250, True), (214, 250, False),
    (50, 100, False), (200, 250, False),
])
def test_gap_before_and_after(blue, start, end, allowed):
    book(blue, 100, 200)
    set_gap(blue, 15)
    assert book(blue, start, end)["ok"] is allowed
    if not allowed:
        assert book(blue, start, end) == refused("taken")


def test_gap_counts_across_midnight(blue):
    set_gap(blue, 15)
    book(blue, DAY - 60, DAY)
    assert book(blue, DAY, DAY + 60) == refused("taken")
    assert book(blue, DAY + 15, DAY + 60)["ok"]


def test_no_gap_needed_to_the_opening_hours(blue):
    set_gap(blue, 15)
    blue("set_hours", open=480, close=1080)
    assert book(blue, 480, 1080)["ok"]


def test_each_room_has_its_own_gap(blue):
    blue("add_room", room="red", seats=4)
    set_gap(blue, 15)
    book(blue, 0, 100, room="red")
    assert book(blue, 100, 200, room="red")["ok"]


def test_existing_bookings_stay(blue):
    book(blue, 0, 100)
    book(blue, 100, 200)
    set_gap(blue, 15)
    assert len(blue("bookings", room="blue")["bookings"]) == 2
    assert move(blue, 0, 100) == refused("taken")
    assert blue("cancel", booking=2) == {"ok": True}
    assert move(blue, 0, 100)["ok"]


def test_move_ignores_itself_and_uses_the_new_rooms_gap(blue):
    blue("add_room", room="red", seats=4)
    set_gap(blue, 15, room="red")
    book(blue, 0, 100)
    book(blue, 200, 300, room="red")
    assert move(blue, 100, 186, room="red") == refused("taken")
    assert move(blue, 100, 185, room="red")["ok"]
    assert move(blue, 101, 185, room="red")["ok"]


def test_earlier_errors_come_before_taken(blue):
    book(blue, 500, 600)
    set_gap(blue, 15)
    blue("set_hours", open=480, close=600)
    assert book(blue, 600, 650, people=5) == refused("too_small")
    assert book(blue, 600, 650) == refused("outside_hours")
