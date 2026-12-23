import pytest

from helpers import OK, book, refused


def block(run, start, end, room="blue"):
    return run("block", room=room, start=start, end=end)


def booked(run, room="blue"):
    return [b["booking"] for b in run("bookings", room=room)["bookings"]]


def free(run, day=0):
    return [(f["start"], f["end"])
            for f in run("free", room="blue", day=day)["free"]]


def test_blocks_are_numbered_across_rooms_and_may_overlap(run):
    run("add_room", room="red", seats=4)
    assert block(run, 0, 10) == {"ok": True, "block": 1}
    assert block(run, 0, 10, room="red") == {"ok": True, "block": 2}
    assert run("unblock", block=2) == OK
    assert block(run, 5, 20) == {"ok": True, "block": 3}


@pytest.mark.parametrize("start,end", [
    (-1, 10), (10, 10), (0, 1.5), ("0", 10),
])
def test_bad_times(run, start, end):
    assert block(run, start, end, room="red") == refused("bad_value")


def test_unknown_room(run):
    assert block(run, 0, 10, room="red") == refused("unknown_room")
    assert block(run, 0, 10) == {"ok": True, "block": 1}


def test_cancels_overlapping_bookings_of_the_room_only(run):
    run("add_room", room="red", seats=4)
    run("set_gap", room="blue", minutes=30)
    book(run, 700, 800)
    book(run, 500, 601)
    book(run, 500, 600, room="red")
    book(run, 2000, 2100)
    block(run, 600, 2000)
    assert booked(run) == [4]
    assert booked(run, "red") == [3]
    sent = run("messages", person="ann")["messages"][4:]
    assert [(m["kind"], m["booking"]) for m in sent] == [
        ("cancelled", 1), ("cancelled", 2)]


def test_touching_needs_no_gap(run):
    run("set_gap", room="blue", minutes=30)
    book(run, 500, 600)
    block(run, 600, 720)
    assert booked(run) == [1]
    assert book(run, 720, 800)["ok"]
    assert free(run) == [(0, 470), (830, 1440)]


@pytest.mark.parametrize("start,end", [
    (500, 601), (719, 800), (650, 660), (500, 800),
])
def test_nothing_is_booked_into_a_block(run, start, end):
    book(run, 0, 100)
    block(run, 600, 720)
    assert book(run, start, end) == refused("blocked")
    assert run("book", room="blue", start=start, end=end, person="bob",
               wait=True) == refused("blocked")
    assert run("move", booking=1, room="blue", start=start,
               end=end) == refused("blocked")
    assert run("book_series", room="blue", start=start, end=end,
               person="bob", every=1, times=2) == refused("blocked")
    assert booked(run) == [1]


def test_error_order(run):
    run("set_hours", open=0, close=1000)
    book(run, 0, 100)
    run("set_quota", person="ann", minutes=0)
    block(run, 0, 1440)
    assert book(run, 900, 1100) == refused("outside_hours")
    assert book(run, 0, 100) == refused("blocked")
    assert run("book", room="blue", start=0, end=10, person="ann",
               people=9) == refused("too_small")


def test_block_over_several_days(run):
    block(run, 1000, 3000)
    assert free(run, 0) == [(0, 1000)]
    assert free(run, 1) == []
    assert free(run, 2) == [(3000, 4320)]


def test_unblock(run):
    block(run, 0, 100)
    assert run("unblock", block=1) == OK
    assert book(run, 0, 100)["ok"]
    assert run("unblock", block=1) == refused("unknown_block")


@pytest.mark.parametrize("number", [2, None, "1", [1]])
def test_unknown_block(run, number):
    block(run, 0, 100)
    assert run("unblock", block=number) == refused("unknown_block")


def test_waiting_request_waits_until_unblocked(run):
    book(run, 0, 100)
    run("book", room="blue", start=0, end=100, person="bob", wait=True)
    block(run, 50, 60)
    assert booked(run) == []
    assert len(run("waiting", room="blue")["waiting"]) == 1
    run("unblock", block=1)
    assert booked(run) == [2]
