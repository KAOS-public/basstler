import pytest

from helpers import OK, refused, send
from store import Store
from values import MINUTES_PER_DAY as DAY


@pytest.fixture
def store():
    """Booking 1 starts at 540, booking 2 at 700; the time is 600."""
    store = Store()
    send(store, "add_room", room="blue", seats=8)
    book(store, 540, 660)
    book(store, 700, 760, person="bob")
    assert send(store, "now", time=600) == OK
    return store


def book(store, start, end, person="ann", **fields):
    fields.setdefault("room", "blue")
    return send(store, "book", start=start, end=end, person=person, **fields)


def numbers(store):
    listed = send(store, "bookings", room="blue")["bookings"]
    return sorted(entry["booking"] for entry in listed)


def kinds(store, person):
    sent = send(store, "messages", person=person)["messages"]
    return [message["kind"] for message in sent]


@pytest.mark.parametrize("time", [599, -1, 600.5, "700", None])
def test_time_is_whole_and_never_goes_back(store, time):
    assert send(store, "now", time=time) == refused("bad_value")


def test_same_time_again_is_accepted(store):
    assert send(store, "now", time=600) == OK


def test_time_at_start_is_zero():
    assert send(Store(), "now", time=0) == OK


@pytest.mark.parametrize("do,fields", [
    ("book", {"start": 599, "end": 650, "person": "cy"}),
    ("book", {"start": 599, "end": 650, "person": "cy", "wait": True}),
    ("block", {"start": 599, "end": 800}),
    ("move", {"booking": 2, "start": 599, "end": 650}),
    ("book_series",
     {"start": 599, "end": 650, "person": "cy", "every": 1, "times": 2}),
])
def test_nothing_is_put_before_now(store, do, fields):
    assert send(store, do, room="blue", **fields) == refused("past")
    assert numbers(store) == [1, 2]


def test_a_start_of_now_is_not_past(store):
    assert book(store, 660, 690)["ok"]
    assert send(store, "now", time=660) == OK
    assert send(store, "cancel", booking=3) == OK


@pytest.mark.parametrize("fields,code", [
    ({"room": "none"}, "unknown_room"),
    ({"people": 0}, "bad_value"),
    ({"people": 9}, "past"),
])
def test_place_of_past_in_the_error_order(store, fields, code):
    assert book(store, 0, 60, **fields) == refused(code)


@pytest.mark.parametrize("do,fields", [
    ("cancel", {"booking": 1}),
    ("move", {"booking": 1, "room": "blue", "start": 800, "end": 860}),
    ("swap", {"first": 1, "second": 2}),
    ("swap", {"first": 2, "second": 1}),
])
def test_started_booking_stays(store, do, fields):
    before = send(store, "bookings", room="blue")
    assert send(store, do, **fields) == refused("past")
    assert send(store, "bookings", room="blue") == before


def test_cancel_series_leaves_started_ones(store):
    send(store, "book_series", room="blue", start=800, end=860,
         person="cy", every=1, times=3)
    send(store, "now", time=801)
    assert send(store, "cancel_series", series=1) == {
        "ok": True, "cancelled": 2}
    assert numbers(store) == [1, 2, 3]
    assert send(store, "cancel_series", series=1) == refused("unknown_series")


def test_block_leaves_started_bookings(store):
    assert send(store, "block", room="blue", start=600, end=800)["ok"]
    assert numbers(store) == [1]
    assert kinds(store, "ann") == ["booked"]
    assert kinds(store, "bob") == ["booked", "cancelled"]


def test_remove_room_tells_only_of_upcoming_bookings(store):
    assert send(store, "remove_room", room="blue") == OK
    assert kinds(store, "ann") == ["booked"]
    assert kinds(store, "bob") == ["booked", "cancelled"]
    assert send(store, "cancel", booking=1) == refused("unknown_booking")


def test_waiting_request_ends_once_its_start_is_past(store):
    assert book(store, 700, 760, person="cy", wait=True)["waiting"] == 1
    send(store, "now", time=700)
    assert send(store, "cancel_waiting", waiting=1) == OK
    assert book(store, 700, 760, person="cy", wait=True)["waiting"] == 2
    send(store, "now", time=701)
    assert send(store, "cancel_waiting", waiting=2) == refused(
        "unknown_waiting")
    assert kinds(store, "cy") == []


def test_free_and_find_start_no_earlier_than_now(store):
    assert send(store, "free", room="blue")["free"] == [
        {"start": 660, "end": 700}, {"start": 760, "end": DAY}]
    send(store, "now", time=900)
    assert send(store, "free", room="blue")["free"] == [
        {"start": 900, "end": DAY}]
    assert send(store, "find", people=1, minutes=60) == {
        "ok": True, "room": "blue", "start": 900}


def test_day_defaults_to_the_present_one(store):
    send(store, "now", time=2 * DAY + 30)
    assert send(store, "free", room="blue")["free"] == [
        {"start": 2 * DAY + 30, "end": 3 * DAY}]
    assert send(store, "find", people=1, minutes=1)["start"] == 2 * DAY + 30
    assert send(store, "free", room="blue", day=0)["free"] == []
    assert send(store, "find", people=1, minutes=1, day=1) == refused(
        "nothing_free")
