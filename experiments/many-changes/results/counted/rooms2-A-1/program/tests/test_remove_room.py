import pytest

from test_rooms import OK, refused


@pytest.fixture
def rooms(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=4)


def book(send, room="blue", start=540, end=600, person="ann", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def remove(send, room="blue"):
    return send("remove_room", room=room)


def messages(send, person):
    return [(m["kind"], m["booking"], m["room"])
            for m in send("messages", person=person)["messages"]]


def test_removed_room_is_unknown(send, rooms):
    assert remove(send) == OK
    assert send("rooms")["rooms"] == [{"room": "red", "seats": 4}]
    assert send("bookings", room="blue") == refused("unknown_room")
    assert book(send) == refused("unknown_room")
    assert remove(send) == refused("unknown_room")


@pytest.mark.parametrize("name", ["none", " blue "])
def test_unknown_room_is_not_removed(send, rooms, name):
    assert remove(send, name) == refused("unknown_room")
    assert len(send("rooms")["rooms"]) == 2


def test_bookings_are_cancelled_with_messages(send, rooms):
    book(send)
    send("book_series", room="blue", start=600, end=660, person="bob",
         every=1, times=2)
    book(send, "red")
    remove(send)
    assert messages(send, "ann") == [
        ("booked", 1, "blue"), ("booked", 4, "red"), ("cancelled", 1, "blue")]
    assert messages(send, "bob")[2:] == [
        ("cancelled", 2, "blue"), ("cancelled", 3, "blue")]
    assert send("cancel", booking=1) == refused("unknown_booking")
    assert send("cancel_series", series=1) == refused("unknown_series")
    assert [b["booking"]
            for b in send("bookings", room="red")["bookings"]] == [4]


def test_waiting_requests_and_blocks_end(send, rooms):
    book(send)
    book(send, person="bob", wait=True)
    send("block", room="blue", start=0, end=60)
    book(send, "red")
    book(send, "red", person="cid", wait=True)
    send("block", room="red", start=0, end=60)
    remove(send)
    assert send("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert send("unblock", block=1) == refused("unknown_block")
    assert len(send("waiting", room="red")["waiting"]) == 1
    assert len(send("blocks", room="red")["blocks"]) == 1


def test_new_room_of_the_name_has_nothing_of_the_old_one(send, rooms):
    send("set_gap", room="blue", minutes=30)
    book(send)
    book(send, person="bob", wait=True)
    send("block", room="blue", start=0, end=60)
    remove(send)
    assert send("add_room", room="blue", seats=2) == OK
    assert send("bookings", room="blue")["bookings"] == []
    assert send("waiting", room="blue")["waiting"] == []
    assert send("blocks", room="blue")["blocks"] == []
    assert send("free", room="blue")["free"] == [{"start": 0, "end": 1440}]
    assert send("set_gap", room="blue", minutes=0)["before"] == {"minutes": 0}
    assert messages(send, "bob") == []


def test_cancelled_bookings_free_the_quota_for_waiting_ones(send, rooms):
    send("set_quota", person="ann", minutes=60)
    book(send, "red", person="bob")
    book(send, "red", person="ann", wait=True)
    book(send)
    send("cancel", booking=1)
    assert send("bookings", room="red")["bookings"] == []
    remove(send)
    assert [b["person"]
            for b in send("bookings", room="red")["bookings"]] == ["ann"]
