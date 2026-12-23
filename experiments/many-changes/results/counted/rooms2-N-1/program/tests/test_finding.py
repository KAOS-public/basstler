import pytest

from helpers import OK, refused, send
from store import Store
from values import MINUTES_PER_DAY as DAY


@pytest.fixture
def store():
    store = Store()
    send(store, "add_room", room="large", seats=8)
    send(store, "add_room", room="small", seats=4)
    return store


def find(store, people=1, minutes=60, **fields):
    return send(store, "find", people=people, minutes=minutes, **fields)


def book(store, room, start, end, **fields):
    return send(store, "book", room=room, start=start, end=end,
                person="ann", **fields)


def found(room, start):
    return {**OK, "room": room, "start": start}


def test_first_room_of_the_list_wins_a_tie(store):
    assert find(store) == found("large", 0)
    send(store, "add_room", room="apt", seats=8)
    assert find(store) == found("apt", 0)


def test_earlier_time_beats_room_order(store):
    book(store, "large", 0, 30)
    assert find(store) == found("small", 0)


def test_only_rooms_with_enough_seats_count(store):
    book(store, "large", 0, 60)
    assert find(store, people=4) == found("small", 0)
    assert find(store, people=5) == found("large", 60)
    assert find(store, people=9) == refused("nothing_free")


def test_without_rooms_nothing_is_free():
    assert find(Store()) == refused("nothing_free")


def test_time_must_be_long_enough(store):
    send(store, "remove_room", room="large")
    book(store, "small", 60, 120)
    book(store, "small", 200, 300)
    assert find(store, minutes=60) == found("small", 0)
    assert find(store, minutes=80) == found("small", 120)
    assert find(store, minutes=81) == found("small", 300)


def test_hours_gaps_and_blocks_count(store):
    send(store, "remove_room", room="large")
    send(store, "set_hours", open=480, close=720)
    book(store, "small", 480, 540)
    send(store, "set_gap", room="small", minutes=15)
    assert find(store) == found("small", 555)
    send(store, "block", room="small", start=555, end=600)
    assert find(store) == found("small", 615)
    assert find(store, minutes=105) == found("small", 615)
    assert find(store, minutes=106) == refused("nothing_free")


def test_day_is_chosen_and_defaults_to_the_present(store):
    send(store, "block", room="small", start=0, end=DAY)
    send(store, "block", room="large", start=0, end=DAY)
    assert find(store) == refused("nothing_free")
    assert find(store, day=1) == found("large", DAY)
    assert find(store, minutes=DAY + 1, day=1) == refused("nothing_free")


def test_quotas_do_not_matter(store):
    send(store, "set_quota", person="ann", minutes=0)
    assert find(store, person="ann") == found("large", 0)


def test_waiting_requests_are_no_obstacle_and_find_books_nothing(store):
    send(store, "remove_room", room="large")
    book(store, "small", 0, 60)
    queued = send(store, "book", room="small", start=0, end=120,
                  person="bob", wait=True)
    assert queued == {**OK, "waiting": 1}
    assert find(store) == found("small", 60)
    assert find(store) == found("small", 60)
    assert len(send(store, "bookings", room="small")["bookings"]) == 1


@pytest.mark.parametrize("fields", [
    {"people": 0}, {"people": 1.5}, {"people": "1"},
    {"minutes": 0}, {"minutes": None}, {"day": -1}, {"day": 0.5},
])
def test_bad_values(store, fields):
    assert find(store, **fields) == refused("bad_value")
    assert find(Store(), **fields) == refused("bad_value")
