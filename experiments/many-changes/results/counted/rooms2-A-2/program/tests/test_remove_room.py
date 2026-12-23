OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def book(ask, start=540, end=600, room="blue", person="ann", **fields):
    return ask(
        "book", room=room, start=start, end=end, person=person, **fields
    )


def remove(ask, room="blue"):
    return ask("remove_room", room=room)


def add_again(ask, seats=8):
    return ask("add_room", room="blue", seats=seats)


def test_removed_room_is_gone(blue):
    blue("add_room", room="red", seats=4)
    assert remove(blue) == OK
    assert blue("rooms")["rooms"] == [{"room": "red", "seats": 4}]
    assert book(blue) == refused("unknown_room")
    assert blue("bookings", room="blue") == refused("unknown_room")
    assert remove(blue) == refused("unknown_room")


def test_unknown_room(ask):
    assert remove(ask) == refused("unknown_room")


def test_bookings_are_cancelled_with_messages(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 600, 660)
    book(blue, room="red")
    book(blue)
    remove(blue)
    sent = blue("messages", person="ann")["messages"][-2:]
    assert [(m["kind"], m["booking"], m["room"]) for m in sent] == [
        ("cancelled", 1, "blue"), ("cancelled", 3, "blue"),
    ]
    assert blue("cancel", booking=1) == refused("unknown_booking")
    assert len(blue("bookings", room="red")["bookings"]) == 1


def test_waiting_requests_end(blue):
    blue("add_room", room="red", seats=8)
    for room in ("blue", "red"):
        book(blue, room=room)
        book(blue, room=room, person="bob", wait=True)
    remove(blue)
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert [w["waiting"] for w in blue("waiting", room="red")["waiting"]] == [2]
    add_again(blue)
    assert blue("waiting", room="blue")["waiting"] == []
    assert blue("bookings", room="blue")["bookings"] == []


def test_blocks_end(blue):
    blue("add_room", room="red", seats=8)
    blue("block", room="blue", start=0, end=100)
    blue("block", room="red", start=0, end=100)
    remove(blue)
    assert blue("unblock", block=1) == refused("unknown_block")
    assert [b["block"] for b in blue("blocks", room="red")["blocks"]] == [2]
    add_again(blue)
    assert blue("blocks", room="blue")["blocks"] == []
    assert book(blue, 0, 100)["ok"]
    assert blue("block", room="blue", start=200, end=300)["block"] == 3


def test_new_room_of_the_name_has_nothing_of_the_old(blue):
    blue("set_gap", room="blue", minutes=30)
    book(blue)
    remove(blue)
    assert add_again(blue, seats=2) == OK
    assert blue("rooms")["rooms"] == [{"room": "blue", "seats": 2}]
    assert blue("set_gap", room="blue", minutes=0)["before"] == {"minutes": 0}
    assert book(blue)["booking"] == 2


def test_series_of_the_room_is_over(blue):
    blue(
        "book_series", room="blue", start=0, end=60, person="ann",
        every=1, times=2,
    )
    remove(blue)
    assert blue("cancel_series", series=1) == refused("unknown_series")


def test_series_keeps_bookings_moved_elsewhere(blue):
    blue("add_room", room="red", seats=8)
    blue(
        "book_series", room="blue", start=0, end=60, person="ann",
        every=1, times=2,
    )
    blue("move", booking=2, room="red", start=0, end=60)
    remove(blue)
    assert blue("cancel_series", series=1) == {"ok": True, "cancelled": 1}


def test_freed_quota_lets_a_request_elsewhere_through(blue):
    blue("add_room", room="red", seats=8)
    book(blue, room="red", person="bob")
    assert book(blue, room="red", wait=True)["waiting"] == 1
    book(blue)
    blue("set_quota", person="ann", minutes=60)
    blue("cancel", booking=1)
    assert blue("bookings", room="red")["bookings"] == []
    remove(blue)
    assert len(blue("bookings", room="red")["bookings"]) == 1
