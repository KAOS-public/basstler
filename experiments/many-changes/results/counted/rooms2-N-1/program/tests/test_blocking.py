import pytest

from helpers import OK, refused, send
from store import Store
from values import MINUTES_PER_DAY as DAY


@pytest.fixture
def store():
    """An empty store with two rooms."""
    store = Store()
    for name in ("blue", "red"):
        send(store, "add_room", room=name, seats=8)
    return store


def book(store, start, end, room="blue", person="ann", **fields):
    return send(store, "book", room=room, start=start, end=end,
                person=person, **fields)


def block(store, start=600, end=720, room="blue"):
    return send(store, "block", room=room, start=start, end=end)


def blocks(store, **fields):
    return send(store, "blocks", room="blue", **fields)["blocks"]


def booked(store, room="blue"):
    listed = send(store, "bookings", room=room)["bookings"]
    return [entry["booking"] for entry in listed]


def test_blocks_are_numbered_and_listed_highest_first(store):
    assert block(store) == {"ok": True, "block": 1}
    assert block(store, 0, 3 * DAY) == {"ok": True, "block": 2}
    assert block(store, room="red") == {"ok": True, "block": 3}
    assert blocks(store) == [
        {"block": 2, "start": 0, "end": 3 * DAY},
        {"block": 1, "start": 600, "end": 720},
    ]
    assert blocks(store, first=1) == blocks(store)[:1]


def test_block_cancels_overlapping_bookings_only(store):
    send(store, "set_gap", room="blue", minutes=30)
    book(store, 690, 750)
    book(store, 540, 600)
    book(store, 750 + 30, 800)
    book(store, 600, 660, room="red")
    assert block(store, 600, 700) == {"ok": True, "block": 1}
    assert booked(store) == [2, 3]
    assert booked(store, "red") == [4]
    sent = send(store, "messages", person="ann")["messages"]
    assert sent[-1] == {"kind": "cancelled", "booking": 1, "room": "blue",
                        "start": 690, "end": 750}


def test_cancellations_of_one_block_are_told_in_number_order(store):
    book(store, 660, 720)
    book(store, 600, 660)
    block(store)
    sent = send(store, "messages", person="ann")["messages"]
    assert [m["booking"] for m in sent[2:]] == [1, 2]


@pytest.mark.parametrize("start,end", [
    (599, 601), (600, 720), (719, 730), (500, 800),
])
def test_blocked_booking(store, start, end):
    block(store)
    assert book(store, start, end) == refused("blocked")
    assert book(store, start, end, wait=True) == refused("blocked")


def test_touching_a_block_is_fine_without_gap(store):
    block(store)
    assert book(store, 540, 600)["ok"]
    assert book(store, 720, 780)["ok"]


@pytest.mark.parametrize("start,end", [(540, 571), (749, 800)])
def test_gap_must_be_kept_from_blocks(store, start, end):
    send(store, "set_gap", room="blue", minutes=30)
    block(store)
    assert book(store, start, end) == refused("blocked")
    assert book(store, start, end, wait=True) == refused("blocked")


def test_exactly_the_gap_from_a_block_is_enough(store):
    send(store, "set_gap", room="blue", minutes=30)
    block(store)
    assert book(store, 540, 570)["ok"]
    assert book(store, 750, 800)["ok"]


def test_move_swap_and_series_keep_the_gap_from_blocks(store):
    book(store, 570, 600)
    book(store, 100, 160, room="red")
    send(store, "set_gap", room="blue", minutes=30)
    block(store)
    assert send(store, "move", booking=1, room="blue", start=520,
                end=580) == refused("blocked")
    assert send(store, "swap", first=1, second=2) == refused("blocked")
    assert send(store, "book_series", room="blue", start=200, end=580,
                person="cy", every=1, times=2) == refused("blocked")


def test_bookings_within_the_gap_of_a_block_stay(store):
    book(store, 540, 600)
    send(store, "set_gap", room="blue", minutes=30)
    block(store)
    assert booked(store) == [1]
    assert send(store, "move", booking=1, room="blue", start=540,
                end=600) == refused("blocked")


@pytest.mark.parametrize("gap_of", ["blue", "hall"])
def test_larger_gap_counts_towards_blocks_of_rooms_in_the_way(store, gap_of):
    send(store, "join", room="hall", parts=["blue", "red"])
    send(store, "set_gap", room=gap_of, minutes=30)
    block(store, room="blue")
    assert book(store, 750 - 1, 800, room="hall") == refused("blocked")
    assert book(store, 750, 800, room="hall")["ok"]


def test_move_and_series_respect_blocks(store):
    book(store, 0, 60)
    block(store, DAY, DAY + 60)
    assert send(store, "move", booking=1, room="blue", start=DAY,
                end=DAY + 60) == refused("blocked")
    assert send(store, "book_series", room="blue", start=100, end=160,
                person="bob", every=1, times=2)["ok"]
    assert send(store, "book_series", room="blue", start=0, end=30,
                person="cy", every=1, times=2) == refused("taken")
    assert send(store, "book_series", room="blue", start=60, end=90,
                person="cy", every=1, times=2)["ok"]
    block(store, 3 * DAY, 4 * DAY)
    assert send(store, "book_series", room="blue", start=200, end=230,
                person="cy", every=1, times=4) == refused("blocked")


def test_error_order(store):
    send(store, "set_hours", open=480, close=1080)
    send(store, "set_quota", person="ann", minutes=0)
    block(store, 0, DAY)
    assert book(store, 0, 60) == refused("outside_hours")
    assert book(store, 600, 660) == refused("blocked")


def test_free_leaves_out_blocks(store):
    send(store, "set_gap", room="blue", minutes=30)
    book(store, 100, 200)
    block(store)
    block(store, DAY - 10, 3 * DAY)

    def free(day):
        return send(store, "free", room="blue", day=day)["free"]

    assert free(0) == [
        {"start": 0, "end": 70}, {"start": 230, "end": 570},
        {"start": 750, "end": DAY - 40},
    ]
    assert free(1) == []


def test_unblock_opens_the_room(store):
    block(store)
    assert send(store, "unblock", block=1) == OK
    assert blocks(store) == []
    assert book(store, 600, 720)["ok"]
    assert send(store, "unblock", block=1) == refused("unknown_block")
    assert block(store, 0, 1) == {"ok": True, "block": 2}


def test_unblock_books_waiting(store):
    book(store, 540, 600)
    book(store, 540, 600, person="bob", wait=True)
    block(store, 570, 580)
    assert booked(store) == []
    send(store, "unblock", block=1)
    assert booked(store) == [2]


@pytest.mark.parametrize("number", [0, 2, "1", 1.0, [1], None])
def test_unknown_block(store, number):
    block(store)
    assert send(store, "unblock", block=number) == refused("unknown_block")


@pytest.mark.parametrize("start,end", [(-1, 5), (5, 5), (0, 1.5), ("0", 5)])
def test_bad_times(store, start, end):
    assert block(store, start, end, room="none") == refused("bad_value")


def test_unknown_room(store):
    assert block(store, room="none") == refused("unknown_room")
    assert send(store, "blocks", room="none") == refused("unknown_room")
    assert send(store, "blocks", room="none", first=0) == refused("bad_value")
