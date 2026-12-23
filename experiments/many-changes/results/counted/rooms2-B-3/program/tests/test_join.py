import pytest

from test_rooms import OK, refused
from test_waiting import book, booked, wait


def join(run, room="hall", parts=("blue", "red")):
    return run("join", room=room, parts=list(parts))


def free(run, room):
    return [(f["start"], f["end"])
            for f in run("free", room=room, day=0)["free"]]


@pytest.fixture
def hall(blue):
    """blue (8), red (4), green (2); hall = blue+red, den = red+green."""
    blue("add_room", room="red", seats=4)
    blue("add_room", room="green", seats=2)
    assert join(blue) == OK
    assert join(blue, "den", ["red", "green"]) == OK
    return blue


def test_joined_room_has_the_seats_of_its_parts(hall):
    seats = {r["room"]: r["seats"] for r in hall("rooms")["rooms"]}
    assert (seats["hall"], seats["den"]) == (12, 6)
    assert book(hall, room="hall", people=12)["ok"]
    assert hall("set_gap", room="hall", minutes=0)["before"] == 0


def test_name_is_trimmed_and_repeated_parts_count_once(hall):
    assert join(hall, " big ", ["blue", "green", "blue"]) == OK
    assert {"room": "big", "seats": 10} in hall("rooms")["rooms"]


@pytest.mark.parametrize("room,parts,error", [
    ("big", [], "bad_value"),
    ("big", ["blue"], "bad_value"),
    ("big", ["blue", "blue"], "bad_value"),
    ("big", ["hall", "green"], "bad_value"),
    ("big", ["nowhere", "hall"], "bad_value"),
    (" ", ["blue", "red"], "bad_value"),
    ("x" * 13, ["blue", "red"], "bad_value"),
    ("blue", ["blue", "nowhere"], "unknown_room"),
    ("big", ["blue", " red "], "unknown_room"),
    ("hall", ["blue", "red"], "exists"),
    ("blue", ["blue", "red"], "exists"),
])
def test_refused_join(hall, room, parts, error):
    before = hall("rooms")
    assert join(hall, room, parts) == refused(error)
    assert hall("rooms") == before


@pytest.mark.parametrize("first,second", [
    ("blue", "hall"), ("hall", "blue"), ("hall", "den"), ("den", "hall"),
])
def test_rooms_in_the_way_are_taken(hall, first, second):
    assert book(hall, room=first)["ok"]
    assert book(hall, room=second) == refused("taken")
    assert free(hall, second) == [(0, 540), (600, 1440)]


@pytest.mark.parametrize("first,second", [
    ("blue", "red"), ("blue", "den"), ("hall", "green"),
])
def test_other_rooms_are_not_in_the_way(hall, first, second):
    assert book(hall, room=first)["ok"]
    assert book(hall, room=second)["ok"]


def test_larger_gap_of_the_two_rooms(hall):
    hall("set_gap", room="blue", minutes=10)
    hall("set_gap", room="hall", minutes=30)
    book(hall, 500, 600)
    assert free(hall, "hall") == [(0, 470), (630, 1440)]
    assert book(hall, 629, 700, room="hall") == refused("taken")
    assert book(hall, 630, 700, room="hall")["ok"]
    assert book(hall, 729, 800) == refused("taken")
    assert book(hall, 730, 800)["ok"]


def test_gap_of_a_shared_part_does_not_count(hall):
    hall("set_gap", room="red", minutes=60)
    book(hall, room="hall")
    assert book(hall, 600, 660, room="den")["ok"]


@pytest.mark.parametrize("blocked,other", [
    ("blue", "hall"), ("hall", "blue"), ("den", "hall"),
])
def test_block_counts_and_cancels_in_rooms_in_the_way(hall, blocked, other):
    book(hall, room=other)
    hall("block", room=blocked, start=540, end=600)
    assert booked(hall, other) == []
    assert book(hall, room=other) == refused("blocked")
    assert free(hall, other) == [(0, 540), (600, 1440)]
    assert hall("blocks", room=other)["blocks"] == []
    assert len(hall("blocks", room=blocked)["blocks"]) == 1


def test_block_made_before_joining_counts(hall):
    hall("block", room="blue", start=0, end=100)
    join(hall, "big", ["blue", "green"])
    assert book(hall, 0, 100, room="big") == refused("blocked")


def test_move_swap_and_series(hall):
    book(hall)
    assert hall("move", booking=1, room="hall", start=570, end=630)["ok"]
    book(hall, 700, 800, room="green")
    assert hall("swap", first=1, second=2)["ok"]
    assert hall("book_series", room="den", start=570, end=630, person="ann",
                every=1, times=2) == refused("taken")


def test_lists_show_only_the_exact_room(hall):
    book(hall, room="hall")
    wait(hall, room="blue")
    assert booked(hall, "blue") == []
    assert hall("waiting", room="hall")["waiting"] == []
    hall("cancel", booking=1)
    assert booked(hall, "blue") == [(2, "bob")]


def test_find_passes_over_rooms_in_the_way(hall):
    book(hall, 0, 60, room="blue")
    found = hall("find", people=9, minutes=30)
    assert found == {**OK, "room": "hall", "start": 60}


def test_removing_a_part_removes_its_joined_rooms(hall):
    book(hall, room="hall")
    book(hall, 700, 800, room="den")
    wait(hall, room="hall")
    hall("block", room="hall", start=0, end=100)
    assert hall("remove_room", room="blue") == OK
    assert [r["room"] for r in hall("rooms")["rooms"]] == [
        "den", "red", "green"]
    sent = hall("messages", person="ann")["messages"][-1]
    assert (sent["kind"], sent["room"]) == ("cancelled", "hall")
    assert hall("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert hall("unblock", block=1) == refused("unknown_block")
    assert booked(hall, "den") == [(2, "ann")]


def test_removing_a_joined_room_keeps_its_parts(hall):
    assert hall("remove_room", room="hall") == OK
    assert len(hall("rooms")["rooms"]) == 4
