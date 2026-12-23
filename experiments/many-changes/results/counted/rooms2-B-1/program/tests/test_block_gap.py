import pytest
from conftest import move, refused


def book(send, start, end, room="blue", **more):
    return send("book", room=room, start=start, end=end, person="ann", **more)


@pytest.fixture
def blocked(blue):
    blue("set_gap", room="blue", minutes=15)
    blue("block", room="blue", start=100, end=200)
    return blue


@pytest.mark.parametrize("start,end,allowed", [
    (50, 85, True), (50, 86, False), (215, 250, True), (214, 250, False),
])
def test_gap_to_a_block(blocked, start, end, allowed):
    answer = book(blocked, start, end)
    assert answer["ok"] is allowed
    if not allowed:
        assert answer == refused("blocked")


def test_no_waiting_request_near_a_block(blocked):
    assert book(blocked, 200, 250, wait=True) == refused("blocked")


def test_free_and_find_keep_the_gap(blocked):
    assert blocked("free", room="blue")["free"] == [
        {"start": 0, "end": 85}, {"start": 215, "end": 1440}]
    assert blocked("find", people=1, minutes=90)["start"] == 215


def test_series_keeps_the_gap(blocked):
    assert blocked("book_series", room="blue", start=200, end=250,
                   person="ann", every=1, times=2) == refused("blocked")


def test_larger_gap_of_rooms_in_the_way(blue):
    blue("add_room", room="red", seats=4)
    blue("join", room="both", parts=["blue", "red"])
    blue("set_gap", room="red", minutes=30)
    blue("block", room="red", start=100, end=200)
    assert book(blue, 229, 300, room="both") == refused("blocked")
    assert book(blue, 230, 300, room="both")["ok"]


def test_block_leaves_close_bookings_which_cannot_stay_on_move_or_swap(blue):
    blue("set_gap", room="blue", minutes=15)
    book(blue, 0, 100)
    book(blue, 300, 400)
    blue("block", room="blue", start=100, end=200)
    assert len(blue("bookings", room="blue")["bookings"]) == 2
    assert move(blue, 0, 100) == refused("blocked")
    assert blue("swap", first=1, second=2) == refused("blocked")


def test_waiting_request_stays_while_the_gap_to_a_block_is_too_small(blue):
    book(blue, 200, 250)
    assert book(blue, 200, 250, wait=True) == {"ok": True, "waiting": 1}
    blue("block", room="blue", start=100, end=190)
    blue("set_gap", room="blue", minutes=15)
    blue("cancel", booking=1)
    assert len(blue("waiting", room="blue")["waiting"]) == 1
    blue("set_gap", room="blue", minutes=10)
    assert blue("waiting", room="blue")["waiting"] == []


def test_most_seats_first_then_name(send):
    for name, seats in [("b", 2), ("c", 8), ("a", 2), ("Z", 2)]:
        send("add_room", room=name, seats=seats)
    assert [room["room"] for room in send("rooms")["rooms"]] == [
        "c", "Z", "a", "b"]
    assert send("rooms", first=1)["rooms"] == [{"room": "c", "seats": 8}]
    assert send("find", people=1, minutes=10)["room"] == "c"
