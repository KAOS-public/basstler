from helpers import OK, book, refused


def remove(run, room="blue"):
    return run("remove_room", room=room)


def rebuild(run):
    assert remove(run) == OK
    assert run("add_room", room="blue", seats=2) == OK


def sent(run, person="ann"):
    return [(m["kind"], m["booking"], m["room"])
            for m in run("messages", person=person)["messages"]]


def test_removed_room_is_unknown(run):
    assert remove(run) == OK
    assert run("rooms") == {"ok": True, "rooms": []}
    assert remove(run) == refused("unknown_room")
    assert book(run, 0, 10) == refused("unknown_room")
    assert run("free", room="blue", day=0) == refused("unknown_room")


def test_cancels_its_bookings_by_number(run):
    run("add_room", room="red", seats=4)
    book(run, 500, 600)
    book(run, 100, 200)
    book(run, 700, 800)
    book(run, 900, 950, room="red")
    run("move", booking=3, room="red", start=700, end=800)
    run("move", booking=4, room="blue", start=900, end=950)
    before = len(sent(run))
    remove(run)
    assert sent(run)[before:] == [
        ("cancelled", 1, "blue"), ("cancelled", 2, "blue"),
        ("cancelled", 4, "blue")]
    assert run("cancel", booking=1) == refused("unknown_booking")
    assert run("cancel", booking=3) == OK


def test_series(run):
    run("book_series", room="blue", start=0, end=10, person="ann",
        every=1, times=2)
    remove(run)
    assert run("cancel_series", series=1) == refused("unknown_series")


def test_new_room_has_nothing_of_the_old_one(run):
    book(run, 0, 100)
    run("set_gap", room="blue", minutes=30)
    run("book", room="blue", start=0, end=100, person="bob", wait=True)
    run("block", room="blue", start=200, end=300)
    rebuild(run)
    assert run("bookings", room="blue") == {"ok": True, "bookings": []}
    assert run("waiting", room="blue") == {"ok": True, "waiting": []}
    assert run("free", room="blue", day=0)["free"] == [
        {"start": 0, "end": 1440}]
    assert run("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert run("unblock", block=1) == refused("unknown_block")
    assert sent(run, "bob") == []
    assert book(run, 0, 100) == {"ok": True, "booking": 2}
    assert book(run, 100, 110) == {"ok": True, "booking": 3}
    assert run("block", room="blue", start=200, end=300)["block"] == 2
    assert run("book", room="blue", start=0, end=100, person="bob",
               wait=True) == {"ok": True, "waiting": 2}


def test_freed_quota_admits_a_request_elsewhere(run):
    run("add_room", room="red", seats=4)
    book(run, 0, 100, room="red", person="bob")
    run("book", room="red", start=0, end=100, person="ann", wait=True)
    run("set_quota", person="ann", minutes=100)
    book(run, 200, 300)
    run("cancel", booking=1)
    assert len(run("waiting", room="red")["waiting"]) == 1
    remove(run)
    assert sent(run)[1:] == [("cancelled", 2, "blue"), ("booked", 3, "red")]
