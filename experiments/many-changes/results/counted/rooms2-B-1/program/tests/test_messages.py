"""The messages that persons get about their bookings."""
import pytest

from conftest import refused
from messages import Change, Mailbox
from hotel import Booking


def message(kind, booking, room, start, end):
    return {"kind": kind, "booking": booking, "room": room,
            "start": start, "end": end}


def messages_of(send, person, **fields):
    answer = send("messages", person=person, **fields)
    assert answer["ok"]
    return answer["messages"]


def test_nobody_heard_of(send):
    assert send("messages", person="ann") == {"ok": True, "messages": []}


def test_booked_moved_cancelled_oldest_first(blue):
    blue("add_room", room="red", seats=4)
    blue("book", room="blue", start=540.0, end=600.0, person="ann")
    blue("move", booking=1.0, room="red", start=600, end=700)
    blue("cancel", booking=1.0)
    found = messages_of(blue, "ann")
    assert found == [message("booked", 1, "blue", 540, 600),
                     message("moved", 1, "red", 600, 700),
                     message("cancelled", 1, "red", 600, 700)]
    assert repr(found[2]["booking"]) == "1"
    assert repr(found[0]["start"]) == "540"


def test_move_that_changes_nothing_sends_moved(blue):
    blue("book", room="blue", start=0, end=10, person="ann")
    blue("move", booking=1, room="blue", start=0, end=10)
    assert messages_of(blue, "ann")[1] == message("moved", 1, "blue", 0, 10)


def test_only_the_person_of_the_booking(blue):
    blue("book", room="blue", start=0, end=10, person="ann")
    blue("book", room="blue", start=10, end=20, person="Ann")
    assert messages_of(blue, "ann") == [message("booked", 1, "blue", 0, 10)]
    assert messages_of(blue, "Ann") == [message("booked", 2, "blue", 10, 20)]


@pytest.mark.parametrize("do, fields", [
    ("book", {"room": "blue", "start": 0, "end": 10, "person": "ann"}),
    ("move", {"booking": 1, "room": "no", "start": 0, "end": 10}),
    ("cancel", {"booking": 2}),
])
def test_refused_command_sends_nothing(blue, do, fields):
    blue("book", room="blue", start=0, end=10, person="ann")
    assert not blue(do, **fields)["ok"]
    assert len(messages_of(blue, "ann")) == 1


def test_first_keeps_the_oldest(blue):
    blue("book", room="blue", start=0, end=10, person="ann")
    blue("cancel", booking=1)
    assert messages_of(blue, "ann", first=1) == [
        message("booked", 1, "blue", 0, 10)]
    assert blue("messages", person="ann", first=0) == refused("bad_value")


def test_several_bookings_in_the_order_of_their_numbers():
    mailbox = Mailbox()
    later = Booking(2, 0, 10, "ann", 1)
    earlier = Booking(1, 20, 30, "ann", 1)
    mailbox.send(Change("cancelled", "blue", later),
                 Change("moved", "red", earlier))
    assert mailbox.sent_to("ann") == [message("moved", 1, "red", 20, 30),
                                      message("cancelled", 2, "blue", 0, 10)]
