import pytest

from commands import answer
from store import Store


@pytest.fixture
def store():
    store = Store()
    send(store, "add_room", room="blue", seats=8)
    send(store, "add_room", room="red", seats=2)
    return store


def send(store, do, **fields):
    return answer(store, {"do": do, **fields})


def book(store, start, end, person="ann"):
    return send(store, "book", room="blue", start=start, end=end,
                person=person)


def messages(store, person="ann", **fields):
    reply = send(store, "messages", person=person, **fields)
    assert reply["ok"]
    return reply["messages"]


def message(kind, booking, room, start, end):
    return {"kind": kind, "booking": booking, "room": room,
            "start": start, "end": end}


def test_nobody_heard_of_has_no_messages(store):
    assert messages(store, "zoe") == []


def test_book_move_and_cancel_send_messages_oldest_first(store):
    book(store, 540, 600)
    send(store, "move", booking=1, room="red", start=600, end=660)
    send(store, "cancel", booking=1)
    assert messages(store) == [
        message("booked", 1, "blue", 540, 600),
        message("moved", 1, "red", 600, 660),
        message("cancelled", 1, "red", 600, 660),
    ]


def test_move_to_the_same_place_sends_a_message(store):
    book(store, 540, 600)
    send(store, "move", booking=1, room="blue", start=540, end=600)
    assert [m["kind"] for m in messages(store)] == ["booked", "moved"]


def test_messages_go_to_the_person_of_the_booking(store):
    book(store, 0, 10)
    book(store, 10, 20, person="bob")
    assert messages(store) == [message("booked", 1, "blue", 0, 10)]
    assert messages(store, "bob") == [message("booked", 2, "blue", 10, 20)]


def test_refused_commands_send_nothing(store):
    book(store, 0, 10)
    book(store, 0, 10)
    send(store, "move", booking=1, room="blue", start=5, end=5)
    send(store, "cancel", booking=9)
    assert messages(store) == [message("booked", 1, "blue", 0, 10)]


def test_messages_of_one_command_follow_the_booking_numbers(store):
    # No command ends bookings against their numbers, so the store is used.
    store.book("blue", 0, 10, "ann", 1)
    store.book("blue", 10, 20, "ann", 1)
    store.mailbox.send()
    store.cancel(2)
    store.cancel(1)
    store.mailbox.send()
    assert [m["booking"] for m in messages(store)[2:]] == [1, 2]


def test_messages_can_carry_first(store):
    book(store, 0, 10)
    book(store, 10, 20)
    assert messages(store, first=1) == [message("booked", 1, "blue", 0, 10)]
    assert send(store, "messages", person="ann", first=0) == {
        "ok": False, "error": "bad_value"}
