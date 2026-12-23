import pytest
from conftest import book, refused

DAY = 1440


def move(send, booking=1, room="red", start=600, end=660):
    return send("move", booking=booking, room=room, start=start, end=end)


def listed(send, room):
    return send("bookings", room=room)["bookings"]


def test_move_keeps_number_person_and_people(two):
    book(two, 0, 100, people=2)
    assert move(two) == {"ok": True, "minutes": 60}
    assert listed(two, "blue") == []
    assert listed(two, "red") == [{
        "booking": 1, "start": 600, "end": 660, "person": "ann", "people": 2}]
    assert book(two, 0, 100)["booking"] == 2  # old time free, no number used


def test_own_old_time_is_no_obstacle(two):
    book(two, 600, 700)
    assert move(two, room="blue", start=650, end=750)["ok"]
    assert move(two, room="blue", start=650, end=750)["ok"]


def test_whole_floats(two):
    book(two, 0, 10)
    assert move(two, booking=1.0, start=600.0, end=660.0)["ok"]
    entry = listed(two, "red")[0]
    assert [repr(entry[key]) for key in ("booking", "start", "end")] == [
        "1", "600", "660"]
    assert two("cancel", booking=1) == {"ok": True}


@pytest.mark.parametrize("change,error", [
    ({"start": -1}, "bad_value"),
    ({"end": 600}, "bad_value"),
    ({"room": "no", "end": 600, "booking": 9}, "bad_value"),
    ({"room": "no", "booking": 9}, "unknown_room"),
    ({"room": " red "}, "unknown_room"),
    ({"booking": 9, "end": 2000}, "unknown_booking"),
    ({"booking": "1"}, "unknown_booking"),
    ({"booking": None}, "unknown_booking"),
    ({"start": 0, "end": 100}, "too_small"),
    ({"room": "blue", "start": 0, "end": 100}, "outside_hours"),
    ({"room": "blue", "start": 900, "end": 950}, "taken"),
])
def test_refused_move_changes_nothing(two, change, error):
    book(two, 500, 600, people=3 if error == "too_small" else 1)
    book(two, 900, 1000)
    two("set_hours", open=480, close=1080)
    before = listed(two, "blue")
    assert move(two, **change) == refused(error)
    assert listed(two, "blue") == before
    assert listed(two, "red") == []


def test_hours_hold_for_the_new_time(two):
    book(two, 0, 100)
    two("set_hours", open=480, close=1080)
    assert move(two, start=0, end=100) == refused("outside_hours")
    assert move(two, start=DAY - 10, end=DAY + 10) == refused("outside_hours")
    assert move(two, start=DAY + 480, end=DAY + 500)["ok"]


def test_cancelled_booking_cannot_be_moved(two):
    book(two, 0, 10)
    two("cancel", booking=1)
    assert move(two) == refused("unknown_booking")


def test_minutes_of_the_person_over_all_rooms_and_times(two):
    assert book(two, 0, 100, people=2)["minutes"] == 100
    assert book(two, 0, 50, room="red")["minutes"] == 150  # same time
    assert book(two, DAY, DAY + 7, person="bo")["minutes"] == 7
    assert book(two, DAY + 10, DAY + 20)["minutes"] == 160
    assert move(two, booking=1, start=600, end=630)["minutes"] == 90
    two("cancel", booking=2)
    two("set_hours", open=480, close=1080)
    assert move(two, booking=1)["minutes"] == 70
