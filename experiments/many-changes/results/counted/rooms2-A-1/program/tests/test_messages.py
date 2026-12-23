import pytest

from test_rooms import OK, refused


@pytest.fixture
def rooms(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=4)


def book(send, start=540, end=600, person="ann", **fields):
    return send("book", room="blue", start=start, end=end, person=person,
                **fields)


def messages(send, person="ann", **fields):
    return send("messages", person=person, **fields)["messages"]


def message(kind, booking=1, room="blue", start=540, end=600):
    return {"kind": kind, "booking": booking, "room": room, "start": start,
            "end": end}


def test_nobody_heard_of_has_no_messages(send):
    assert send("messages", person="ann") == {"ok": True, "messages": []}


def test_booked_moved_cancelled_oldest_first(send, rooms):
    book(send)
    send("move", booking=1, room="red", start=600, end=660)
    assert send("cancel", booking=1) == OK
    assert messages(send) == [
        message("booked"),
        message("moved", room="red", start=600, end=660),
        message("cancelled", room="red", start=600, end=660),
    ]


def test_move_to_the_same_place_is_a_move(send, rooms):
    book(send)
    send("move", booking=1, room="blue", start=540, end=600)
    assert messages(send) == [message("booked"), message("moved")]


def test_each_person_gets_only_their_own(send, rooms):
    book(send)
    book(send, 600, 660, person="bob")
    assert messages(send) == [message("booked")]
    assert messages(send, "bob") == [
        message("booked", booking=2, start=600, end=660)]


@pytest.mark.parametrize("person", [["ann", "bob"], {"name": "ann"}])
def test_person_that_does_not_hash(send, rooms, person):
    book(send, person=person)
    assert messages(send, person) == [message("booked")]


@pytest.mark.parametrize("do,fields", [
    ("book", {"room": "blue", "start": 540, "end": 600, "person": "ann"}),
    ("move", {"booking": 1, "room": "none", "start": 0, "end": 60}),
    ("move", {"booking": 1, "room": "red", "start": 60, "end": 60}),
    ("cancel", {"booking": 9}),
])
def test_refused_command_sends_nothing(send, rooms, do, fields):
    book(send)
    assert not send(do, **fields)["ok"]
    assert messages(send) == [message("booked")]


def test_first_shortens_the_messages(send, rooms):
    book(send)
    send("cancel", booking=1)
    assert messages(send, first=1) == [message("booked")]
    assert send("messages", person="ann", first=0) == refused("bad_value")


def test_several_changes_are_sent_in_the_order_of_the_numbers(send, rooms):
    book(send)
    book(send, 600, 660)
    # The store is used directly, to change them against their order.
    send.store.cancel(2)
    send.store.cancel(1)
    send.store.mailbox.deliver()
    assert [(m["kind"], m["booking"]) for m in messages(send)[2:]] == [
        ("cancelled", 1), ("cancelled", 2)]
