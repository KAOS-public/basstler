import pytest

from helpers import OK, move, refused

DAY = 1440


def book(send, start=600, end=660, person="ann", **fields):
    request = {"room": "blue", **fields}
    return send("book", start=start, end=end, person=person, **request)


def block(send, start=600, end=720, room="blue"):
    return send("block", room=room, start=start, end=end)


def entry(number, start=600, end=720):
    return {"block": number, "start": start, "end": end}


def blocks(send, room="blue", **fields):
    return send("blocks", room=room, **fields)["blocks"]


def booked(send, room="blue"):
    found = send("bookings", room=room)["bookings"]
    return [booking["booking"] for booking in found]


def test_blocks_are_numbered_and_listed_highest_first(blue):
    assert block(blue) == {**OK, "block": 1}
    assert block(blue, 0, 3 * DAY) == {**OK, "block": 2}
    assert blocks(blue) == [entry(2, 0, 3 * DAY), entry(1)]
    assert blocks(blue, first=1) == [entry(2, 0, 3 * DAY)]


def test_blocks_belong_to_their_room(blue):
    blue("add_room", room="red", seats=4)
    block(blue, room="red")
    assert blocks(blue) == []
    assert book(blue) == {**OK, "booking": 1, "minutes": 60}


@pytest.mark.parametrize("fields, error", [
    ({"start": -1}, "bad_value"),
    ({"end": 600}, "bad_value"),
    ({"start": 600.0}, "bad_value"),
    ({"room": "green", "end": 0}, "bad_value"),
    ({"room": "green"}, "unknown_room"),
])
def test_refused_block(blue, fields, error):
    book(blue)
    request = {"room": "blue", "start": 600, "end": 720, **fields}
    assert blue("block", **request) == refused(error)
    assert booked(blue) == [1]
    assert block(blue) == {**OK, "block": 1}


def test_blocks_of_unknown_room(send):
    assert send("blocks", room="blue") == refused("unknown_room")


def test_block_cancels_overlapping_bookings_but_not_touching_ones(blue):
    blue("add_room", room="red", seats=4)
    blue("set_gap", room="blue", minutes=30)
    book(blue, 750, 800)
    book(blue, 660, 720)
    book(blue, 510, 600)
    book(blue, 600, 630, room="red")
    assert block(blue) == {**OK, "block": 1}
    assert booked(blue) == [3, 1]
    assert booked(blue, "red") == [4]
    assert blue("messages", person="ann")["messages"][-1] == {
        "kind": "cancelled", "booking": 2, "room": "blue", "start": 660,
        "end": 720
    }


def test_block_over_several_days_cancels_in_order_of_numbers(blue):
    book(blue, 2 * DAY, 2 * DAY + 60)
    book(blue, 0, 60)
    block(blue, 30, 2 * DAY + 1)
    assert booked(blue) == []
    sent = blue("messages", person="ann")["messages"][2:]
    assert [(m["kind"], m["booking"]) for m in sent] == [
        ("cancelled", 1), ("cancelled", 2)
    ]


@pytest.fixture
def gapped(blue):
    """blue has a gap of 30 and a block from 600 to 720."""
    blue("set_gap", room="blue", minutes=30)
    block(blue)
    return blue


@pytest.mark.parametrize("start, end", [
    (540, 571), (540, 600), (720, 780), (749, 780),
])
def test_booking_too_close_to_a_block_is_blocked(gapped, start, end):
    assert book(gapped, start, end) == refused("blocked")
    assert book(gapped, start, end, wait=True) == refused("blocked")


@pytest.mark.parametrize("start, end", [(540, 570), (750, 780)])
def test_booking_may_leave_exactly_the_gap_to_a_block(gapped, start, end):
    assert book(gapped, start, end)["ok"]


def test_free_and_find_keep_the_gap_to_blocks(gapped):
    assert gapped("free", room="blue")["free"] == [
        {"start": 0, "end": 570}, {"start": 750, "end": DAY}
    ]
    found = gapped("find", people=1, minutes=571)
    assert found == {**OK, "room": "blue", "start": 750}


def test_gap_to_a_block_holds_over_midnight(blue):
    blue("set_gap", room="blue", minutes=30)
    block(blue, DAY, DAY + 60)
    assert book(blue, 1380, 1411) == refused("blocked")
    assert book(blue, 1380, 1410)["ok"]


def test_move_swap_and_series_keep_the_gap_to_blocks(gapped):
    book(gapped, 0, 60)
    book(gapped, 800, 860)
    assert move(gapped, 500, 580) == refused("blocked")
    series = gapped("book_series", room="blue", start=520, end=580,
                    person="ann", every=1, times=2)
    assert series == refused("blocked")
    block(gapped, 870, 900)
    assert gapped("swap", first=1, second=2) == refused("blocked")
    assert booked(gapped) == [1, 2]


def test_block_keeps_bookings_closer_than_the_gap(blue):
    blue("set_gap", room="blue", minutes=30)
    book(blue, 540, 600)
    book(blue, 750, 800)
    block(blue, 610, 740)
    assert booked(blue) == [1, 2]


def test_waiting_request_too_close_to_a_block_keeps_waiting(blue):
    blue("set_gap", room="blue", minutes=30)
    book(blue, 540, 600)
    book(blue, 540, 600, person="bob", wait=True)
    block(blue, 610, 700)
    blue("cancel", booking=1)
    assert booked(blue) == []
    blue("unblock", block=1)
    assert booked(blue) == [2]


def test_no_booking_move_or_series_into_a_block(blue):
    block(blue, DAY + 600, DAY + 720)
    assert book(blue, DAY + 660, DAY + 780) == refused("blocked")
    assert book(blue, wait=True) == {**OK, "booking": 1, "minutes": 60}
    assert move(blue, DAY + 600, DAY + 660) == refused("blocked")
    series = blue("book_series", room="blue", start=660, end=700,
                  person="ann", every=1, times=2)
    assert series == refused("blocked")
    assert booked(blue) == [1]


@pytest.mark.parametrize("fields, error", [
    ({"people": 9}, "too_small"),
    ({"end": DAY + 1}, "outside_hours"),
    ({}, "blocked"),
    ({"wait": True}, "blocked"),
])
def test_place_of_blocked_among_the_errors(blue, fields, error):
    book(blue, 720, 780)
    block(blue)
    blue("set_quota", person="ann", minutes=0)
    assert book(blue, **{"end": 750, **fields}) == refused(error)
    assert blue("waiting", room="blue")["waiting"] == []


def test_unblock_frees_the_time(blue):
    block(blue)
    assert blue("unblock", block=1) == OK
    assert blocks(blue) == []
    assert book(blue)["ok"]
    assert blue("unblock", block=1) == refused("unknown_block")
    assert block(blue, 0, 60) == {**OK, "block": 2}


@pytest.mark.parametrize("number", [0, 2, 1.0, "1", None])
def test_unknown_block(blue, number):
    block(blue)
    assert blue("unblock", block=number) == refused("unknown_block")
    assert blocks(blue) == [entry(1)]


def test_waiting_request_waits_while_blocked(blue):
    book(blue)
    book(blue, person="bob", wait=True)
    block(blue)
    assert booked(blue) == []
    blue("unblock", block=1)
    assert booked(blue) == [2]


def test_block_lets_a_waiting_request_have_the_time_outside_it(blue):
    book(blue, 540, 660)
    book(blue, 540, 600, person="bob", wait=True)
    block(blue)
    assert booked(blue) == [2]
