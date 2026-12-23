import pytest

from helpers import OK, refused, send
from store import Store


@pytest.fixture
def store():
    """An empty store with two rooms."""
    store = Store()
    for name in ("blue", "red"):
        send(store, "add_room", room=name, seats=8)
    return store


def book(store, start=540, end=600, room="blue", person="ann", **fields):
    return send(store, "book", room=room, start=start, end=end,
                person=person, **fields)


def remove(store, room="blue"):
    return send(store, "remove_room", room=room)


def listed(store, do, room="blue"):
    return send(store, do, room=room)[do]


def test_removed_room_is_gone(store):
    assert remove(store) == OK
    assert send(store, "rooms")["rooms"] == [{"room": "red", "seats": 8}]
    assert book(store) == refused("unknown_room")
    for do in ("bookings", "waiting", "blocks", "free"):
        assert send(store, do, room="blue") == refused("unknown_room")


def test_unknown_room_cannot_be_removed(store):
    assert remove(store, "green") == refused("unknown_room")
    remove(store)
    assert remove(store) == refused("unknown_room")


def test_bookings_are_cancelled_with_messages_in_number_order(store):
    book(store, 700, 760)
    book(store, 540, 600)
    book(store, 540, 600, room="red")
    remove(store)
    sent = send(store, "messages", person="ann")["messages"]
    assert [(m["kind"], m["booking"]) for m in sent[3:]] == [
        ("cancelled", 1), ("cancelled", 2)]
    assert send(store, "cancel", booking=1) == refused("unknown_booking")
    assert [b["booking"] for b in listed(store, "bookings", "red")] == [3]


def test_cancelled_bookings_no_longer_count(store):
    send(store, "set_quota", person="ann", minutes=60)
    book(store)
    remove(store)
    assert book(store, room="red") == {"ok": True, "booking": 2, "minutes": 60}


def test_series_loses_the_bookings_of_the_room(store):
    send(store, "book_series", room="blue", start=540, end=600,
         person="ann", every=1, times=2)
    remove(store)
    assert send(store, "cancel_series", series=1) == refused("unknown_series")


def test_waiting_requests_and_blocks_of_the_room_end(store):
    for room in ("blue", "red"):
        book(store, room=room)
        book(store, room=room, wait=True)
        send(store, "block", room=room, start=700, end=800)
    remove(store)
    assert send(store, "cancel_waiting", waiting=1) == refused(
        "unknown_waiting")
    assert send(store, "unblock", block=1) == refused("unknown_block")
    assert len(listed(store, "waiting", "red")) == 1
    assert len(listed(store, "blocks", "red")) == 1


def test_waiting_elsewhere_is_booked_when_the_removal_frees_quota(store):
    send(store, "set_quota", person="ann", minutes=120)
    book(store, room="red", person="bob")
    book(store, room="red", wait=True)
    book(store)
    send(store, "set_quota", person="ann", minutes=60)
    send(store, "cancel", booking=1)
    assert listed(store, "bookings", "red") == []
    remove(store)
    assert [b["person"] for b in listed(store, "bookings", "red")] == ["ann"]


def test_new_room_of_the_name_has_nothing_of_the_old_one(store):
    send(store, "set_gap", room="blue", minutes=30)
    book(store)
    book(store, wait=True)
    send(store, "block", room="blue", start=700, end=800)
    remove(store)
    assert send(store, "add_room", room=" blue ", seats=2) == OK
    for do in ("bookings", "waiting", "blocks"):
        assert listed(store, do) == []
    assert listed(store, "free") == [{"start": 0, "end": 1440}]
    assert send(store, "set_gap", room="blue", minutes=0)["before"] == 0
    assert book(store, people=3) == refused("too_small")
