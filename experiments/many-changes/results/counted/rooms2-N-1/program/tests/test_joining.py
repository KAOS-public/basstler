import pytest

from helpers import OK, refused, send
from store import Store
from values import MINUTES_PER_DAY


@pytest.fixture
def store():
    """Three rooms; hall is blue and red, wing is red and green."""
    store = Store()
    for name, seats in (("blue", 4), ("red", 6), ("green", 8)):
        send(store, "add_room", room=name, seats=seats)
    join(store, "hall", ["blue", "red"])
    join(store, "wing", ["red", "green"])
    return store


def join(store, room, parts):
    return send(store, "join", room=room, parts=parts)


def book(store, room, start=600, end=660, **fields):
    return send(store, "book", room=room, start=start, end=end,
                person="ann", **fields)


def block(store, room, start=600, end=660):
    return send(store, "block", room=room, start=start, end=end)


def listed(store, do, room):
    return send(store, do, room=room)[do]


def room_names(store):
    return [r["room"] for r in send(store, "rooms")["rooms"]]


def test_joined_room_has_the_seats_of_its_parts(store):
    assert send(store, "rooms")["rooms"] == [
        {"room": "wing", "seats": 14}, {"room": "hall", "seats": 10},
        {"room": "green", "seats": 8}, {"room": "red", "seats": 6},
        {"room": "blue", "seats": 4},
    ]
    assert send(store, "set_gap", room="hall", minutes=5)["before"] == 0


def test_name_is_trimmed_and_repeated_parts_count_once(store):
    assert join(store, " den ", ["blue", "green", "blue"]) == OK
    assert book(store, "den", people=13) == refused("too_small")
    assert book(store, "den", people=12)["ok"]


@pytest.mark.parametrize("room,parts", [
    ("den", []), ("den", ["blue"]), ("den", ["blue", "blue"]),
    ("den", "blue"), ("den", None), ("den", ["hall", "green"]),
    ("den", ["none", "hall"]), ("blue", ["blue"]), (" ", ["blue", "red"]),
    ("x" * 13, ["blue", "red"]),
])
def test_bad_join(store, room, parts):
    assert join(store, room, parts) == refused("bad_value")


def test_join_error_order(store):
    assert join(store, "blue", ["red", "none"]) == refused("unknown_room")
    assert join(store, "hall", ["blue", "green"]) == refused("exists")
    assert join(store, "blue", ["blue", "green"]) == refused("exists")


@pytest.mark.parametrize("first,second", [
    ("hall", "hall"), ("hall", "blue"), ("blue", "hall"), ("hall", "wing"),
])
def test_rooms_in_each_others_way(store, first, second):
    assert book(store, first)["ok"]
    assert book(store, second, 630, 690) == refused("taken")
    assert book(store, second, 660, 720)["ok"]


@pytest.mark.parametrize("first,second", [
    ("blue", "red"), ("blue", "wing"), ("green", "hall"),
])
def test_rooms_not_in_each_others_way(store, first, second):
    assert book(store, first)["ok"]
    assert book(store, second)["ok"]


@pytest.mark.parametrize("wide", ["blue", "hall"])
@pytest.mark.parametrize("first,second", [("blue", "hall"), ("hall", "blue")])
def test_larger_gap_is_kept(store, wide, first, second):
    send(store, "set_gap", room=wide, minutes=30)
    book(store, first)
    assert book(store, second, 689, 700) == refused("taken")
    assert book(store, second, 560, 571) == refused("taken")
    assert book(store, second, 690, 700)["ok"]


def test_free_and_find_see_rooms_in_the_way(store):
    send(store, "set_gap", room="blue", minutes=30)
    book(store, "blue", 100, 200)
    block(store, "green")
    assert listed(store, "free", "hall") == [
        {"start": 0, "end": 70}, {"start": 230, "end": MINUTES_PER_DAY}]
    assert listed(store, "free", "wing") == [
        {"start": 0, "end": 600}, {"start": 660, "end": MINUTES_PER_DAY}]
    book(store, "red", 0, MINUTES_PER_DAY - 1000)
    assert send(store, "find", people=9, minutes=60) == {
        "ok": True, "room": "wing", "start": 440}


def test_block_counts_for_rooms_in_the_way(store):
    for room in ("blue", "red", "green"):
        book(store, room)
    block(store, "hall")
    assert listed(store, "bookings", "blue") == []
    assert listed(store, "bookings", "red") == []
    assert len(listed(store, "bookings", "green")) == 1
    for room in ("hall", "blue", "red", "wing"):
        assert book(store, room) == refused("blocked")
        assert listed(store, "free", room)[0] == {"start": 0, "end": 600}
    assert listed(store, "blocks", "blue") == []
    assert len(listed(store, "blocks", "hall")) == 1


def test_block_of_a_part_cancels_in_joined_rooms(store):
    book(store, "hall")
    book(store, "wing", 700, 760)
    block(store, "red", 0, MINUTES_PER_DAY)
    assert listed(store, "bookings", "hall") == []
    assert listed(store, "bookings", "wing") == []
    sent = send(store, "messages", person="ann")["messages"]
    assert [(m["kind"], m["booking"]) for m in sent[2:]] == [
        ("cancelled", 1), ("cancelled", 2)]


def test_lists_hold_only_the_exact_room(store):
    book(store, "hall")
    book(store, "blue", wait=True)
    assert listed(store, "bookings", "blue") == []
    assert listed(store, "waiting", "hall") == []
    assert len(listed(store, "waiting", "blue")) == 1
    send(store, "cancel", booking=1)
    assert len(listed(store, "bookings", "blue")) == 1


def test_move_swap_and_series(store):
    book(store, "hall")
    book(store, "green")
    assert send(store, "move", booking=2, room="wing", start=600,
                end=660) == refused("taken")
    assert send(store, "book_series", room="blue", start=600, end=660,
                person="bob", every=1, times=2) == refused("taken")
    book(store, "blue", 700, 760)
    assert send(store, "swap", first=2, second=3)["ok"]
    assert send(store, "swap", first=1, second=2)["ok"]


def test_removing_a_part_removes_its_joined_rooms(store):
    book(store, "hall")
    book(store, "green", 700, 760)
    book(store, "wing", 800, 860)
    block(store, "hall", 900, 960)
    book(store, "hall", wait=True, start=600)
    assert send(store, "remove_room", room="red") == OK
    assert room_names(store) == ["green", "blue"]
    assert send(store, "cancel_waiting", waiting=1) == refused(
        "unknown_waiting")
    assert send(store, "unblock", block=1) == refused("unknown_block")
    assert len(listed(store, "bookings", "green")) == 1
    sent = send(store, "messages", person="ann")["messages"]
    assert [m["booking"] for m in sent if m["kind"] == "cancelled"] == [1, 3]


def test_removing_a_joined_room_keeps_its_parts(store):
    book(store, "hall")
    book(store, "blue", wait=True)
    assert send(store, "remove_room", room="hall") == OK
    assert room_names(store) == ["wing", "green", "red", "blue"]
    assert len(listed(store, "bookings", "blue")) == 1
