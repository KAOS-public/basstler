"""Removing a room."""
from conftest import move, refused

OK = {"ok": True}


def book(send, start=540, end=600, person="ann", room="blue", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def remove(send, room="blue"):
    return send("remove_room", room=room)


def test_removes_the_room(blue):
    assert remove(blue) == OK
    assert blue("rooms")["rooms"] == []
    assert blue("bookings", room="blue") == refused("unknown_room")
    assert remove(blue) == refused("unknown_room")


def test_name_is_taken_as_given(blue):
    assert remove(blue, " blue ") == refused("unknown_room")


def test_bookings_are_cancelled_in_number_order(blue):
    book(blue, 700, 760)
    book(blue, 540, 600)
    blue("set_hours", open=0, close=100)
    remove(blue)
    sent = blue("messages", person="ann")["messages"][2:]
    assert sent == [
        {"kind": "cancelled", "booking": 1, "room": "blue",
         "start": 700, "end": 760},
        {"kind": "cancelled", "booking": 2, "room": "blue",
         "start": 540, "end": 600}]
    assert blue("cancel", booking=1) == refused("unknown_booking")


def test_new_room_has_nothing_of_the_old(blue):
    blue("set_gap", room="blue", minutes=30)
    book(blue)
    book(blue, person="bo", wait=True)
    blue("block", room="blue", start=700, end=800)
    remove(blue)
    assert blue("add_room", room="blue", seats=2) == OK
    assert blue("bookings", room="blue")["bookings"] == []
    assert blue("waiting", room="blue")["waiting"] == []
    assert blue("blocks", room="blue")["blocks"] == []
    assert blue("free", room="blue")["free"] == [{"start": 0, "end": 1440}]
    assert blue("set_gap", room="blue", minutes=0)["before"] == 0
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert blue("unblock", block=1) == refused("unknown_block")
    assert book(blue)["booking"] == 2
    assert book(blue, wait=True)["waiting"] == 2
    assert blue("block", room="blue", start=0, end=1)["block"] == 2


def test_other_rooms_keep_theirs(blue):
    blue("add_room", room="red", seats=2)
    blue("book_series", room="blue", start=540, end=600, person="ann",
         every=1, times=2)
    move(blue, 540, 600, room="red")
    book(blue, 540, 600, "bo", room="red", wait=True)
    blue("block", room="red", start=700, end=800)
    remove(blue)
    assert len(blue("bookings", room="red")["bookings"]) == 1
    assert len(blue("waiting", room="red")["waiting"]) == 1
    assert len(blue("blocks", room="red")["blocks"]) == 1
    assert blue("cancel_series", series=1) == {"ok": True, "cancelled": 1}


def test_series_with_no_booking_left_is_gone(blue):
    blue("book_series", room="blue", start=540, end=600, person="ann",
         every=1, times=2)
    remove(blue)
    assert blue("cancel_series", series=1) == refused("unknown_series")


def test_freed_quota_lets_a_waiting_request_be_booked(blue):
    blue("add_room", room="red", seats=2)
    book(blue, room="red", person="bo")
    book(blue, room="red", wait=True)
    book(blue)
    blue("set_quota", person="ann", minutes=60)
    blue("cancel", booking=1)
    assert blue("waiting", room="red")["waiting"] != []
    remove(blue)
    assert blue("waiting", room="red")["waiting"] == []
