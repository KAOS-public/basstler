import pytest
from conftest import refused

from store import Store


@pytest.fixture
def rooms(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=8)


def book(send, start=540, end=600, person="ann", room="blue"):
    return send("book", room=room, start=start, end=end, person=person)


def messages(send, person="ann", **fields):
    reply = send("messages", person=person, **fields)
    assert reply["ok"]
    return reply["messages"]


def message(kind, booking=1, room="blue", start=540, end=600):
    return {"kind": kind, "booking": booking, "room": room,
            "start": start, "end": end}


def test_unknown_person_has_no_messages(send):
    assert messages(send, "nobody") == []


def test_booked_moved_cancelled_oldest_first(send, rooms):
    book(send)
    send("move", booking=1, room="red", start=700, end=730)
    send("cancel", booking=1.0)
    assert messages(send) == [
        message("booked"),
        message("moved", room="red", start=700, end=730),
        message("cancelled", room="red", start=700, end=730)]


def test_move_to_the_same_place_is_told(send, rooms):
    book(send)
    send("move", booking=1, room="blue", start=540, end=600)
    assert messages(send) == [message("booked"), message("moved")]


def test_each_person_gets_only_their_own(send, rooms):
    book(send)
    book(send, person="bo", room="red")
    assert messages(send) == [message("booked")]
    assert messages(send, "bo") == [message("booked", 2, room="red")]


def test_refused_commands_send_nothing(send, rooms):
    book(send)
    assert book(send) == refused("taken")
    send("move", booking=1, room="green", start=0, end=10)
    send("cancel", booking=9)
    assert messages(send) == [message("booked")]


def test_person_that_cannot_be_hashed(send, rooms):
    book(send, person=["cy"])
    assert messages(send, ["cy"]) == [message("booked")]


def test_first_cuts_the_list(send, rooms):
    book(send)
    send("cancel", booking=1)
    assert messages(send, first=1) == [message("booked")]
    assert send("messages", person="ann", first=0) == refused("bad_value")


def test_one_command_sends_in_the_order_of_booking_numbers():
    store = Store()
    for room in ("blue", "red"):
        store.add_room(room, 8)
    store.book("blue", 700, 710, "ann", 1)
    store.book("red", 540, 600, "ann", 1)
    store.outbox.send()
    # Changed directly, to have them changed against the order of numbers.
    store.cancel(2)
    store.cancel(1)
    store.outbox.send()
    sent = store.outbox.sent_to("ann")
    assert [(m["kind"], m["booking"]) for m in sent[2:]] == [
        ("cancelled", 1), ("cancelled", 2)]
