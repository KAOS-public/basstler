import pytest

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def join(ask, room="hall", parts=("blue", "red")):
    return ask("join", room=room, parts=list(parts))


def book(ask, room, start=600, end=660, person="ann", **fields):
    return ask(
        "book", room=room, start=start, end=end, person=person, **fields
    )


def numbers(ask, room):
    listed = ask("bookings", room=room)["bookings"]
    return [b["booking"] for b in listed]


@pytest.fixture
def hall(blue):
    """The rooms blue and red, joined as hall and, with green, as wing."""
    blue("add_room", room="red", seats=4)
    blue("add_room", room="green", seats=2)
    join(blue)
    join(blue, "wing", ["red", "green"])
    return blue


def test_joined_room_has_the_seats_of_its_parts_and_no_gap(hall):
    assert {"room": "hall", "seats": 12} in hall("rooms")["rooms"]
    assert hall("set_gap", room="hall", minutes=0)["before"] == {"minutes": 0}
    assert book(hall, "hall", people=13) == refused("too_small")
    assert book(hall, "hall", people=12)["ok"]


def test_repeated_part_counts_once(hall):
    assert join(hall, "den", ["blue", "green", "blue"]) == OK
    assert {"room": "den", "seats": 10} in hall("rooms")["rooms"]


@pytest.mark.parametrize("parts", [
    None, "blue", [], ["blue"], ["blue", "blue"], ["blue", 1],
    ["blue", ["red"]], ["blue", "hall"], ["none", "hall"],
])
def test_bad_parts(hall, parts):
    assert hall("join", room="den", parts=parts) == refused("bad_value")


def test_order_of_errors(hall):
    assert join(hall, " ", ["none", "nil"]) == refused("bad_value")
    assert join(hall, "blue", ["blue", "none"]) == refused("unknown_room")
    assert join(hall, "blue") == refused("exists")
    assert join(hall, " hall ") == refused("exists")


@pytest.mark.parametrize("first, second", [
    ("hall", "hall"), ("hall", "blue"), ("blue", "hall"), ("hall", "wing"),
])
def test_rooms_in_the_way_are_taken(hall, first, second):
    book(hall, first)
    assert book(hall, second, 630, 690) == refused("taken")


@pytest.mark.parametrize("first, second", [
    ("blue", "red"), ("blue", "wing"), ("hall", "green"),
])
def test_other_rooms_are_not_in_the_way(hall, first, second):
    book(hall, first)
    assert book(hall, second)["ok"]


@pytest.mark.parametrize("wide, narrow", [
    ("blue", "hall"), ("hall", "blue"),
])
def test_larger_gap_is_kept(hall, wide, narrow):
    hall("set_gap", room=wide, minutes=30)
    book(hall, narrow)
    assert book(hall, wide, 689, 700) == refused("taken")
    assert book(hall, wide, 500, 571) == refused("taken")
    assert book(hall, wide, 690, 700)["ok"]


def test_free_and_find(hall):
    book(hall, "blue", 0, 60)
    assert hall("free", room="hall")["free"] == [{"start": 60, "end": 1440}]
    found = hall("find", people=9, minutes=30)
    assert found == {"ok": True, "room": "hall", "start": 60}


@pytest.mark.parametrize("closed, other", [
    ("blue", "hall"), ("hall", "blue"), ("hall", "wing"),
])
def test_block_counts_for_rooms_in_the_way(hall, closed, other):
    book(hall, other)
    hall("block", room=closed, start=600, end=660)
    assert numbers(hall, other) == []
    assert book(hall, other) == refused("blocked")
    assert hall("blocks", room=other)["blocks"] == []
    assert len(hall("blocks", room=closed)["blocks"]) == 1


def test_lists_are_of_exactly_the_room(hall):
    book(hall, "hall")
    assert book(hall, "blue", wait=True)["waiting"] == 1
    assert numbers(hall, "blue") == []
    assert hall("waiting", room="hall")["waiting"] == []
    hall("cancel", booking=1)
    assert numbers(hall, "blue") == [2]


def test_move_and_swap_heed_rooms_in_the_way(hall):
    book(hall, "hall")
    book(hall, "green", 700, 760)
    moved = hall("move", booking=2, room="red", start=600, end=660)
    assert moved == refused("taken")
    book(hall, "blue", 800, 860)
    assert hall("swap", first=1, second=2)["ok"]
    assert numbers(hall, "hall") == [2]


def test_removing_a_part_removes_its_joined_rooms(hall):
    book(hall, "hall")
    book(hall, "wing", 700, 760)
    book(hall, "hall", wait=True, person="bob")
    hall("block", room="wing", start=0, end=60)
    assert hall("remove_room", room="red") == OK
    left = [r["room"] for r in hall("rooms")["rooms"]]
    assert left == ["blue", "green"]
    sent = hall("messages", person="ann")["messages"]
    assert [m["kind"] for m in sent[-2:]] == ["cancelled", "cancelled"]
    assert hall("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert hall("unblock", block=1) == refused("unknown_block")


def test_removing_a_joined_room_keeps_its_parts(hall):
    book(hall, "blue")
    assert hall("remove_room", room="hall") == OK
    assert numbers(hall, "blue") == [1]
    assert book(hall, "red")["ok"]
