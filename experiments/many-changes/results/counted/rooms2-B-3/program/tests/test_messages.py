import pytest

from booking_system import BookingSystem
from test_rooms import OK, refused


def messages(run, person="ann", **fields):
    return run("messages", person=person, **fields)["messages"]


def message(kind, booking=1, room="blue", start=540, end=600):
    return {"kind": kind, "booking": booking, "room": room, "start": start,
            "end": end}


@pytest.fixture
def booked(blue):
    """Ann has booking 1 in `blue`; there is also the room `red`."""
    blue("add_room", room="red", seats=2)
    blue("book", room="blue", start=540, end=600, person="ann")
    return blue


def test_unknown_person_has_an_empty_list(run):
    assert run("messages", person="ann") == {**OK, "messages": []}


def test_booking_moving_and_cancelling_send_messages_oldest_first(booked):
    booked("move", booking=1, room="red", start=600, end=660)
    booked("cancel", booking=1)
    assert messages(booked) == [
        message("booked"),
        message("moved", room="red", start=600, end=660),
        message("cancelled", room="red", start=600, end=660),
    ]


def test_move_to_the_same_place_is_a_move(booked):
    booked("move", booking=1, room="blue", start=540, end=600)
    assert messages(booked) == [message("booked"), message("moved")]


def test_messages_go_to_the_person_of_the_booking_only(booked):
    booked("book", room="red", start=0, end=10, person="Ann")
    booked("move", booking=1, room="blue", start=700, end=800, person="Ann")
    assert len(messages(booked)) == 2
    assert messages(booked, "Ann") == [
        message("booked", booking=2, room="red", start=0, end=10)]


@pytest.mark.parametrize("do,fields", [
    ("book", {"room": "blue", "start": 550, "end": 560, "person": "ann"}),
    ("move", {"booking": 1, "room": "x", "start": 0, "end": 10}),
    ("cancel", {"booking": 9}),
    ("set_hours", {"open": 700, "close": 800}),
    ("set_gap", {"room": "blue", "minutes": 5}),
    ("bookings", {"room": "blue"}),
])
def test_other_commands_send_nothing(booked, do, fields):
    booked(do, **fields)
    assert messages(booked) == [message("booked")]


def test_first_keeps_the_oldest(booked):
    booked("cancel", booking=1)
    assert messages(booked, first=1) == [message("booked")]
    assert len(messages(booked, first=5)) == 2
    assert booked("messages", person="ann", first=0) == refused("bad_value")


def test_several_bookings_of_one_command_are_sent_by_number():
    system = BookingSystem()
    system.answer({"do": "add_room", "room": "blue", "seats": 8})
    for start in (0, 100):
        system.answer({"do": "book", "room": "blue", "start": start,
                       "end": start + 10, "person": "ann"})
    for number in (2, 1):
        system.drop_booking(system.bookings[number])
    system.messages.send()
    sent = system.messages.of("ann")[2:]
    assert [m["booking"] for m in sent] == [1, 2]
