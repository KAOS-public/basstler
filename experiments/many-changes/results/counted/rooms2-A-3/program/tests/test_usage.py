import pytest
from conftest import OK, book, refused

DAY = 1440
WEEK = 7 * DAY


@pytest.fixture
def hall(send):
    """hall consists of blue and red; wide of red and green."""
    for room, seats in [("blue", 8), ("red", 4), ("green", 2)]:
        send("add_room", room=room, seats=seats)
    send("join", room="hall", parts=["blue", "red"])
    send("join", room="wide", parts=["red", "green"])


def used(send, **fields):
    reply = send("usage", **fields)
    assert reply["ok"]
    return {entry["room"]: entry["minutes"] for entry in reply["rooms"]}


def test_every_room_in_the_order_of_rooms(send, hall):
    book(send, "blue", 600, 720)
    reply = send("usage", week=0)
    assert reply["rooms"][:2] == [
        {"room": "hall", "minutes": 0}, {"room": "blue", "minutes": 120}]
    assert [e["room"] for e in reply["rooms"]] == [
        e["room"] for e in send("rooms")["rooms"]]


def test_no_rooms(send):
    assert send("usage", week=0) == {"ok": True, "rooms": []}


def test_joined_room_counts_for_its_parts_only(send, hall):
    book(send, "hall", 0, 100)
    book(send, "red", 200, 230)
    assert used(send, week=0) == {
        "hall": 100, "blue": 100, "red": 130, "wide": 0, "green": 0}


def test_only_the_bookings_of_that_week(send, hall):
    book(send, "blue", WEEK - 10, WEEK)
    book(send, "blue", WEEK, WEEK + 20)
    book(send, "blue", 2 * WEEK, 2 * WEEK + 40)
    for week, minutes in enumerate([10, 20, 40, 0]):
        assert used(send, week=week)["blue"] == minutes


def test_week_of_now_if_left_out(send, hall):
    book(send, "blue", WEEK, WEEK + 20)
    assert used(send)["blue"] == 0
    send("now", time=WEEK + 500)
    assert used(send)["blue"] == 20  # a started booking still counts


def test_waiting_blocked_and_cancelled_do_not_count(send, hall):
    book(send, "blue")
    book(send, "blue", wait=True)
    send("block", room="green", start=0, end=60)
    assert used(send)["blue"] == 60
    assert used(send)["green"] == 0
    assert send("cancel_waiting", waiting=1) == OK
    send("cancel", booking=1)
    assert used(send)["blue"] == 0


def test_first(send, hall):
    assert send("usage", week=0, first=1.0)["rooms"] == [
        {"room": "hall", "minutes": 0}]


@pytest.mark.parametrize("fields", [
    {"week": -1}, {"week": 0.5}, {"week": "0"}, {"week": None},
    {"week": True}, {"first": 0}])
def test_bad_value(send, fields):
    assert send("usage", **fields) == refused("bad_value")
