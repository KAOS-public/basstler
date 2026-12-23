"""The present time, and what it no longer allows."""
import pytest

from conftest import kinds, move, numbers, refused

OK = {"ok": True}
DAY = 1440


def now(send, time):
    return send("now", time=time)


def book(send, start, end, **fields):
    fields = {"room": "blue", "person": "ann", **fields}
    return send("book", start=start, end=end, **fields)


def series(send, start=500, every=1, times=2):
    return send("book_series", room="blue", start=start, end=start + 60,
                person="ann", every=every, times=times)


def test_time_never_goes_back(blue):
    assert now(blue, 0) == OK
    assert now(blue, 600.0) == OK
    assert now(blue, 600) == OK
    for wrong in (599, -1, 600.5, "700", None):
        assert now(blue, wrong) == refused("bad_value")
    assert book(blue, 600, 660)["ok"]


def test_nothing_new_in_the_past(blue):
    now(blue, 600)
    assert book(blue, 599, 660) == refused("past")
    assert book(blue, 599, 660, wait=True) == refused("past")
    assert series(blue, start=599) == refused("past")
    assert blue("block", room="blue", start=599, end=700) == refused("past")
    assert blue("block", room="blue", start=600, end=700)["block"] == 1


def test_past_comes_before_too_small_and_after_unknown(blue):
    now(blue, 600)
    assert book(blue, 0, 60, people=9) == refused("past")
    assert book(blue, 0, 60, room="no") == refused("unknown_room")
    assert move(blue, 0, 60, booking=9) == refused("unknown_booking")
    assert blue("block", room="no", start=0, end=1) == refused("unknown_room")


def test_started_booking_stays(blue):
    book(blue, 500, 700)
    book(blue, 800, 900)
    now(blue, 501)
    assert blue("cancel", booking=1) == refused("past")
    assert move(blue, 1000, 1100) == refused("past")
    assert blue("swap", first=1, second=2) == refused("past")
    assert blue("swap", first=2, second=1) == refused("past")
    assert move(blue, 500, 510, booking=2) == refused("past")
    assert numbers(blue) == [1, 2]


def test_booking_starting_now_can_still_change(blue):
    book(blue, 600, 700)
    now(blue, 600)
    assert blue("cancel", booking=1) == OK


def test_cancel_series_leaves_started_ones(blue):
    series(blue, times=3)
    now(blue, 501)
    assert blue("cancel_series", series=1)["cancelled"] == 2
    assert numbers(blue) == [1]
    assert blue("cancel_series", series=1) == refused("unknown_series")
    assert kinds(blue)[-2:] == [("cancelled", 2), ("cancelled", 3)]


def test_block_leaves_started_ones(blue):
    book(blue, 500, 700)
    book(blue, 700, 800)
    now(blue, 600)
    blue("block", room="blue", start=600, end=800)
    assert numbers(blue) == [1]
    assert kinds(blue)[-1] == ("cancelled", 2)
    assert ("cancelled", 1) not in kinds(blue)


def test_remove_room_is_silent_about_started_ones(blue):
    book(blue, 500, 700)
    book(blue, 700, 800)
    now(blue, 600)
    assert blue("remove_room", room="blue") == OK
    assert kinds(blue)[2:] == [("cancelled", 2)]
    assert blue("cancel", booking=1) == refused("unknown_booking")


def test_free_and_find_start_now(blue):
    now(blue, DAY + 600)
    assert blue("free", room="blue")["free"] == [
        {"start": DAY + 600, "end": 2 * DAY}]
    assert blue("free", room="blue", day=0)["free"] == []
    assert blue("find", people=1, minutes=60)["start"] == DAY + 600
    assert blue("find", people=1, minutes=60, day=0) == refused(
        "nothing_free")


@pytest.mark.parametrize("time, waiting", [(650, 1), (651, 0)])
def test_waiting_request_ends_once_its_start_passed(blue, time, waiting):
    book(blue, 600, 700, person="bo")
    book(blue, 650, 750, wait=True)
    now(blue, time)
    assert len(blue("waiting", room="blue")["waiting"]) == waiting
    assert kinds(blue) == []
    if not waiting:
        assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")
