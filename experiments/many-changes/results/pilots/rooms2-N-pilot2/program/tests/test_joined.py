import pytest

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def book(run, room, start=100, end=200, **more):
    return run("book", room=room, start=start, end=end, person="ann", **more)


def numbers(run, what, room):
    return [entry[what.rstrip("s")] for entry in run(what, room=room)[what]]


def test_seats_are_the_sum_of_the_parts(run):
    assert {"room": "hall", "seats": 12} in run("rooms")["rooms"]
    assert book(run, "hall", people=13) == refused("too_small")
    assert book(run, "hall", people=12)["ok"]


def test_gap_is_zero_at_the_start(run):
    assert run("set_gap", room="hall", minutes=5) == {"ok": True, "before": 0}


def test_repeated_part_counts_once(run):
    assert run("join", room="two", parts=["red", "green", "red"]) == OK
    assert {"room": "two", "seats": 6} in run("rooms")["rooms"]


def test_name_is_stripped_and_checked(run):
    parts = ["blue", "green"]
    assert run("join", room=" hall ", parts=parts) == refused("exists")
    assert run("join", room="  ", parts=parts) == refused("bad_value")
    assert run("join", room="a" * 13, parts=parts) == refused("bad_value")


@pytest.mark.parametrize("parts", [
    [], ["blue"], ["blue", "blue"], ["hall", "green"], ["hall", "nope"],
    "blue", None, ["blue", 1], ["blue", ["red"]],
])
def test_bad_parts(run, parts):
    assert run("join", room="big", parts=parts) == refused("bad_value")


def test_unknown_part_comes_before_exists(run):
    parts = ["blue", "nope"]
    assert run("join", room="green", parts=parts) == refused("unknown_room")


@pytest.mark.parametrize("first,second", [
    ("hall", "blue"), ("blue", "hall"), ("hall", "hall"),
    ("hall", "other"), ("other", "hall"),
])
def test_rooms_in_the_way_are_taken(run, first, second):
    run("join", room="other", parts=["red", "green"])
    assert book(run, first)["ok"]
    assert book(run, second) == refused("taken")


def test_rooms_not_in_the_way_are_free(run):
    assert book(run, "blue")["ok"]
    assert book(run, "red")["ok"]
    assert book(run, "green")["ok"]


def test_bookings_made_before_joining_count(run):
    book(run, "green")
    run("join", room="other", parts=["red", "green"])
    assert book(run, "other") == refused("taken")


@pytest.mark.parametrize("wide", ["blue", "hall"])
@pytest.mark.parametrize("first,second", [("blue", "hall"), ("hall", "blue")])
def test_larger_gap_is_kept(run, wide, first, second):
    run("set_gap", room=wide, minutes=10)
    book(run, first)
    assert book(run, second, 209, 300) == refused("taken")
    assert book(run, second, 50, 91) == refused("taken")
    assert book(run, second, 210, 300)["ok"]


def test_free_and_find_see_rooms_in_the_way(run):
    run("set_gap", room="blue", minutes=10)
    book(run, "blue")
    run("block", room="red", start=300, end=400)
    assert run("free", room="hall")["free"] == [
        {"start": 0, "end": 90}, {"start": 210, "end": 300},
        {"start": 400, "end": 1440}]
    assert run("find", people=9, minutes=100) == {
        "ok": True, "room": "hall", "start": 400}


@pytest.mark.parametrize("blocked,booked", [("blue", "hall"), ("hall", "red")])
def test_block_counts_and_cancels_in_the_way(run, blocked, booked):
    book(run, booked)
    run("block", room=blocked, start=150, end=160)
    assert numbers(run, "bookings", booked) == []
    assert book(run, booked) == refused("blocked")
    assert numbers(run, "blocks", booked) == []
    assert run("messages", person="ann")["messages"][-1]["kind"] == "cancelled"


def test_block_leaves_other_parts_alone(run):
    book(run, "red")
    run("block", room="blue", start=0, end=500)
    assert numbers(run, "bookings", "red") == [1]


def test_move_and_swap_obey_rooms_in_the_way(run):
    book(run, "blue")
    book(run, "green", 300, 400)
    assert run("move", booking=2, room="hall", start=100, end=200) == refused("taken")
    book(run, "green")
    assert run("swap", first=2, second=3)["ok"]
    assert run("move", booking=1, room="hall", start=100, end=200)["ok"]


def test_swap_checks_the_two_new_places_against_each_other(run):
    book(run, "hall")
    book(run, "blue", 205, 300)
    run("set_gap", room="blue", minutes=10)  # existing bookings stay
    assert run("swap", first=1, second=2) == refused("taken")


def test_waiting_until_the_part_is_free(run):
    book(run, "blue")
    assert book(run, "hall", wait=True) == {"ok": True, "waiting": 1}
    assert numbers(run, "bookings", "hall") == []
    run("cancel", booking=1)
    assert numbers(run, "bookings", "hall") == [2]


@pytest.mark.parametrize("gone", ["blue", "hall"])
def test_removing(run, gone):
    book(run, "hall")
    book(run, "red", 300, 400)
    book(run, "hall", wait=True)
    run("block", room="hall", start=500, end=600)
    assert run("remove_room", room=gone) == OK
    assert run("bookings", room="hall") == refused("unknown_room")
    assert numbers(run, "bookings", "red") == [2]
    assert run("unblock", block=1) == refused("unknown_block")
    assert run("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert book(run, "red")["ok"]


def test_removing_a_part_removes_all_its_joined_rooms(run):
    run("join", room="other", parts=["blue", "green"])
    book(run, "other")
    book(run, "hall", 300, 400)
    run("remove_room", room="blue")
    assert [r["room"] for r in run("rooms")["rooms"]] == ["red", "green"]
    sent = run("messages", person="ann")["messages"][-2:]
    assert [(m["kind"], m["booking"]) for m in sent] == [
        ("cancelled", 1), ("cancelled", 2)]


@pytest.mark.parametrize("blocked,booked", [("blue", "hall"), ("hall", "blue")])
@pytest.mark.parametrize("gap_room", ["blue", "hall"])
def test_larger_gap_is_kept_from_a_block_in_the_way(run, blocked, booked,
                                                    gap_room):
    run("set_gap", room=gap_room, minutes=30)
    run("block", room=blocked, start=300, end=400)
    assert book(run, booked, 200, 271) == refused("blocked")
    assert book(run, booked, 429, 500) == refused("blocked")
    assert book(run, booked, 200, 270)["ok"]
    assert book(run, booked, 430, 500)["ok"]
