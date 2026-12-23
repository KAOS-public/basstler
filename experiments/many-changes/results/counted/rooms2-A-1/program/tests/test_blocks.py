"""Requirement 11: blocking."""

import pytest

from test_rooms import OK, refused
from values import MINUTES_PER_DAY as DAY


@pytest.fixture
def two_rooms(send):
    for name in ("blue", "red"):
        send("add_room", room=name, seats=8)


def block(send, start=600, end=720, room="blue"):
    return send("block", room=room, start=start, end=end)


def book(send, start=600, end=660, room="blue", **fields):
    return send("book", room=room, start=start, end=end, person="ann",
                **fields)


def blocks(send, room="blue", **fields):
    return send("blocks", room=room, **fields)["blocks"]


def booked(send, room="blue"):
    return [b["booking"] for b in send("bookings", room=room)["bookings"]]


def blocked(number):
    return {"ok": True, "block": number}


def test_blocks_are_numbered_and_listed_by_start(send, two_rooms):
    assert block(send, 900, 960) == blocked(1)
    assert block(send, 0, 3 * DAY, room="red") == blocked(2)
    assert block(send) == blocked(3)
    assert blocks(send) == [{"block": 3, "start": 600, "end": 720},
                            {"block": 1, "start": 900, "end": 960}]
    assert blocks(send, first=1) == [{"block": 3, "start": 600, "end": 720}]
    assert blocks(send, "red") == [{"block": 2, "start": 0, "end": 3 * DAY}]


@pytest.mark.parametrize("start,end", [
    (-1, 60), (60, 60), (61, 60), (0.0, 60), (0, True), ("0", 60),
])
def test_bad_times_come_before_unknown_room(send, start, end):
    assert block(send, start, end, room="none") == refused("bad_value")


@pytest.mark.parametrize("do,fields", [
    ("block", {"start": 0, "end": 60}), ("blocks", {}),
])
def test_unknown_room(send, do, fields):
    assert send(do, room="none", **fields) == refused("unknown_room")


def test_overlapping_bookings_are_cancelled(send, two_rooms):
    send("set_gap", room="blue", minutes=30)
    book(send, 540, 600)  # touches the block
    book(send, 630, 660)
    book(send, 720, 780)  # touches the block
    book(send, room="red")
    assert block(send) == blocked(1)
    assert booked(send) == [1, 3]
    assert booked(send, "red") == [4]
    last = send("messages", person="ann")["messages"][-1]
    assert (last["kind"], last["booking"]) == ("cancelled", 2)


def test_block_over_days_cancels_on_each(send, two_rooms):
    for day in range(4):
        book(send, day * DAY + 600, day * DAY + 660)
    block(send, 630, 2 * DAY + 630)
    assert booked(send) == [4]


@pytest.mark.parametrize("start,end,fits", [
    (500, 570, True), (750, 780, True), (500, 571, False),
    (540, 600, False), (720, 780, False), (749, 780, False),
    (630, 660, False),
])
def test_no_booking_overlaps_a_block_or_its_gap(send, two_rooms, start, end, fits):
    send("set_gap", room="blue", minutes=30)
    block(send)
    answer = book(send, start, end)
    assert answer["ok"] is fits
    assert fits or answer == refused("blocked")


def test_moving_into_a_block_is_refused(send, two_rooms):
    book(send, room="red")
    block(send)
    move = send("move", booking=1, room="blue", start=600, end=660)
    assert move == refused("blocked")
    assert booked(send, "red") == [1]


def test_series_into_a_block_books_nothing(send, two_rooms):
    block(send, DAY, 2 * DAY)
    answer = send("book_series", room="blue", start=600, end=660,
                  person="ann", every=1, times=2)
    assert answer == refused("blocked")
    assert booked(send) == []


def test_order_of_errors(send, two_rooms):
    block(send)
    send("set_quota", person="ann", minutes=0)
    assert book(send, people=9) == refused("too_small")
    assert book(send) == refused("blocked")
    assert book(send, wait=True) == refused("blocked")
    send("set_hours", open=0, close=60)
    assert book(send) == refused("outside_hours")


def test_free_leaves_out_blocks_with_their_gap(send, two_rooms):
    send("set_gap", room="blue", minutes=30)
    block(send, 600, DAY + 60)
    block(send, 100, 200)
    assert send("free", room="blue")["free"] == [
        {"start": 0, "end": 70}, {"start": 230, "end": 570}]
    assert send("free", room="blue", day=1)["free"] == [
        {"start": DAY + 90, "end": 2 * DAY}]


def test_unblock_ends_the_block(send, two_rooms):
    block(send)
    assert send("unblock", block=1) == OK
    assert blocks(send) == []
    assert send("unblock", block=1) == refused("unknown_block")
    assert book(send)["ok"]
    assert block(send) == blocked(2)


@pytest.mark.parametrize("number", [2, 0, True, 1.0, "1", None, [1]])
def test_unknown_block(send, two_rooms, number):
    block(send)
    assert send("unblock", block=number) == refused("unknown_block")
    assert len(blocks(send)) == 1


def test_waiting_request_waits_until_unblocked(send, two_rooms):
    book(send)
    book(send, wait=True)
    block(send)
    assert booked(send) == []
    assert len(send("waiting", room="blue")["waiting"]) == 1
    send("unblock", block=1)
    assert booked(send) == [2]


@pytest.mark.parametrize("gapped", ["blue", "hall"])
def test_larger_gap_of_the_two_rooms_is_kept_from_a_block(send, two_rooms,
                                                          gapped):
    send("join", room="hall", parts=["blue", "red"])
    send("set_gap", room=gapped, minutes=30)
    block(send)
    assert book(send, 750, 780, room="hall")["ok"]
    send("cancel", booking=1)
    assert book(send, 749, 780, room="hall") == refused("blocked")


def test_gap_of_a_room_not_in_the_way_does_not_count(send, two_rooms):
    send("set_gap", room="red", minutes=30)
    block(send)
    assert book(send, 720, 780)["ok"]


def test_bookings_within_the_gap_of_a_block_stay(send, two_rooms):
    book(send, 720, 780)
    send("set_gap", room="blue", minutes=30)
    block(send)
    assert booked(send) == [1]
    move = send("move", booking=1, room="blue", start=749, end=780)
    assert move == refused("blocked")


def test_gap_of_a_block_comes_before_quota_and_taken(send, two_rooms):
    send("set_gap", room="blue", minutes=30)
    book(send, 750, 780)
    block(send)
    send("set_quota", person="ann", minutes=0)
    assert book(send, 720, 760, wait=True) == refused("blocked")
    assert send("waiting", room="blue")["waiting"] == []


def test_waiting_request_keeps_the_gap_from_a_block(send, two_rooms):
    send("set_gap", room="blue", minutes=30)
    book(send, 720, 780)
    book(send, 720, 780, wait=True)
    block(send)
    send("cancel", booking=1)
    assert booked(send) == []
    send("unblock", block=1)
    assert booked(send) == [2]
