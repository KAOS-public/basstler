import pytest

from helpers import OK, book, refused, send
from store import Store

DAY = 1440
WEEK = 7 * DAY


@pytest.fixture
def store():
    store = Store()
    send(store, "add_room", room="blue", seats=8)
    send(store, "add_room", room="red", seats=2)
    book(store, "blue", 540, 600)
    book(store, "red", 700, 820, person="bob", people=2)
    return store


def swap(store, first=1, second=2):
    return send(store, "swap", first=first, second=second)


def listed(store, room):
    found = send(store, "bookings", room=room)["bookings"]
    return [(b["booking"], b["start"], b["end"], b["person"], b["people"])
            for b in found]


def state(store):
    persons = ("ann", "bob")
    return (listed(store, "blue"), listed(store, "red"),
            [send(store, "messages", person=p) for p in persons])


def assert_refused(store, code, first=1, second=2):
    before = state(store)
    assert swap(store, first, second) == refused(code)
    assert state(store) == before


def test_exchanges_rooms_and_times(store):
    assert swap(store) == {"ok": True, "minutes": 180}
    assert listed(store, "blue") == [(2, 540, 600, "bob", 2)]
    assert listed(store, "red") == [(1, 700, 820, "ann", 1)]


def test_each_person_is_told_of_the_move(store):
    swap(store, 2, 1)
    assert send(store, "messages", person="ann")["messages"][-1] == {
        "kind": "moved", "booking": 1, "room": "red",
        "start": 700, "end": 820}
    assert send(store, "messages", person="bob")["messages"][-1] == {
        "kind": "moved", "booking": 2, "room": "blue",
        "start": 540, "end": 600}


def test_minutes_count_a_person_once(store):
    book(store, "blue", 0, 10)
    assert swap(store, 1, 3)["minutes"] == 70


@pytest.mark.parametrize("number", [1, 9, "1", None, [1]])
def test_same_booking_twice_is_bad_value(store, number):
    assert_refused(store, "bad_value", number, number)


@pytest.mark.parametrize("number", [9, "2", 2.0, None, [2]])
def test_unknown_booking(store, number):
    assert_refused(store, "unknown_booking", 1, number)
    assert_refused(store, "unknown_booking", number, 1)


@pytest.mark.parametrize("first,second", [(1, 2), (2, 1)])
def test_too_small(store, first, second):
    book(store, "blue", 0, 10, people=3)
    assert_refused(store, "too_small", 3, 2)
    assert swap(store, first, second)["ok"]


def test_outside_hours_set_later(store):
    send(store, "set_hours", open=600, close=900)
    assert_refused(store, "outside_hours")


def test_quota_of_the_longer_new_time(store):
    send(store, "set_quota", person="ann", minutes=119)
    assert_refused(store, "over_quota")
    send(store, "set_quota", person="ann", minutes=120)
    assert swap(store)["ok"]


def test_quota_does_not_count_the_old_times_of_one_person(store):
    book(store, "blue", WEEK, WEEK + 120)
    send(store, "set_quota", person="ann", minutes=120)
    assert swap(store, 1, 3)["ok"]


def test_quota_counts_both_new_times_of_one_person(store):
    book(store, "blue", 0, 60)
    send(store, "set_quota", person="ann", minutes=119)
    assert_refused(store, "over_quota", 1, 3)


def test_old_places_are_no_obstacle(store):
    book(store, "blue", 600, 660)
    send(store, "set_gap", room="blue", minutes=0)
    assert swap(store, 1, 3)["ok"]


def test_gap_to_a_third_booking(store):
    book(store, "red", 830, 840)
    send(store, "set_gap", room="red", minutes=20)
    assert_refused(store, "taken")


def test_gap_between_the_two_new_places(store):
    book(store, "blue", 600, 660)
    send(store, "set_gap", room="blue", minutes=1)
    assert_refused(store, "taken", 1, 3)


@pytest.mark.parametrize("first,second", [(1, 2), (2, 1)])
def test_error_order_holds_over_both_places(store, first, second):
    # Booking 1 would meet a gap in red, booking 2 has too few hours.
    book(store, "red", 830, 840)
    send(store, "set_gap", room="red", minutes=20)
    assert_refused(store, "taken", first, second)
    send(store, "set_hours", open=600, close=900)
    assert_refused(store, "outside_hours", first, second)
    send(store, "set_hours", open=0, close=DAY)
    send(store, "set_quota", person="ann", minutes=0)
    assert_refused(store, "over_quota", first, second)


def test_waiting_is_booked_afterwards(store):
    book(store, "blue", 560, 580, person="cy", wait=True)
    assert swap(store) == {"ok": True, "minutes": 180}
    assert send(store, "waiting", room="blue")["waiting"] == [
        {"waiting": 1, "start": 560, "end": 580, "person": "cy",
         "people": 1}]
    assert send(store, "cancel", booking=2) == OK
    assert listed(store, "blue") == [(3, 560, 580, "cy", 1)]


def test_swapped_booking_stays_in_its_series(store):
    send(store, "book_series", room="blue", start=0, end=10, person="ann",
         every=1, times=1)
    assert swap(store, 3, 2)["ok"]
    assert send(store, "cancel_series", series=1) == {
        "ok": True, "cancelled": 1}
    assert listed(store, "blue") == [
        (2, 0, 10, "bob", 2), (1, 540, 600, "ann", 1)]
    assert listed(store, "red") == []
