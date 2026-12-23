import pytest

from helpers import OK, refused


def book(send, start=0, end=60, person="ann", room="blue", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def remove(send, room="blue"):
    return send("remove_room", room=room)


def test_removed_room_is_gone(blue):
    assert remove(blue) == OK
    assert blue("rooms") == {**OK, "rooms": []}
    assert blue("bookings", room="blue") == refused("unknown_room")
    assert remove(blue) == refused("unknown_room")


@pytest.mark.parametrize("room", ["red", " blue "])
def test_unknown_room(blue, room):
    assert remove(blue, room) == refused("unknown_room")
    assert blue("rooms")["rooms"] == [{"room": "blue", "seats": 8}]


def test_bookings_are_cancelled_with_messages_by_number(blue):
    book(blue, 60, 120)
    book(blue, 0, 60)
    remove(blue)
    assert blue("cancel", booking=1) == refused("unknown_booking")
    sent = blue("messages", person="ann")["messages"]
    assert [(m["kind"], m["booking"], m["start"]) for m in sent[2:]] == [
        ("cancelled", 1, 60), ("cancelled", 2, 0),
    ]


def test_waiting_requests_and_blocks_end(blue):
    book(blue)
    book(blue, person="bob", wait=True)
    blue("block", room="blue", start=600, end=660)
    remove(blue)
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert blue("unblock", block=1) == refused("unknown_block")
    assert blue("messages", person="bob") == {**OK, "messages": []}


def test_new_room_of_the_name_has_nothing_of_the_old_one(blue):
    blue("set_gap", room="blue", minutes=15)
    book(blue)
    book(blue, person="bob", wait=True)
    blue("block", room="blue", start=600, end=660)
    remove(blue)
    assert blue("add_room", room="blue", seats=2) == OK
    assert blue("rooms")["rooms"] == [{"room": "blue", "seats": 2}]
    for do, field in [("bookings", "bookings"), ("waiting", "waiting"),
                      ("blocks", "blocks")]:
        assert blue(do, room="blue")[field] == []
    assert blue("free", room="blue")["free"] == [{"start": 0, "end": 1440}]
    assert blue("set_gap", room="blue", minutes=0)["before"] == 0
    assert book(blue)["booking"] == 2


def test_other_rooms_keep_theirs_and_series_keep_moved_bookings(blue):
    blue("add_room", room="red", seats=4)
    blue("book_series", room="blue", start=0, end=60, person="ann", every=1,
         times=2)
    blue("move", booking=2, room="red", start=0, end=60)
    blue("block", room="red", start=600, end=660)
    book(blue, room="red", person="bob", wait=True)
    remove(blue)
    assert len(blue("bookings", room="red")["bookings"]) == 1
    assert len(blue("waiting", room="red")["waiting"]) == 1
    assert len(blue("blocks", room="red")["blocks"]) == 1
    assert blue("cancel_series", series=1) == {**OK, "cancelled": 1}


def test_freed_quota_lets_a_request_of_another_room_be_booked(blue):
    blue("add_room", room="red", seats=4)
    book(blue)
    book(blue, 0, 60, person="bob", room="red")
    book(blue, 0, 60, room="red", wait=True)
    blue("set_quota", person="ann", minutes=60)
    blue("cancel", booking=2)
    assert len(blue("waiting", room="red")["waiting"]) == 1
    remove(blue)
    assert blue("bookings", room="red")["bookings"][0]["person"] == "ann"
