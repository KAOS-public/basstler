"""Confirming bookings, and the cancelling of the unconfirmed ones."""
import pytest

from conftest import kinds, move, numbers, refused

OK = {"ok": True}


def book(send, start=600, end=660, **fields):
    fields = {"room": "blue", "person": "ann", **fields}
    return send("book", start=start, end=end, **fields)


def need(send, minutes=120):
    return send("set_confirm", minutes=minutes)


def test_set_confirm(blue):
    assert need(blue, 120.0) == {"ok": True, "before": None}
    for wrong in (0, -1, 1.5, "120"):
        assert need(blue, wrong) == refused("bad_value")
    assert need(blue, None) == {"ok": True, "before": 120}
    assert need(blue, 1) == {"ok": True, "before": None}


def test_confirm(blue):
    book(blue)
    assert blue("confirm", booking=1) == OK
    assert blue("confirm", booking=1.0) == OK
    assert kinds(blue) == [("booked", 1)]
    for wrong in (2, "1", None, 1.5):
        assert blue("confirm", booking=wrong) == refused("unknown_booking")


def test_listing_shows_no_confirmation(blue):
    book(blue)
    blue("confirm", booking=1)
    assert blue("bookings", room="blue")["bookings"] == [
        {"booking": 1, "start": 600, "end": 660, "person": "ann",
         "people": 1}]


def test_confirm_past(blue):
    book(blue)
    blue("now", time=600)
    assert blue("confirm", booking=1) == OK
    blue("now", time=601)
    assert blue("confirm", booking=1) == refused("past")


@pytest.mark.parametrize("time, stays", [
    (480, True), (481, False), (600, False), (601, True)])
def test_window_of_now(blue, time, stays):
    book(blue)
    need(blue)
    assert blue("now", time=time) == OK
    assert numbers(blue) == ([1] if stays else [])
    assert (("cancelled", 1) in kinds(blue)) != stays


def test_only_unconfirmed_are_cancelled_in_number_order(blue):
    book(blue, 700, 750)
    book(blue, 600, 650)
    book(blue, 650, 700)
    blue("confirm", booking=3)
    need(blue, 500)
    assert numbers(blue) == [2, 3, 1]
    blue("now", time=500)
    assert numbers(blue) == [3]
    assert kinds(blue)[3:] == [("cancelled", 1), ("cancelled", 2)]


def test_nothing_cancelled_when_not_needed(blue):
    book(blue)
    need(blue)
    need(blue, None)
    blue("now", time=600)
    assert numbers(blue) == [1]


def test_same_time_again_cancels(blue):
    blue("now", time=500)
    need(blue)
    book(blue)
    assert numbers(blue) == [1]
    blue("now", time=500)
    assert numbers(blue) == []


@pytest.mark.parametrize("start, end, stays", [
    (600, 660, True), (601, 660, False), (600, 661, False)])
def test_move_needs_new_confirmation(blue, start, end, stays):
    book(blue)
    blue("confirm", booking=1)
    assert move(blue, start, end)["ok"]
    need(blue)
    blue("now", time=500)
    assert numbers(blue) == ([1] if stays else [])


def test_move_to_other_room_and_swap_need_new_confirmation(blue):
    blue("add_room", room="red", seats=4)
    book(blue)
    book(blue, 700, 760)
    book(blue, 800, 860)
    for number in (1, 2, 3):
        blue("confirm", booking=number)
    move(blue, 600, 660, room="red")
    blue("swap", first=2, second=3)
    need(blue, 1000)
    blue("now", time=0)
    assert numbers(blue) == numbers(blue, "red") == []


def test_refused_move_keeps_confirmation(blue):
    book(blue)
    blue("confirm", booking=1)
    assert move(blue, 600, 660, room="no") == refused("unknown_room")
    assert move(blue, 2000, 1000) == refused("bad_value")
    need(blue)
    blue("now", time=500)
    assert numbers(blue) == [1]


def test_waiting_is_booked_into_freed_time(blue):
    book(blue)
    book(blue, person="bo", wait=True)
    need(blue)
    blue("now", time=500)
    assert numbers(blue) == [2]
    blue("now", time=500)
    assert numbers(blue) == []
