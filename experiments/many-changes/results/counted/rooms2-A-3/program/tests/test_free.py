import pytest
from conftest import refused

DAY = 1440


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=8)


def book(send, start, end, room="blue"):
    return send("book", room=room, start=start, end=end, person="ann")


def free(send, **fields):
    reply = send("free", room="blue", **fields)
    assert reply["ok"]
    return [(entry["start"], entry["end"]) for entry in reply["free"]]


def test_empty_room_is_free_all_day(send, blue):
    assert send("free", room="blue", day=0) == {
        "ok": True, "free": [{"start": 0, "end": DAY}]}
    assert free(send, day=2) == [(2 * DAY, 3 * DAY)]
    assert free(send) == [(0, DAY)]


def test_opening_hours_and_bookings(send, blue):
    send("set_hours", open=480, close=1080)
    book(send, 600, 660)
    book(send, 540, 570)
    book(send, 700, 800, room="red")
    assert free(send, day=0) == [(480, 540), (570, 600), (660, 1080)]
    assert free(send, day=1) == [(DAY + 480, DAY + 1080)]


def test_no_empty_stretches(send, blue):
    send("set_hours", open=480, close=600)
    book(send, 480, 540)
    book(send, 540, 600)
    assert free(send) == []


def test_gap_is_kept_around_bookings(send, blue):
    book(send, 100, 200)
    book(send, 220, 300)
    send("set_gap", room="blue", minutes=15)
    assert free(send) == [(0, 85), (315, DAY)]


def test_gap_reaches_over_midnight(send, blue):
    book(send, DAY - 10, DAY)
    book(send, 2 * DAY, 2 * DAY + 10)
    send("set_gap", room="blue", minutes=30)
    assert free(send, day=1) == [(DAY + 30, 2 * DAY - 30)]


def test_bookings_outside_later_hours(send, blue):
    book(send, 100, 200)
    book(send, 900, 1000)
    send("set_hours", open=480, close=600)
    assert free(send) == [(480, 600)]


def test_people_and_seats_do_not_matter(send, blue):
    assert free(send, people=99, person="bo") == [(0, DAY)]


def test_first(send, blue):
    book(send, 100, 200)
    assert free(send, first=1) == [(0, 100)]


@pytest.mark.parametrize("fields", [
    {"day": -1}, {"day": 1.5}, {"day": "0"}, {"day": None}, {"first": 0}])
def test_bad_value_comes_before_unknown_room(send, fields):
    assert send("free", room="green", **fields) == refused("bad_value")


def test_unknown_room(send):
    assert send("free", room="green", day=0) == refused("unknown_room")


@pytest.mark.parametrize("gap", [0, 1, 7])
def test_free_agrees_with_book(send, blue, gap):
    """Every short booking is accepted exactly when it lies in a free time."""
    for start, end in [(DAY - 5, DAY), (DAY + 20, DAY + 30),
                       (DAY + 33, DAY + 40), (DAY + 70, DAY + 80)]:
        book(send, start, end)
    send("set_hours", open=0, close=100)
    send("set_gap", room="blue", minutes=gap)
    stretches = free(send, day=1)
    for start in range(DAY, DAY + 101):
        for end in (start + 1, start + 5):
            inside = any(a <= start and end <= b for a, b in stretches)
            reply = book(send, start, end)
            assert reply["ok"] == inside, (start, end)
            if inside:
                send("cancel", booking=reply["booking"])
