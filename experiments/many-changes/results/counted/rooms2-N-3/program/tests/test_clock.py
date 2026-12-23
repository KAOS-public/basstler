import pytest

from helpers import OK, move, refused


def now(send, time):
    assert send("now", time=time) == OK


def book(send, start, end, room="blue", person="ann", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def block(send, start, end, room="blue"):
    return send("block", room=room, start=start, end=end)


def numbers(send, room="blue"):
    return [b["booking"] for b in send("bookings", room=room)["bookings"]]


def kinds(send, person="ann"):
    return [m["kind"] for m in send("messages", person=person)["messages"]]


def series(send, times=3):
    return send("book_series", room="blue", start=100, end=160, person="ann",
                every=1, times=times)


@pytest.mark.parametrize("time", [599, -1, 600.5, "700", None])
def test_time_is_a_whole_number_that_never_goes_back(blue, time):
    now(blue, 600)
    assert blue("now", time=time) == refused("bad_value")
    assert book(blue, 599, 700) == refused("past")
    now(blue, 600)


def test_time_starts_at_zero(send):
    assert send("now", time=-1) == refused("bad_value")
    now(send, 0)


def test_nothing_is_put_before_now(blue):
    book(blue, 700, 760)
    now(blue, 600)
    assert book(blue, 599, 660) == refused("past")
    assert book(blue, 599, 660, wait=True) == refused("past")
    assert block(blue, 599, 660) == refused("past")
    assert move(blue, 599, 660) == refused("past")
    assert series(blue) == refused("past")
    assert book(blue, 600, 660)["ok"]
    assert block(blue, 600, 601)["ok"]


def test_past_comes_directly_before_too_small(blue):
    now(blue, 600)
    assert book(blue, 0, 2000, people=9) == refused("past")
    assert book(blue, 0, 60, room="red") == refused("unknown_room")
    assert block(blue, 0, 60, room="red") == refused("unknown_room")
    assert blue("add_room", room="blue", seats=1) == refused("exists")


def test_started_booking_cannot_be_changed(blue):
    book(blue, 100, 200)
    book(blue, 700, 760)
    now(blue, 101)
    assert blue("cancel", booking=1) == refused("past")
    assert move(blue, 800, 900) == refused("past")
    assert blue("swap", first=1, second=2) == refused("past")
    assert blue("swap", first=2, second=1) == refused("past")
    assert blue("swap", first=1, second=9) == refused("unknown_booking")
    assert move(blue, 800, 900, room="red") == refused("unknown_room")
    assert numbers(blue) == [1, 2]
    assert kinds(blue) == ["booked", "booked"]


def test_booking_starting_now_can_be_cancelled(blue):
    book(blue, 100, 200)
    now(blue, 100)
    assert blue("cancel", booking=1) == OK


def test_cancel_series_leaves_and_does_not_count_started(blue):
    series(blue)
    now(blue, 101)
    assert blue("cancel_series", series=1) == {**OK, "cancelled": 2}
    assert numbers(blue) == [1]
    assert blue("cancel_series", series=1) == refused("unknown_series")


def test_block_leaves_started_bookings(blue):
    book(blue, 100, 300)
    book(blue, 300, 400)
    now(blue, 200)
    assert block(blue, 200, 500)["ok"]
    assert numbers(blue) == [1]
    assert kinds(blue) == ["booked", "booked", "cancelled"]


def test_remove_room_is_silent_about_started_bookings(blue):
    book(blue, 100, 200)
    book(blue, 300, 400)
    now(blue, 200)
    assert blue("remove_room", room="blue") == OK
    sent = blue("messages", person="ann")["messages"]
    assert [(m["kind"], m["booking"]) for m in sent] == [
        ("booked", 1), ("booked", 2), ("cancelled", 2)
    ]


def test_waiting_request_ends_once_its_start_has_passed(blue):
    book(blue, 100, 200)
    book(blue, 100, 200, person="bob", wait=True)
    book(blue, 150, 200, person="cy", wait=True)
    now(blue, 101)
    found = blue("waiting", room="blue")["waiting"]
    assert [entry["waiting"] for entry in found] == [2]
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert kinds(blue, "bob") == []


def test_free_and_find_start_no_earlier_than_now(blue):
    now(blue, 600)
    assert blue("free", room="blue")["free"] == [{"start": 600, "end": 1440}]
    assert blue("find", people=1, minutes=60)["start"] == 600
    assert blue("find", people=1, minutes=841) == refused("nothing_free")


def test_left_out_day_is_that_of_now(blue):
    now(blue, 1500)
    assert blue("free", room="blue")["free"] == [{"start": 1500, "end": 2880}]
    assert blue("find", people=1, minutes=60)["start"] == 1500
    assert blue("free", room="blue", day=0)["free"] == []
