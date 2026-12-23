import pytest

from test_rooms import OK, refused
from test_waiting import book, booked, numbers, wait


def block(run, start=600, end=720, room="blue"):
    return run("block", room=room, start=start, end=end)


def blocks(run, **fields):
    return run("blocks", room="blue", **fields)["blocks"]


def free(run, day=0):
    return [(f["start"], f["end"])
            for f in run("free", room="blue", day=day)["free"]]


def test_blocks_are_numbered_and_listed_highest_first(blue):
    assert block(blue) == {**OK, "block": 1}
    assert block(blue, 600.0, 3000) == {**OK, "block": 2}
    assert blocks(blue) == [{"block": 2, "start": 600, "end": 3000},
                            {"block": 1, "start": 600, "end": 720}]
    assert [b["block"] for b in blocks(blue, first=1)] == [2]


def test_block_cancels_overlapping_bookings_only(blue):
    blue("add_room", room="red", seats=2)
    blue("set_gap", room="blue", minutes=10)
    book(blue, 500, 600)
    book(blue, 610, 620)
    book(blue, 710, 800)
    book(blue, 600, 700, room="red")
    assert block(blue, 600, 710) == {**OK, "block": 1}
    assert booked(blue) == [(1, "ann"), (3, "ann")]
    assert booked(blue, "red") == [(4, "ann")]
    sent = blue("messages", person="ann")["messages"][-1]
    assert (sent["kind"], sent["booking"]) == ("cancelled", 2)


def test_block_over_several_days(blue):
    book(blue, 100, 200)
    book(blue, 1500, 1600)
    block(blue, 150, 1550)
    assert booked(blue) == []
    assert free(blue) == [(0, 150)]
    assert free(blue, 1) == [(1550, 2880)]


def test_unblock(blue):
    block(blue)
    assert blue("unblock", block=1.0) == OK
    assert blocks(blue) == []
    assert blue("unblock", block=1) == refused("unknown_block")
    assert book(blue, 600, 720)["ok"]
    assert block(blue)["block"] == 2


@pytest.mark.parametrize("number", [0, 2, 1.5, "1", None, [1], {}])
def test_unknown_block(blue, number):
    block(blue)
    assert blue("unblock", block=number) == refused("unknown_block")


@pytest.mark.parametrize("fields,error", [
    ({"room": "red", "end": 600}, "bad_value"),
    ({"start": -1}, "bad_value"),
    ({"room": "red"}, "unknown_room"),
])
def test_refused_block(blue, fields, error):
    assert blue("block", **{"room": "blue", "start": 600, "end": 720,
                            **fields}) == refused(error)
    assert block(blue)["block"] == 1


def test_blocks_errors(blue):
    assert blue("blocks", room="red") == refused("unknown_room")
    assert blue("blocks", room="red", first=0) == refused("bad_value")


def test_booking_may_touch_a_block_without_gap(blue):
    block(blue)
    assert free(blue) == [(0, 600), (720, 1440)]
    assert book(blue, 500, 600)["ok"]
    assert book(blue, 720, 800)["ok"]


def test_booking_keeps_the_gap_to_a_block(blue):
    blue("set_gap", room="blue", minutes=30)
    block(blue)
    assert free(blue) == [(0, 570), (750, 1440)]
    for wanted in [(500, 571), (749, 800)]:
        assert book(blue, *wanted) == refused("blocked")
        assert wait(blue, *wanted) == refused("blocked")
    assert book(blue, 500, 570)["ok"]
    assert book(blue, 750, 800)["ok"]
    assert blue("move", booking=1, room="blue", start=500,
                end=571) == refused("blocked")


def test_gap_to_a_block_reaches_into_the_next_day(blue):
    blue("set_gap", room="blue", minutes=30)
    block(blue, 1450, 1500)
    assert free(blue) == [(0, 1420)]
    assert book(blue, 1400, 1421) == refused("blocked")


def test_bookings_within_the_gap_of_a_block_stay(blue):
    book(blue, 500, 600)
    book(blue, 730, 800)
    blue("set_gap", room="blue", minutes=30)
    block(blue)
    assert booked(blue) == [(1, "ann"), (2, "ann")]
    assert blue("move", booking=1, room="blue", start=500,
                end=600) == refused("blocked")


@pytest.mark.parametrize("hall_gap, red_gap", [(30, 0), (0, 30)])
def test_the_larger_gap_counts_towards_a_block_in_the_way(run, hall_gap,
                                                          red_gap):
    run("add_room", room="red", seats=2)
    run("add_room", room="blue", seats=2)
    run("join", room="hall", parts=["red", "blue"])
    run("set_gap", room="hall", minutes=hall_gap)
    run("set_gap", room="red", minutes=red_gap)
    block(run, room="red")
    assert book(run, 500, 571, room="hall") == refused("blocked")
    assert book(run, 500, 570, room="hall")["ok"]


def test_swap_keeps_the_gap_to_a_block(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 500, 600)
    book(blue, 500, 600, room="red")
    blue("set_gap", room="red", minutes=30)
    block(blue, room="red")
    assert blue("swap", first=1, second=2) == refused("blocked")


def test_waiting_request_keeps_the_gap_to_a_block(blue):
    book(blue, 500, 570)
    assert wait(blue, 500, 580)["ok"]
    blue("set_gap", room="blue", minutes=30)
    block(blue)
    blue("cancel", booking=1)
    assert booked(blue) == []
    blue("set_gap", room="blue", minutes=20)
    assert booked(blue) == [(2, "bob")]


@pytest.mark.parametrize("wanted", [(599, 601), (719, 800), (500, 900)])
def test_blocked(blue, wanted):
    block(blue)
    assert book(blue, *wanted) == refused("blocked")
    assert wait(blue, *wanted) == refused("blocked")
    book(blue, 0, 10)
    assert blue("move", booking=1, room="blue", start=wanted[0],
                end=wanted[1]) == refused("blocked")


def test_place_of_blocked_in_error_order(blue):
    blue("set_quota", person="ann", minutes=200)
    book(blue, 800, 900)
    block(blue)
    blue("set_hours", open=0, close=1000)
    assert book(blue, 700, 1100) == refused("outside_hours")
    assert book(blue, 700, 900) == refused("blocked")


def test_series_is_refused_as_a_whole(blue):
    block(blue, 2000, 2100)
    assert blue("book_series", room="blue", start=600, end=700, person="ann",
                every=1, times=3) == refused("blocked")
    assert booked(blue) == []


def test_waiting_request_stays_until_unblock(blue):
    book(blue)
    wait(blue)
    block(blue, 540, 600)
    assert booked(blue) == []
    assert numbers(blue) == [1]
    blue("unblock", block=1)
    assert booked(blue) == [(2, "bob")]


def test_block_frees_time_for_the_waiting(blue):
    book(blue, 500, 600)
    wait(blue, 500, 550)
    block(blue, 550, 700)
    assert booked(blue) == [(2, "bob")]
