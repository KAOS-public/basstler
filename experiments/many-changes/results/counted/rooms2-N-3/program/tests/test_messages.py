import pytest

from commands import COMMANDS, Command
from helpers import OK, refused


def book(send, start, end, person="ann", room="blue"):
    return send("book", room=room, start=start, end=end, person=person)


def message(kind, booking, start, end, room="blue"):
    return {"kind": kind, "booking": booking, "room": room, "start": start,
            "end": end}


def messages(send, person="ann", **fields):
    return send("messages", person=person, **fields)["messages"]


def test_person_nobody_heard_of_has_no_messages(send):
    assert send("messages", person="zoe") == {**OK, "messages": []}


def test_book_move_and_cancel_each_send_one_message_oldest_first(blue):
    blue("add_room", room="red", seats=4)
    book(blue, 540, 600)
    blue("move", booking=1, room="red", start=600, end=690)
    blue("cancel", booking=1)
    assert messages(blue) == [
        message("booked", 1, 540, 600),
        message("moved", 1, 600, 690, room="red"),
        message("cancelled", 1, 600, 690, room="red"),
    ]


def test_move_to_the_same_place_is_still_a_move(blue):
    book(blue, 0, 60)
    blue("move", booking=1, room="blue", start=0, end=60)
    assert messages(blue)[1:] == [message("moved", 1, 0, 60)]


def test_each_person_gets_only_their_own(blue):
    book(blue, 0, 60)
    book(blue, 60, 120, person="bob")
    assert messages(blue) == [message("booked", 1, 0, 60)]
    assert messages(blue, "bob") == [message("booked", 2, 60, 120)]


@pytest.mark.parametrize("do, fields, error", [
    ("book", {"room": "blue", "start": 0, "end": 60, "person": "ann"},
     "taken"),
    ("move", {"booking": 1, "room": "green", "start": 0, "end": 60},
     "unknown_room"),
    ("cancel", {"booking": 9}, "unknown_booking"),
])
def test_refused_command_sends_nothing(blue, do, fields, error):
    book(blue, 0, 60)
    assert blue(do, **fields) == refused(error)
    assert messages(blue) == [message("booked", 1, 0, 60)]


def test_first_shortens_the_list(blue):
    book(blue, 0, 60)
    book(blue, 60, 120)
    assert messages(blue, first=1) == [message("booked", 1, 0, 60)]
    assert blue("messages", person="ann", first=0) == refused("bad_value")


def test_several_bookings_of_one_command_go_by_number(blue, monkeypatch):
    def cancel_backwards(store, request):
        for number in (2, 1):
            store.cancel(number)
        return {}

    monkeypatch.setitem(COMMANDS, "cancel_all", Command(cancel_backwards))
    book(blue, 0, 60)
    book(blue, 60, 120)
    blue("cancel_all")
    assert messages(blue)[2:] == [
        message("cancelled", 1, 0, 60),
        message("cancelled", 2, 60, 120),
    ]
