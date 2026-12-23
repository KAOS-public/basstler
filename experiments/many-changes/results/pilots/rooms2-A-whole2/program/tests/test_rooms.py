import pytest


def test_room_names_are_trimmed_and_limited(client):
    client.room("  blue ")
    assert client.error("add_room", room="blue", seats=1) == "exists"
    for name in ("   ", "a" * 13):
        assert client.error("add_room", room=name, seats=1) == "bad_value"
    assert client("add_room", room=" " + "a" * 12, seats=1) == {"ok": True}


@pytest.mark.parametrize("seats", [0, 1.5, "3", None])
def test_seats_must_be_a_positive_whole_number(client, seats):
    assert client.error("add_room", room="blue", seats=seats) == "bad_value"


def test_rooms_are_listed_by_seats_then_name(client):
    for name, seats in (("b", 2), ("a", 2), ("c", 9)):
        client.room(name, seats)
    assert [r["room"] for r in client("rooms")["rooms"]] == ["c", "a", "b"]
    assert client("rooms", first=1)["rooms"] == [{"room": "c", "seats": 9}]
    assert client.error("rooms", first=0) == "bad_value"


def test_join_checks_its_parts(client):
    client.room("blue")
    client.room("red")
    assert client.error("join", room="hall", parts=["blue", "blue"]) == "bad_value"
    assert client.error("join", room="hall", parts=["blue", "x"]) == "unknown_room"
    assert client.error("join", room="red", parts=["blue", "red"]) == "exists"
    assert client("join", room="hall", parts=["blue", "red"]) == {"ok": True}
    assert client.error("join", room="all", parts=["hall", "x"]) == "bad_value"
    assert client("rooms")["rooms"][0] == {"room": "hall", "seats": 16}


def test_joined_room_and_parts_are_in_each_others_way(client):
    for name in ("a", "b", "c"):
        client.room(name)
    client("join", room="ab", parts=["a", "b"])
    client("join", room="bc", parts=["b", "c"])
    assert client.book(room="ab")["ok"]
    for name in ("a", "b", "bc"):
        assert client.book(room=name)["error"] == "taken"
    assert client.book(room="c")["ok"]
    assert client.numbers("a") == []


def test_larger_gap_counts_between_rooms(client):
    client.room("a")
    client.room("b")
    client("join", room="ab", parts=["a", "b"])
    client("set_gap", room="a", minutes=30)
    client.book(room="ab")
    assert client.book(620, 660, room="a")["error"] == "taken"
    assert client.book(620, 660, room="b")["ok"]


def test_removing_a_part_removes_joined_rooms_and_their_things(client):
    client.room("a")
    client.room("b")
    client("join", room="ab", parts=["a", "b"])
    client.book(room="ab")
    client.book(700, 760, room="a")
    client.book(room="ab", wait=True)
    client("block", room="ab", start=900, end=960)
    assert client("remove_room", room="a") == {"ok": True}
    assert [r["room"] for r in client("rooms")["rooms"]] == ["b"]
    assert client.kinds() == ["booked", "booked", "cancelled", "cancelled"]
    assert client.error("cancel_waiting", waiting=1) == "unknown_waiting"
    assert client.error("unblock", block=1) == "unknown_block"
    client.room("a")
    assert client.numbers("a") == []


def test_started_bookings_are_removed_silently(blue):
    blue.book()
    blue("now", time=550)
    blue("remove_room", room="blue")
    assert blue.kinds() == ["booked"]
    assert blue.error("cancel", booking=1) == "unknown_booking"
