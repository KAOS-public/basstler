import pytest

from test_clock import OK, kinds, numbers, refused
from test_remove_room import book


@pytest.fixture
def due(blue):
    """Like `blue`, with 120 minutes to confirm and booking 1 at 540."""
    blue("set_confirm", minutes=120)
    book(blue)
    return blue


def test_set_confirm_answers_the_value_before(ask):
    assert ask("set_confirm", minutes=1) == {
        "ok": True, "before": {"minutes": None},
    }
    assert ask("set_confirm", minutes=120.0)["before"] == {"minutes": 1}
    assert ask("set_confirm", minutes=None)["before"] == {"minutes": 120}


@pytest.mark.parametrize("value", [0, -1, 1.5, "120", True])
def test_bad_minutes(ask, value):
    assert ask("set_confirm", minutes=value) == refused("bad_value")


def test_minutes_left_out(ask):
    assert ask("set_confirm") == refused("bad_value")


@pytest.mark.parametrize("time, left", [
    (420, [1]), (421, []), (540, []), (541, [1]),
])
def test_when_an_unconfirmed_booking_is_cancelled(due, time, left):
    assert due("now", time=time) == OK
    assert numbers(due) == left


def test_cancelling_sends_a_message(due):
    due("now", time=500)
    assert kinds(due) == [("booked", 1), ("cancelled", 1)]


def test_confirmed_booking_stays_and_confirming_is_silent(due):
    assert due("confirm", booking=1) == OK
    assert due("confirm", booking=1) == OK
    due("now", time=500)
    assert numbers(due) == [1]
    assert kinds(due) == [("booked", 1)]


def test_nothing_is_cancelled_without_a_time_to_confirm_in(blue):
    book(blue)
    blue("now", time=500)
    blue("set_confirm", minutes=120)
    blue("set_confirm", minutes=None)
    blue("now", time=501)
    assert numbers(blue) == [1]


def test_only_now_cancels(blue):
    blue("now", time=500)
    blue("set_confirm", minutes=120)
    book(blue)
    assert numbers(blue) == [1]
    blue("now", time=500)
    assert numbers(blue) == []


@pytest.mark.parametrize("number", [2, "1", True, None])
def test_unknown_booking(due, number):
    assert due("confirm", booking=number) == refused("unknown_booking")


def test_started_booking_cannot_be_confirmed(blue):
    book(blue)
    blue("now", time=540)
    assert blue("confirm", booking=1) == OK
    blue("now", time=541)
    assert blue("confirm", booking=1) == refused("past")


@pytest.mark.parametrize("start", [540, 550])
def test_moved_booking_must_be_confirmed_again(due, start):
    due("confirm", booking=1)
    due("move", booking=1, room="blue", start=start, end=start + 60)
    due("now", time=500)
    assert numbers(due) == []


def test_swapped_bookings_must_be_confirmed_again(due):
    book(due, 600, 660)
    due("confirm", booking=1)
    due("confirm", booking=2)
    due("swap", first=1, second=2)
    due("now", time=500)
    assert numbers(due) == []


def test_refused_move_keeps_the_confirmation(due):
    due("confirm", booking=1)
    assert not due("move", booking=1, room="none", start=0, end=1)["ok"]
    due("now", time=500)
    assert numbers(due) == [1]


def test_each_booking_of_a_series_is_confirmed_alone(blue):
    blue("set_confirm", minutes=3000)
    blue(
        "book_series", room="blue", start=540, end=600, person="ann",
        every=1, times=3,
    )
    blue("confirm", booking=2)
    blue("now", time=0)
    assert numbers(blue) == [2, 3]


def test_freed_place_goes_to_a_waiting_request(due):
    book(due, person="bob", wait=True)
    due("now", time=500)
    assert numbers(due) == [2]
    assert kinds(due, "bob") == [("booked", 2)]
    due("now", time=500)
    assert numbers(due) == []
