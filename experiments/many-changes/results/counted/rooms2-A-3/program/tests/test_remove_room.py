import pytest
from conftest import OK, refused


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=8)


def book(send, start=540, room="blue", person="ann", **fields):
    return send("book", room=room, start=start, end=start + 60,
                person=person, **fields)


def remove(send, room="blue"):
    return send("remove_room", room=room)


def test_removed_room_is_gone(send, blue):
    assert remove(send) == OK
    assert send("rooms")["rooms"] == [{"room": "red", "seats": 8}]
    for do in ("bookings", "waiting", "blocks", "free"):
        assert send(do, room="blue") == refused("unknown_room")
    assert book(send) == refused("unknown_room")
    assert remove(send) == refused("unknown_room")


def test_unknown_room_changes_nothing(send, blue):
    book(send)
    assert remove(send, "green") == refused("unknown_room")
    assert len(send("bookings", room="blue")["bookings"]) == 1


def test_bookings_are_cancelled_with_messages(send, blue):
    book(send, 700)
    book(send)
    book(send, room="red", person="bo")
    remove(send)
    sent = send("messages", person="ann")["messages"]
    assert [(m["kind"], m["booking"], m["room"]) for m in sent[2:]] == [
        ("cancelled", 1, "blue"), ("cancelled", 2, "blue")]
    assert len(send("messages", person="bo")["messages"]) == 1
    assert len(send("bookings", room="red")["bookings"]) == 1
    assert send("cancel", booking=1) == refused("unknown_booking")


def test_waiting_requests_and_blocks_end(send, blue):
    book(send)
    book(send, person="bo", wait=True)
    send("block", room="blue", start=0, end=60)
    book(send, room="red")
    book(send, room="red", person="cy", wait=True)
    send("block", room="red", start=0, end=60)
    remove(send)
    assert send("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert send("unblock", block=1) == refused("unknown_block")
    assert len(send("waiting", room="red")["waiting"]) == 1
    assert len(send("blocks", room="red")["blocks"]) == 1
    assert send("messages", person="bo")["messages"] == []


def test_series_of_the_room_is_cancelled(send, blue):
    send("book_series", room="blue", start=0, end=60, person="ann",
         every=1, times=2)
    remove(send)
    assert send("cancel_series", series=1) == refused("unknown_series")


def test_series_keeps_its_bookings_in_other_rooms(send, blue):
    send("book_series", room="blue", start=0, end=60, person="ann",
         every=1, times=2)
    send("move", booking=2, room="red", start=0, end=60)
    remove(send)
    assert send("cancel_series", series=1) == {"ok": True, "cancelled": 1}


def test_freed_quota_books_a_waiting_request_elsewhere(send, blue):
    send("set_quota", person="ann", minutes=60)
    book(send, room="red", person="bo")
    book(send, room="red", wait=True)
    book(send, 700)
    send("cancel", booking=1)
    assert send("bookings", room="red")["bookings"] == []
    remove(send)
    assert [b["person"]
            for b in send("bookings", room="red")["bookings"]] == ["ann"]


def test_new_room_of_the_name_has_nothing_of_the_old(send, blue):
    send("set_gap", room="blue", minutes=30)
    book(send)
    book(send, person="bo", wait=True)
    send("block", room="blue", start=0, end=60)
    remove(send)
    assert send("add_room", room="blue", seats=2) == OK
    for do, key in (("bookings", "bookings"), ("waiting", "waiting"),
                    ("blocks", "blocks")):
        assert send(do, room="blue")[key] == []
    assert send("free", room="blue")["free"] == [{"start": 0, "end": 1440}]
    assert send("set_gap", room="blue", minutes=0) == {
        "ok": True, "before": 0}
    assert book(send, people=3) == refused("too_small")
    # Numbers are not used again.
    assert book(send)["booking"] == 2
