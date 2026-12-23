"""Joined rooms."""
import pytest

from conftest import move, refused

OK = {"ok": True}


@pytest.fixture
def hall(send):
    """blue and red joined to hall; green and red joined to foyer."""
    send("add_room", room="blue", seats=4)
    send("add_room", room="red", seats=2)
    send("add_room", room="green", seats=1)
    assert send("join", room="hall", parts=["blue", "red"]) == OK
    send("join", room="foyer", parts=["red", "green"])
    return send


def book(send, room, start=540, end=600, person="ann", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def test_seats_are_summed_and_name_is_trimmed(send):
    send("add_room", room="a", seats=4)
    send("add_room", room="b", seats=2)
    assert send("join", room=" ab ", parts=["a", "b", "a"]) == OK
    assert {"room": "ab", "seats": 6} in send("rooms")["rooms"]
    assert send("set_gap", room="ab", minutes=0)["before"] == 0


@pytest.mark.parametrize("name, parts, error", [
    ("x", [], "bad_value"),
    ("x", ["blue"], "bad_value"),
    ("x", ["blue", "blue"], "bad_value"),
    ("x", ["hall", "green"], "bad_value"),
    ("x", ["hall", "nosuch"], "bad_value"),
    (" ", ["blue", "red"], "bad_value"),
    ("blue", ["blue"], "bad_value"),
    ("x", ["blue", "nosuch"], "unknown_room"),
    ("x", ["blue", " red"], "unknown_room"),
    ("blue", ["blue", "nosuch"], "unknown_room"),
    ("blue", ["blue", "red"], "exists"),
])
def test_refused_joins(hall, name, parts, error):
    assert hall("join", room=name, parts=parts) == refused(error)


@pytest.mark.parametrize("first, second", [
    ("blue", "hall"), ("hall", "blue"), ("hall", "foyer"), ("foyer", "hall"),
])
def test_rooms_in_the_way_are_taken(hall, first, second):
    book(hall, first)
    assert book(hall, second) == refused("taken")


@pytest.mark.parametrize("first, second", [
    ("blue", "red"), ("blue", "foyer"), ("hall", "green"),
])
def test_other_rooms_are_not_in_the_way(hall, first, second):
    book(hall, first)
    assert book(hall, second)["ok"]


@pytest.mark.parametrize("gapped", ["blue", "hall"])
def test_the_larger_gap_is_kept(hall, gapped):
    hall("set_gap", room=gapped, minutes=30)
    book(hall, "blue")
    assert book(hall, "hall", 629, 700) == refused("taken")
    assert hall("free", room="hall")["free"] == [
        {"start": 0, "end": 510}, {"start": 630, "end": 1440}]
    assert book(hall, "hall", 630, 700)["ok"]


def test_gap_of_a_shared_part_does_not_count(hall):
    hall("set_gap", room="red", minutes=30)
    book(hall, "hall")
    assert book(hall, "foyer", 600, 660)["ok"]


@pytest.mark.parametrize("closed, other", [
    ("blue", "hall"), ("hall", "blue"), ("hall", "foyer"),
])
def test_blocks_count_for_rooms_in_the_way(hall, closed, other):
    hall("block", room=closed, start=540, end=600)
    assert book(hall, other) == refused("blocked")
    assert hall("blocks", room=other)["blocks"] == []
    assert hall("free", room=other)["free"][0] == {"start": 0, "end": 540}
    assert hall("unblock", block=1) == OK
    assert book(hall, other)["ok"]


def test_block_cancels_in_all_rooms_in_the_way(hall):
    book(hall, "foyer", 700, 760)
    book(hall, "blue")
    book(hall, "green")
    hall("block", room="hall", start=0, end=1440)
    sent = hall("messages", person="ann")["messages"][3:]
    assert [(each["booking"], each["room"]) for each in sent] == [
        (1, "foyer"), (2, "blue")]
    assert len(hall("bookings", room="green")["bookings"]) == 1


def test_lists_hold_only_the_exact_room(hall):
    book(hall, "hall")
    book(hall, "blue", wait=True)
    assert hall("bookings", room="blue")["bookings"] == []
    assert hall("waiting", room="hall")["waiting"] == []
    hall("cancel", booking=1)
    assert len(hall("bookings", room="blue")["bookings"]) == 1


def test_move_and_swap_respect_rooms_in_the_way(hall):
    book(hall, "hall")
    book(hall, "green", 700, 760)
    assert move(hall, 540, 600, room="blue")["ok"]
    assert move(hall, 540, 600, booking=2, room="hall") == refused("taken")
    book(hall, "foyer", 800, 860)
    hall("set_gap", room="foyer", minutes=60)
    assert hall("swap", first=2, second=3) == refused("taken")


def test_swap_new_places_obstruct_each_other(hall):
    book(hall, "blue", 540, 600)
    book(hall, "hall", 610, 670)
    hall("set_gap", room="hall", minutes=30)
    assert hall("swap", first=1, second=2) == refused("taken")


def test_find_skips_rooms_in_the_way(hall):
    book(hall, "blue", 0, 60)
    assert hall("find", people=5, minutes=60) == {
        "ok": True, "room": "hall", "start": 60}


def test_removing_a_part_removes_its_joined_rooms(hall):
    book(hall, "foyer", 700, 760)
    book(hall, "hall")
    book(hall, "hall", person="bo", wait=True)
    hall("block", room="foyer", start=0, end=10)
    assert hall("remove_room", room="red") == OK
    assert [r["room"] for r in hall("rooms")["rooms"]] == ["blue", "green"]
    sent = hall("messages", person="ann")["messages"][2:]
    assert [(e["kind"], e["booking"]) for e in sent] == [
        ("cancelled", 1), ("cancelled", 2)]
    assert hall("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert hall("unblock", block=1) == refused("unknown_block")


def test_removing_a_joined_room_keeps_its_parts(hall):
    hall("block", room="hall", start=0, end=10)
    assert hall("remove_room", room="hall") == OK
    assert book(hall, "blue", 0, 10)["ok"]
    assert len(hall("rooms")["rooms"]) == 4
