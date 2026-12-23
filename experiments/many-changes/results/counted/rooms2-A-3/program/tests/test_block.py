import pytest
from conftest import OK, refused

DAY = 1440


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=8)


def block(send, start=600, end=720, room="blue"):
    return send("block", room=room, start=start, end=end)


def book(send, start=600, end=660, room="blue", person="ann", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def series(send, **fields):
    command = {"room": "blue", "start": 600, "end": 660, "person": "ann",
               "every": 1, "times": 3, **fields}
    return send("book_series", **command)


def booked(send, room="blue"):
    return [b["booking"] for b in send("bookings", room=room)["bookings"]]


def test_blocks_are_numbered_and_listed(send, blue):
    assert block(send) == {"ok": True, "block": 1}
    assert block(send, room="red") == {"ok": True, "block": 2}
    assert block(send, 0.0, 3 * DAY) == {"ok": True, "block": 3}
    first = {"block": 1, "start": 600, "end": 720}
    assert send("blocks", room="blue") == {"ok": True, "blocks": [
        first, {"block": 3, "start": 0, "end": 3 * DAY}]}
    assert send("blocks", room="blue", first=1)["blocks"] == [first]


@pytest.mark.parametrize("start, end, room, error", [
    (-1, 10, "blue", "bad_value"), (10, 10, "green", "bad_value"),
    (0, 1.5, "blue", "bad_value"), (0, 10, "green", "unknown_room")])
def test_refused_block(send, blue, start, end, room, error):
    assert block(send, start, end, room) == refused(error)
    assert block(send)["block"] == 1


def test_blocks_of_unknown_room(send):
    assert send("blocks", room="green") == refused("unknown_room")


def test_overlapping_bookings_are_cancelled(send, blue):
    send("set_gap", room="blue", minutes=30)
    book(send, 510, 570)  # within the gap of the block
    book(send, 600, 720)
    book(send, 750, 800)
    book(send, room="red")
    block(send, 570, 750)
    assert booked(send) == [1, 3]
    assert booked(send, "red") == [4]
    assert [(m["kind"], m["booking"])
            for m in send("messages", person="ann")["messages"][4:]] == [
        ("cancelled", 2)]


@pytest.mark.parametrize("start, end, fits", [
    (480, 540, True), (780, 840, True), (480, 541, False),
    (779, 840, False), (540, 600, False), (720, 780, False),
    (719, 780, False), (630, 660, False), (540, 780, False)])
def test_bookings_keep_the_gap_from_blocks(send, blue, start, end, fits):
    send("set_gap", room="blue", minutes=60)
    block(send)
    assert book(send, start, end).get("error") == (None if fits else "blocked")


def test_move_into_a_block_is_refused(send, blue):
    book(send, room="red")
    block(send)
    assert send("move", booking=1, room="blue", start=600,
                end=660) == refused("blocked")
    assert booked(send, "red") == [1]


def test_order_of_errors(send, blue):
    block(send)
    send("set_quota", person="ann", minutes=0)
    assert book(send, people=9) == refused("too_small")
    assert book(send, wait=True) == refused("blocked")
    send("set_hours", open=0, close=500)
    assert book(send) == refused("outside_hours")


@pytest.mark.parametrize("quota", [None, 0])
def test_later_block_of_a_series_comes_first(send, blue, quota):
    book(send, person="bo")  # takes the first time
    block(send, 2 * DAY + 600, 2 * DAY + 720)
    send("set_quota", person="ann", minutes=quota)
    assert series(send) == refused("blocked")
    assert series(send, times=10**12) == refused("blocked")
    assert booked(send) == [1]


def test_long_series_past_the_blocks_is_taken_at_once(send, blue):
    book(send, person="bo")
    block(send, 0, 10)
    assert series(send, times=10**12) == refused("taken")


@pytest.mark.parametrize("number", [1.0, 1])
def test_unblock(send, blue, number):
    block(send)
    assert send("unblock", block=number) == OK
    assert send("blocks", room="blue")["blocks"] == []
    assert send("unblock", block=1) == refused("unknown_block")
    assert book(send)["ok"]
    assert block(send)["block"] == 2


@pytest.mark.parametrize("number", [2, 0, "1", None, True, [1], {}, 1.5])
def test_unknown_block(send, blue, number):
    block(send)
    assert send("unblock", block=number) == refused("unknown_block")
    assert len(send("blocks", room="blue")["blocks"]) == 1


def test_waiting_request_is_booked_after_unblock(send, blue):
    book(send, person="bo")
    book(send, wait=True)
    block(send)
    assert booked(send) == []
    send("unblock", block=1)
    assert booked(send) == [2]


def test_free_leaves_out_blocks_with_their_gap(send, blue):
    send("set_gap", room="blue", minutes=30)
    book(send, 800, 900)
    block(send)
    block(send, 650, 700)  # inside the first
    block(send, DAY - 60, DAY + 60)
    assert send("free", room="blue")["free"] == [
        {"start": 0, "end": 570}, {"start": 750, "end": 770},
        {"start": 930, "end": DAY - 90}]
    assert send("free", room="blue", day=1)["free"] == [
        {"start": DAY + 90, "end": 2 * DAY}]


def test_gap_set_after_a_block_keeps_bookings_but_holds_for_moves(send, blue):
    block(send)
    book(send, 720, 780)
    send("set_gap", room="blue", minutes=10)
    assert booked(send) == [1]
    assert send("move", booking=1, room="blue", start=725,
                end=780) == refused("blocked")
    assert send("move", booking=1, room="blue", start=730, end=780)["ok"]


def test_block_keeps_bookings_within_its_gap(send, blue):
    send("set_gap", room="blue", minutes=30)
    book(send, 720, 780)
    block(send)
    assert booked(send) == [1]


def test_swap_keeps_the_gap_from_blocks(send, blue):
    book(send, 720, 780)
    book(send, 720, 780, room="red")
    block(send)
    send("set_gap", room="blue", minutes=10)
    assert send("swap", first=1, second=2) == refused("blocked")


def test_waiting_request_keeps_the_gap_from_blocks(send, blue):
    book(send, person="bo")
    book(send, wait=True)
    block(send, 660, 720)
    send("set_gap", room="blue", minutes=10)
    send("cancel", booking=1)
    assert booked(send) == []
    send("set_gap", room="blue", minutes=0)
    assert booked(send) == [2]


@pytest.mark.parametrize("quota", [None, 0])
def test_later_block_of_a_series_counts_with_its_gap(send, blue, quota):
    book(send, person="bo")  # takes the first time
    send("set_gap", room="blue", minutes=30)
    block(send, 2 * DAY + 500, 2 * DAY + 580)  # ends before the third time
    send("set_quota", person="ann", minutes=quota)
    assert series(send) == refused("blocked")
