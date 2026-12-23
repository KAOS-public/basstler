import pytest

from helpers import OK, refused, send
from store import Store
from values import MINUTES_PER_DAY, MINUTES_PER_WEEK as WEEK


@pytest.fixture
def store():
    store = Store()
    send(store, "add_room", room="blue", seats=4)
    send(store, "add_room", room="red", seats=6)
    send(store, "join", room="hall", parts=["blue", "red"])
    return store


def book(store, room, start, end):
    answer = send(store, "book", room=room, start=start, end=end,
                  person="ann")
    assert answer["ok"]


def usage(**minutes):
    """The expected answer; the rooms in the order the names are given."""
    entries = [{"room": r, "minutes": m} for r, m in minutes.items()]
    return {**OK, "rooms": entries}


def test_every_room_is_listed_in_the_order_of_room_lists(store):
    assert send(store, "usage", week=0) == usage(hall=0, red=0, blue=0)


def test_without_rooms_the_list_is_empty():
    assert send(Store(), "usage", week=0) == {**OK, "rooms": []}


def test_joined_room_counts_for_its_parts_but_not_the_other_way(store):
    book(store, "hall", 0, 60)
    book(store, "blue", 100, 130)
    book(store, "red", 100, 110)
    assert send(store, "usage", week=0) == usage(hall=60, red=70, blue=90)


def test_only_bookings_of_the_week_count(store):
    book(store, "blue", WEEK - 10, WEEK)
    book(store, "blue", WEEK, WEEK + 20)
    book(store, "blue", 2 * WEEK, 2 * WEEK + 30)
    assert send(store, "usage", week=0) == usage(hall=0, red=0, blue=10)
    assert send(store, "usage", week=1) == usage(hall=0, red=0, blue=20)


def test_week_defaults_to_the_present_one(store):
    book(store, "red", WEEK + MINUTES_PER_DAY, WEEK + MINUTES_PER_DAY + 45)
    assert send(store, "usage") == usage(hall=0, red=0, blue=0)
    send(store, "now", time=WEEK)
    assert send(store, "usage") == usage(hall=0, red=45, blue=0)


def test_cancelled_bookings_do_not_count(store):
    book(store, "hall", 0, 60)
    send(store, "cancel", booking=1)
    assert send(store, "usage", week=0) == usage(hall=0, red=0, blue=0)


def test_first_cuts_the_list(store):
    assert send(store, "usage", week=0, first=2) == usage(hall=0, red=0)


@pytest.mark.parametrize("fields", [
    {"week": -1}, {"week": 1.5}, {"week": "0"}, {"week": None},
    {"week": 0, "first": 0},
])
def test_bad_values_are_refused(store, fields):
    assert send(store, "usage", **fields) == refused("bad_value")
