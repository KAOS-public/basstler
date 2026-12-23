import pytest


@pytest.fixture
def hall(client):
    client.room("blue", 4)
    client.room("red", 6)
    client.ok("join", room=" hall ", parts=["blue", "red"])
    return client


def test_block(blue):
    blue.book(500, 610)
    blue.book(700, 800)
    assert blue.ok("block", room="blue", start=600, end=700) == {"block": 1}
    assert blue.spans("bookings", room="blue") == [(700, 800)]
    assert blue.book_error(690, 710) == "blocked"
    blue.ok("set_gap", room="blue", minutes=10)
    assert blue.book_error(550, 595) == "blocked"
    assert blue.spans("free", room="blue") == [(0, 590), (810, 1440)]
    assert blue.ok("blocks", room="blue") == {
        "blocks": [{"block": 1, "start": 600, "end": 700}]
    }
    blue.ok("unblock", block=1)
    assert blue.error("unblock", block=1) == "unknown_block"


def test_block_leaves_started_bookings(blue):
    blue.book(100, 300)
    blue.ok("now", time=200)
    blue.ok("block", room="blue", start=200, end=400)
    assert blue.spans("bookings", room="blue") == [(100, 300)]


def test_join_validation(hall):
    assert hall.ok("rooms")["rooms"][0] == {"room": "hall", "seats": 10}
    for parts in (["blue"], ["blue", "blue"], ["hall", "nope"]):
        assert hall.error("join", room="x", parts=parts) == "bad_value"
    assert hall.error("join", room="x", parts=["blue", "nope"]) == "unknown_room"
    assert hall.error("join", room="red", parts=["blue", "red"]) == "exists"


def test_joined_rooms_are_in_each_others_way(hall):
    hall.ok("set_gap", room="blue", minutes=20)
    hall.book(100, 200, room="hall")
    assert hall.book_error(210, 300, room="blue") == "taken"
    hall.book(210, 300, room="red")
    assert hall.spans("bookings", room="blue") == []
    hall.ok("block", room="blue", start=150, end=160)
    assert hall.spans("bookings", room="hall") == []
    assert hall.book_error(150, 160, room="hall") == "blocked"
    hall.book(150, 160, room="red")


def test_usage(hall):
    hall.book(0, 60, room="hall")
    hall.book(100, 130, room="red")
    assert hall.ok("usage")["rooms"] == [
        {"room": "hall", "minutes": 60},
        {"room": "red", "minutes": 90},
        {"room": "blue", "minutes": 60},
    ]
    assert hall.ok("usage", week=1, first=1)["rooms"] == [
        {"room": "hall", "minutes": 0}
    ]


def test_remove_room(hall):
    hall.book(0, 60, room="hall")
    hall.book(100, 200, room="blue")
    hall.book(100, 200, room="blue", wait=True)
    hall.ok("block", room="blue", start=300, end=400)
    hall.ok("now", time=10)
    assert hall.ok("remove_room", room="blue") == {}
    assert [r["room"] for r in hall.ok("rooms")["rooms"]] == ["red"]
    kinds = [m["kind"] for m in hall.ok("messages", person="ann")["messages"]]
    assert kinds == ["booked", "booked", "cancelled"]
    assert hall.error("unblock", block=1) == "unknown_block"
    assert hall.error("cancel_waiting", waiting=1) == "unknown_waiting"
    hall.room("blue")
    assert hall.spans("bookings", room="blue") == []
    assert hall.spans("free", room="blue") == [(10, 1440)]
