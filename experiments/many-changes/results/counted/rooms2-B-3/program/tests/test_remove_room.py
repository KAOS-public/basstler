import pytest

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def book(run, room="blue", start=540, end=600, person="ann", **more):
    return run("book", room=room, start=start, end=end, person=person, **more)


def remove(run, room="blue"):
    return run("remove_room", room=room)


def add(run, room="blue", seats=8):
    return run("add_room", room=room, seats=seats)


def test_removed_room_is_gone(blue):
    assert remove(blue) == OK
    assert blue("rooms") == {**OK, "rooms": []}
    assert blue("bookings", room="blue") == refused("unknown_room")
    assert remove(blue) == refused("unknown_room")


@pytest.mark.parametrize("name", ["red", " blue ", "Blue"])
def test_unknown_room(blue, name):
    assert remove(blue, name) == refused("unknown_room")
    assert blue("rooms")["rooms"] == [{"room": "blue", "seats": 8}]


def test_bookings_are_cancelled_with_messages(blue):
    add(blue, "red")
    book(blue, start=700, end=800)
    book(blue, "red")
    book(blue)
    remove(blue)
    sent = blue("messages", person="ann")["messages"][3:]
    assert [(m["kind"], m["booking"], m["room"]) for m in sent] == [
        ("cancelled", 1, "blue"), ("cancelled", 3, "blue")]
    assert blue("cancel", booking=1) == refused("unknown_booking")
    assert len(blue("bookings", room="red")["bookings"]) == 1


def test_new_room_has_nothing_of_the_old_one(blue):
    blue("set_gap", room="blue", minutes=30)
    book(blue)
    book(blue, person="bob", wait=True)
    blue("block", room="blue", start=0, end=100)
    remove(blue)
    assert add(blue, seats=2) == OK
    assert blue("rooms")["rooms"] == [{"room": "blue", "seats": 2}]
    assert blue("bookings", room="blue")["bookings"] == []
    assert blue("waiting", room="blue")["waiting"] == []
    assert blue("blocks", room="blue")["blocks"] == []
    assert blue("free", room="blue")["free"] == [{"start": 0, "end": 1440}]
    assert blue("set_gap", room="blue", minutes=0)["before"] == 0
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert blue("unblock", block=1) == refused("unknown_block")
    assert book(blue)["booking"] == 2
    assert blue("block", room="blue", start=0, end=9)["block"] == 2
    assert book(blue, person="bob", wait=True) == {**OK, "waiting": 2}


def test_other_rooms_keep_blocks_and_waiting(blue):
    add(blue, "red")
    blue("block", room="red", start=0, end=100)
    book(blue, "red")
    book(blue, "red", person="bob", wait=True)
    remove(blue)
    assert len(blue("blocks", room="red")["blocks"]) == 1
    assert len(blue("waiting", room="red")["waiting"]) == 1


def test_series_keeps_its_bookings_in_other_rooms(blue):
    add(blue, "red")
    blue("book_series", room="blue", start=540, end=600, person="ann",
         every=1, times=2)
    blue("move", booking=2, room="red", start=540, end=600)
    remove(blue)
    assert blue("cancel_series", series=1) == {**OK, "cancelled": 1}


def test_freed_quota_books_the_waiting_of_another_room(blue):
    add(blue, "red")
    book(blue, "red", person="bob")
    book(blue, "red", wait=True)
    blue("set_quota", person="ann", minutes=60)
    book(blue)
    blue("cancel", booking=1)
    assert blue("bookings", room="red")["bookings"] == []
    remove(blue)
    booked = blue("bookings", room="red")["bookings"]
    assert [b["person"] for b in booked] == ["ann"]
