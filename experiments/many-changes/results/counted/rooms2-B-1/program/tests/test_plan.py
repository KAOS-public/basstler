"""The plan of one day over all rooms."""
import pytest

from conftest import book, move, refused

DAY = 1440


@pytest.fixture
def rooms(send):
    for name, seats in (("blue", 4), ("red", 6), ("Zed", 4)):
        send("add_room", room=name, seats=seats)
    return send


def plan(send, **fields):
    return send("plan", **fields)["bookings"]


def found(send, **fields):
    return [(entry["booking"], entry["room"]) for entry in plan(send, **fields)]


def test_entry_has_all_fields(rooms):
    book(rooms, 600, 660, people=2)
    assert rooms("plan", day=0) == {"ok": True, "bookings": [
        {"booking": 1, "room": "blue", "start": 600, "end": 660,
         "person": "ann", "people": 2, "confirmed": False}]}


def test_sorted_by_start_then_room_order(rooms):
    book(rooms, 600, 660, room="blue")
    book(rooms, 600, 660, room="Zed")
    book(rooms, 600, 660, room="red")
    book(rooms, 500, 560, room="blue")
    assert found(rooms, day=0) == [
        (4, "blue"), (3, "red"), (2, "Zed"), (1, "blue")]


def test_only_the_day_asked(rooms):
    book(rooms, DAY - 60, DAY)
    book(rooms, DAY, DAY + 60)
    assert found(rooms, day=0) == [(1, "blue")]
    assert found(rooms, day=1.0) == [(2, "blue")]
    assert found(rooms, day=2) == []


def test_day_left_out_is_the_present_one(rooms):
    book(rooms, DAY, DAY + 60)
    assert found(rooms) == []
    rooms("now", time=DAY + 100)
    assert found(rooms) == [(1, "blue")]


def test_confirmed_until_moved(rooms):
    book(rooms, 600, 660)
    rooms("confirm", booking=1)
    assert plan(rooms, day=0)[0]["confirmed"] is True
    move(rooms, 700, 760)
    assert plan(rooms, day=0)[0]["confirmed"] is False


def test_joined_booking_is_listed_once(rooms):
    rooms("join", room="both", parts=["blue", "red"])
    book(rooms, 600, 660, room="both")
    assert found(rooms, day=0) == [(1, "both")]


def test_started_and_outside_hours_listed_waiting_and_cancelled_not(rooms):
    book(rooms, 0, 60)
    book(rooms, 100, 160)
    rooms("book", room="blue", start=0, end=60, person="bo", wait=True)
    rooms("cancel", booking=2)
    rooms("now", time=30)
    rooms("set_hours", open=600, close=700)
    assert found(rooms, day=0) == [(1, "blue")]


def test_renamed_person_is_shown(rooms):
    book(rooms, 600, 660)
    rooms("rename_person", person="ann", name="bo")
    assert plan(rooms, day=0)[0]["person"] == "bo"


def test_first_limits_the_list(rooms):
    book(rooms, 700, 760)
    book(rooms, 600, 660)
    assert found(rooms, day=0, first=1) == [(2, "blue")]


@pytest.mark.parametrize("fields", [
    {"day": -1}, {"day": None}, {"day": 0.5}, {"day": "0"}, {"first": 0}])
def test_bad_values(rooms, fields):
    assert rooms("plan", **fields) == refused("bad_value")
