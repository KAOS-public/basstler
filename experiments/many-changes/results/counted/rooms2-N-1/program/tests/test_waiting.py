import pytest

from commands import answer
from store import Store
from values import MINUTES_PER_DAY as DAY

OK = {"ok": True}


@pytest.fixture
def store():
    store = Store()
    send(store, "add_room", room="blue", seats=8)
    book(store, 540, 600, person="bob")
    return store


def send(store, do, **fields):
    return answer(store, {"do": do, **fields})


def book(store, start, end, person="ann", **fields):
    return send(store, "book", room="blue", start=start, end=end,
                person=person, **fields)


def wait(store, start=540, end=600, person="ann", **fields):
    return book(store, start, end, person, wait=True, **fields)


def waiting(store, **fields):
    return send(store, "waiting", room="blue", **fields)["waiting"]


def waiting_numbers(store):
    return [entry["waiting"] for entry in waiting(store)]


def booked(store):
    listed = send(store, "bookings", room="blue")["bookings"]
    return {entry["booking"]: entry["person"] for entry in listed}


def queued(number):
    return {"ok": True, "waiting": number}


def refused(code):
    return {"ok": False, "error": code}


def test_taken_booking_waits_and_is_listed_highest_first(store):
    assert wait(store) == queued(1)
    assert wait(store, person="cy", people=2) == queued(2)
    entry = {"start": 540, "end": 600}
    assert waiting(store) == [
        {"waiting": 2, **entry, "person": "cy", "people": 2},
        {"waiting": 1, **entry, "person": "ann", "people": 1},
    ]
    assert waiting(store, first=1) == waiting(store)[:1]
    assert booked(store) == {1: "bob"}
    assert send(store, "messages", person="ann")["messages"] == []


def test_free_booking_with_wait_is_booked_at_once(store):
    assert wait(store, 0, 10) == {"ok": True, "booking": 2, "minutes": 10}
    assert waiting(store) == []


@pytest.mark.parametrize("fields", [{}, {"wait": False}])
def test_without_wait_taken_is_refused(store, fields):
    assert book(store, 540, 600, **fields) == refused("taken")
    assert waiting(store) == []


@pytest.mark.parametrize("fields,code", [
    ({"people": 0}, "bad_value"),
    ({"people": 9}, "too_small"),
    ({"end": DAY + 1}, "outside_hours"),
])
def test_other_errors_still_refuse(store, fields, code):
    assert wait(store, **fields) == refused(code)
    assert waiting(store) == []


def test_over_quota_refuses_although_taken(store):
    send(store, "set_quota", person="ann", minutes=59)
    assert wait(store) == refused("over_quota")


def test_cancel_books_the_first_waiting_only(store):
    wait(store)
    wait(store, person="cy")
    assert send(store, "cancel", booking=1) == OK
    assert booked(store) == {2: "ann"}
    assert waiting_numbers(store) == [2]
    assert send(store, "messages", person="ann")["messages"] == [
        {"kind": "booked", "booking": 2, "room": "blue",
         "start": 540, "end": 600}]
    assert send(store, "cancel_waiting", waiting=1) == refused(
        "unknown_waiting")


def test_all_that_fit_are_booked_in_number_order(store):
    wait(store, 570, 600, person="cy")
    wait(store, 540, 600)
    wait(store, 540, 570, person="dee")
    send(store, "cancel", booking=1)
    assert booked(store) == {2: "cy", 3: "dee"}
    assert waiting_numbers(store) == [2]


@pytest.mark.parametrize("do,fields", [
    ("move", {"booking": 1, "room": "blue", "start": 0, "end": 60}),
    ("set_gap", {"room": "blue", "minutes": 0}),
])
def test_other_changes_book_waiting(store, do, fields):
    send(store, "set_gap", room="blue", minutes=10)
    wait(store, 600, 660)
    reply = send(store, do, **fields)
    assert reply["ok"]
    assert booked(store)[2] == "ann"


def test_answer_does_not_mention_the_new_booking(store):
    wait(store)
    moved = send(store, "move", booking=1, room="blue", start=0, end=60)
    assert moved == {"ok": True, "minutes": 60}


def test_rules_still_hold_when_retried(store):
    wait(store)
    send(store, "set_hours", open=600, close=700)
    send(store, "cancel", booking=1)
    assert waiting_numbers(store) == [1]
    send(store, "set_quota", person="ann", minutes=0)
    send(store, "set_hours", open=0, close=DAY)
    assert waiting_numbers(store) == [1]
    send(store, "set_quota", person="ann", minutes=None)
    assert booked(store) == {2: "ann"}


def test_reading_command_answers_before_retrying(store):
    wait(store)
    store.cancel(1)
    assert send(store, "bookings", room="blue")["bookings"] == []
    assert booked(store) == {2: "ann"}


def test_refused_command_does_not_retry(store):
    wait(store)
    store.cancel(1)
    send(store, "cancel", booking=9)
    assert [r.number for r in store.waitlist.entries()] == [1]


def test_cancel_waiting(store):
    wait(store)
    assert send(store, "cancel_waiting", waiting=1) == OK
    assert waiting(store) == []
    send(store, "cancel", booking=1)
    assert booked(store) == {}
    book(store, 540, 600)
    assert wait(store) == queued(2)


@pytest.mark.parametrize("number", [0, 1, "1", 1.0, [1], None])
def test_unknown_waiting(store, number):
    assert send(store, "cancel_waiting", waiting=number) == refused(
        "unknown_waiting")


def test_listing_errors(store):
    assert send(store, "waiting", room="none") == refused("unknown_room")
    assert send(store, "waiting", room="none", first=0) == refused("bad_value")
