import pytest

from helpers import OK, book, refused, send
from store import Store
from values import MINUTES_PER_DAY as DAY


@pytest.fixture
def store():
    store = Store()
    send(store, "add_room", room="small", seats=4)
    send(store, "add_room", room="large", seats=8)
    return store


def numbers(answer):
    return [entry["booking"] for entry in answer["bookings"]]


def test_entries_carry_all_fields(store):
    book(store, "small", 60, 120, people=3)
    book(store, "large", 200, 260, person="bob")
    send(store, "confirm", booking=2)
    assert send(store, "plan", day=0) == {**OK, "bookings": [
        {"booking": 1, "room": "small", "start": 60, "end": 120,
         "person": "ann", "people": 3, "confirmed": False},
        {"booking": 2, "room": "large", "start": 200, "end": 260,
         "person": "bob", "people": 1, "confirmed": True},
    ]}


def test_sorted_by_start_then_room_order(store):
    send(store, "add_room", room="apt", seats=8)
    book(store, "small", 60, 120)
    book(store, "large", 60, 120)
    book(store, "apt", 60, 120)
    book(store, "small", 0, 30)
    assert numbers(send(store, "plan", day=0)) == [4, 3, 2, 1]


def test_only_that_day(store):
    book(store, "small", DAY - 60, DAY)
    book(store, "small", DAY, DAY + 60)
    book(store, "small", 2 * DAY, 2 * DAY + 60)
    assert numbers(send(store, "plan", day=0)) == [1]
    assert numbers(send(store, "plan", day=1)) == [2]
    assert numbers(send(store, "plan", day=3)) == []


def test_without_day_it_is_today(store):
    book(store, "small", 0, 60)
    book(store, "small", DAY, DAY + 60)
    send(store, "now", time=DAY + 600)
    assert numbers(send(store, "plan")) == [2]


def test_joined_room_is_listed_once(store):
    send(store, "join", room="hall", parts=["small", "large"])
    book(store, "hall", 0, 60)
    assert [e["room"] for e in send(store, "plan")["bookings"]] == ["hall"]


def test_first_cuts_the_list(store):
    book(store, "small", 0, 60)
    book(store, "large", 0, 60)
    assert numbers(send(store, "plan", first=1)) == [2]


@pytest.mark.parametrize("fields", [
    {"day": -1}, {"day": "0"}, {"day": None}, {"first": 0}])
def test_bad_values(store, fields):
    assert send(store, "plan", **fields) == refused("bad_value")


def test_without_rooms_the_plan_is_empty():
    assert send(Store(), "plan") == {**OK, "bookings": []}
