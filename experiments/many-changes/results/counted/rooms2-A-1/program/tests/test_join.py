"""Requirement 15: joined rooms."""

import pytest

from test_rooms import OK, refused


@pytest.fixture
def rooms(send):
    for name, seats in [("blue", 8), ("red", 4), ("green", 2)]:
        send("add_room", room=name, seats=seats)


@pytest.fixture
def hall(send, rooms):
    assert join(send) == OK


def join(send, room="hall", parts=("blue", "red")):
    return send("join", room=room, parts=list(parts))


def book(send, room, start=600, end=660, **fields):
    return send("book", room=room, start=start, end=end, person="ann",
                **fields)


def block(send, room, start=600, end=660):
    return send("block", room=room, start=start, end=end)


def booked(send, room):
    return [b["booking"] for b in send("bookings", room=room)["bookings"]]


# hall and lobby share red, without one being a part of the other.
IN_THE_WAY = [("hall", "hall"), ("hall", "blue"), ("blue", "hall"),
              ("red", "hall"), ("hall", "lobby"), ("lobby", "hall")]


@pytest.fixture
def lobby(send, hall):
    assert join(send, "lobby", ["red", "green"]) == OK


def test_seats_are_the_sum_and_the_gap_is_0(send, hall):
    assert send("rooms")["rooms"][0] == {"room": "hall", "seats": 12}
    assert book(send, "hall", people=12)["ok"]
    assert book(send, "hall", 660, 700, people=13) == refused("too_small")
    assert send("set_gap", room="hall", minutes=0)["before"] == {"minutes": 0}


def test_name_is_made_like_every_room_name(send, rooms):
    assert join(send, " hall ") == OK
    assert book(send, "hall")["ok"]
    assert join(send, "a" * 13) == refused("bad_value")


def test_a_part_named_twice_counts_once(send, rooms):
    assert join(send, parts=["blue", "red", "blue"]) == OK
    assert send("rooms")["rooms"][0] == {"room": "hall", "seats": 12}


@pytest.mark.parametrize("parts", [
    None, "blue", [], ["blue"], ["blue", "blue"], ["none"], ["blue", 1],
    ["blue", ["red"]],
])
def test_bad_parts(send, rooms, parts):
    assert send("join", room="hall", parts=parts) == refused("bad_value")


def test_parts_are_required(send, rooms):
    assert send("join", room="hall") == refused("bad_value")


@pytest.mark.parametrize("room,parts,error", [
    ("new", ["hall", "green"], "bad_value"),
    ("new", ["none", "hall"], "bad_value"),
    ("blue", ["none", "green"], "unknown_room"),
    ("new", [" blue", "green"], "unknown_room"),
    ("blue", ["red", "green"], "exists"),
    ("hall", ["red", "green"], "exists"),
])
def test_order_of_errors(send, hall, room, parts, error):
    assert join(send, room, parts) == refused(error)
    assert len(send("rooms")["rooms"]) == 4


@pytest.mark.parametrize("first,second", IN_THE_WAY)
def test_booking_takes_all_rooms_in_the_way(send, lobby, first, second):
    assert book(send, first)["ok"]
    assert book(send, second) == refused("taken")
    assert book(send, second, 660, 700)["ok"]


@pytest.mark.parametrize("first,second", IN_THE_WAY)
def test_block_closes_all_rooms_in_the_way(send, lobby, first, second):
    block(send, first)
    assert book(send, second) == refused("blocked")


@pytest.mark.parametrize("first,second", IN_THE_WAY)
def test_new_block_cancels_in_all_rooms_in_the_way(send, lobby, first, second):
    book(send, second)
    block(send, first)
    assert booked(send, second) == []
    assert send("messages", person="ann")["messages"][-1]["kind"] == (
        "cancelled")


@pytest.mark.parametrize("first,second", [
    ("blue", "red"), ("blue", "green"), ("blue", "lobby"), ("hall", "green"),
])
def test_rooms_not_in_the_way(send, lobby, first, second):
    assert book(send, first)["ok"]
    assert book(send, second)["ok"]
    block(send, first)
    assert booked(send, second) == [2]


def test_lists_show_only_the_exact_room(send, hall):
    book(send, "hall")
    book(send, "hall", wait=True)
    block(send, "red", 0, 60)
    for room in ("blue", "red"):
        assert booked(send, room) == []
        assert send("waiting", room=room)["waiting"] == []
    assert send("blocks", room="hall")["blocks"] == []


@pytest.mark.parametrize("gap_of", ["blue", "hall"])
@pytest.mark.parametrize("first,second", [("blue", "hall"), ("hall", "blue")])
def test_larger_gap_is_kept(send, hall, gap_of, first, second):
    send("set_gap", room=gap_of, minutes=15)
    book(send, first)
    assert book(send, second, 674, 700) == refused("taken")
    assert book(send, second, 560, 586) == refused("taken")
    assert send("free", room=second)["free"] == [
        {"start": 0, "end": 585}, {"start": 675, "end": 1440}]
    assert book(send, second, 675, 700)["ok"]


def test_free_and_find_follow_the_parts(send, hall):
    book(send, "blue", 0, 60)
    block(send, "red", 100, 200)
    assert send("free", room="hall")["free"] == [
        {"start": 60, "end": 100}, {"start": 200, "end": 1440}]
    found = send("find", people=12, minutes=60)
    assert (found["room"], found["start"]) == ("hall", 200)


def test_move_and_swap_follow_the_parts(send, hall):
    book(send, "blue")
    book(send, "green")
    move = send("move", booking=2, room="hall", start=600, end=660)
    assert move == refused("taken")
    assert send("move", booking=1, room="hall", start=630, end=690)["ok"]
    book(send, "red", 0, 60)
    book(send, "blue", 100, 160)
    assert send("swap", first=2, second=3)["ok"]


def test_waiting_for_a_part_is_booked_when_freed(send, hall):
    book(send, "hall")
    book(send, "red", wait=True)
    send("cancel", booking=1)
    assert booked(send, "red") == [2]


def test_removing_a_part_removes_its_joined_rooms(send, lobby):
    book(send, "hall")
    book(send, "hall", wait=True)
    block(send, "lobby", 0, 60)
    book(send, "blue", 700, 760)
    assert send("remove_room", room="red") == OK
    assert [r["room"] for r in send("rooms")["rooms"]] == ["blue", "green"]
    assert send("messages", person="ann")["messages"][-1]["booking"] == 1
    assert send("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert send("unblock", block=1) == refused("unknown_block")
    assert booked(send, "blue") == [2]


def test_removing_a_joined_room_leaves_its_parts(send, hall):
    book(send, "hall")
    assert send("remove_room", room="hall") == OK
    assert len(send("rooms")["rooms"]) == 3
    assert book(send, "blue")["ok"]
