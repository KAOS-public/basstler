"""Bookings keep their gap from blocks, as they do from other bookings."""

import pytest

OK = {"ok": True}
BLOCKED = {"ok": False, "error": "blocked"}


def book(ask, start, end, room="blue", **fields):
    return ask(
        "book", room=room, start=start, end=end, person="ann", **fields
    )


def free(ask, room="blue"):
    answer = ask("free", room=room, day=0)
    return [(s["start"], s["end"]) for s in answer["free"]]


@pytest.fixture
def closed(blue):
    """"blue" asks for 15 minutes and is blocked from 600 to 660."""
    blue("set_gap", room="blue", minutes=15)
    blue("block", room="blue", start=600, end=660)
    return blue


@pytest.mark.parametrize("start, end", [
    (500, 586), (500, 600), (660, 700), (674, 700), (630, 640),
])
def test_booking_closer_than_the_gap_is_blocked(closed, start, end):
    assert book(closed, start, end) == BLOCKED


@pytest.mark.parametrize("start, end", [(500, 585), (675, 700)])
def test_booking_may_leave_exactly_the_gap(closed, start, end):
    assert book(closed, start, end)["ok"]


def test_free_and_find_keep_the_gap(closed):
    assert free(closed) == [(0, 585), (675, 1440)]
    found = closed("find", people=1, minutes=600, day=0)
    assert found == {"ok": True, "room": "blue", "start": 675}


def test_blocked_is_not_kept_waiting(closed):
    assert book(closed, 660, 700, wait=True) == BLOCKED


def test_move_swap_and_series_keep_the_gap(closed):
    book(closed, 0, 60)
    move = {"booking": 1, "room": "blue"}
    assert closed("move", start=660, end=700, **move) == BLOCKED
    closed("set_gap", room="blue", minutes=0)
    book(closed, 660, 700)
    closed("set_gap", room="blue", minutes=15)
    closed("add_room", room="red", seats=8)
    book(closed, 100, 140, room="red")
    assert closed("swap", first=2, second=3) == BLOCKED
    series = closed(
        "book_series", room="blue", start=660, end=700, person="ann",
        every=1, times=2,
    )
    assert series == BLOCKED


@pytest.mark.parametrize("blocked_gap, booked_gap", [(15, 0), (0, 15)])
def test_the_larger_gap_of_rooms_in_the_way_counts(ask, blocked_gap,
                                                   booked_gap):
    for room in ("a", "b"):
        ask("add_room", room=room, seats=4)
    ask("join", room="ab", parts=["a", "b"])
    ask("set_gap", room="a", minutes=blocked_gap)
    ask("set_gap", room="ab", minutes=booked_gap)
    ask("block", room="a", start=600, end=660)
    assert book(ask, 674, 700, room="ab") == BLOCKED
    assert book(ask, 675, 700, room="ab")["ok"]


def test_block_cancels_only_overlapping_bookings(blue):
    blue("set_gap", room="blue", minutes=15)
    book(blue, 500, 600)
    book(blue, 660, 700)
    blue("block", room="blue", start=600, end=660)
    assert len(blue("bookings", room="blue")["bookings"]) == 2


def test_an_ended_block_still_asks_for_the_gap(closed):
    closed("now", time=660)
    assert closed("blocks", room="blue") == {"ok": True, "blocks": []}
    assert closed("unblock", block=1) == {
        "ok": False, "error": "unknown_block",
    }
    assert book(closed, 674, 700) == BLOCKED
    assert free(closed) == [(675, 1440)]
    assert book(closed, 675, 700)["ok"]


def test_gap_set_after_the_block_ended_counts(blue):
    blue("block", room="blue", start=600, end=660)
    blue("now", time=700)
    blue("set_gap", room="blue", minutes=60)
    assert book(blue, 710, 800) == BLOCKED


def test_an_unblocked_block_asks_for_no_gap(closed):
    assert closed("unblock", block=1) == OK
    assert book(closed, 660, 700)["ok"]
