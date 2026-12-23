import pytest

from helpers import OK, refused, send
from store import Store


@pytest.fixture
def store():
    """Booking 1 is at 600, booking 2 at 700; 100 minutes to confirm in."""
    store = Store()
    send(store, "add_room", room="blue", seats=8)
    send(store, "add_room", room="red", seats=8)
    book(store, 600, person="ann")
    book(store, 700, person="bob")
    assert send(store, "set_confirm", minutes=100) == {
        "ok": True, "before": None}
    return store


def book(store, start, person, **fields):
    return send(store, "book", room="blue", start=start, end=start + 60,
                person=person, **fields)


def numbers(store, room="blue"):
    listed = send(store, "bookings", room=room)["bookings"]
    return sorted(entry["booking"] for entry in listed)


def kinds(store, person):
    sent = send(store, "messages", person=person)["messages"]
    return [message["kind"] for message in sent]


def test_set_confirm_answers_with_the_value_before(store):
    assert send(store, "set_confirm", minutes=None) == {
        "ok": True, "before": 100}
    assert send(store, "set_confirm", minutes=1) == {
        "ok": True, "before": None}


@pytest.mark.parametrize("minutes", [0, -1, 1.5, "5", [1]])
def test_bad_minutes(store, minutes):
    assert send(store, "set_confirm", minutes=minutes) == refused("bad_value")


@pytest.mark.parametrize("time,left", [
    (500, [1, 2]),
    (501, [2]),
    (600, [2]),
    (601, [1]),
])
def test_now_cancels_what_is_due_but_not_started(store, time, left):
    assert send(store, "now", time=time) == OK
    assert numbers(store) == left


def test_cancelled_person_gets_a_message(store):
    send(store, "now", time=550)
    assert kinds(store, "ann") == ["booked", "cancelled"]
    assert kinds(store, "bob") == ["booked"]


def test_only_now_cancels(store):
    send(store, "now", time=400)
    send(store, "set_confirm", minutes=1000)
    assert numbers(store) == [1, 2]
    send(store, "now", time=400)
    assert numbers(store) == []


def test_nothing_is_cancelled_when_not_set(store):
    send(store, "set_confirm", minutes=None)
    send(store, "now", time=600)
    assert numbers(store) == [1, 2]


def test_confirmed_booking_stays_without_a_message(store):
    assert send(store, "confirm", booking=1) == OK
    assert send(store, "confirm", booking=1) == OK
    send(store, "now", time=550)
    assert numbers(store) == [1, 2]
    assert kinds(store, "ann") == ["booked"]


@pytest.mark.parametrize("number", [9, "1", None, [1]])
def test_confirm_unknown_booking(store, number):
    assert send(store, "confirm", booking=number) == refused(
        "unknown_booking")


def test_confirm_started_booking_is_past(store):
    send(store, "set_confirm", minutes=None)
    send(store, "now", time=600)
    assert send(store, "confirm", booking=1) == OK
    send(store, "now", time=601)
    assert send(store, "confirm", booking=1) == refused("past")


@pytest.mark.parametrize("do,fields", [
    ("move", {"booking": 1, "room": "red", "start": 600, "end": 660}),
    ("move", {"booking": 1, "room": "blue", "start": 610, "end": 660}),
    ("move", {"booking": 1, "room": "blue", "start": 600, "end": 650}),
    ("swap", {"first": 1, "second": 2}),
])
def test_new_place_or_time_needs_new_confirmation(store, do, fields):
    send(store, "confirm", booking=1)
    send(store, "confirm", booking=2)
    assert send(store, do, **fields)["ok"]
    send(store, "set_confirm", minutes=200)
    send(store, "now", time=550)
    assert 1 not in numbers(store) + numbers(store, "red")


@pytest.mark.parametrize("start", [600, 700])
def test_unchanged_or_refused_move_keeps_confirmation(store, start):
    send(store, "confirm", booking=1)
    send(store, "move", booking=1, room="blue", start=start, end=start + 60)
    send(store, "now", time=550)
    assert 1 in numbers(store)


def test_waiting_request_takes_the_freed_time(store):
    assert book(store, 600, person="cy", wait=True)["waiting"] == 1
    send(store, "now", time=550)
    assert numbers(store) == [2, 3]
    assert kinds(store, "cy") == ["booked"]
    send(store, "now", time=550)
    assert numbers(store) == [2]
