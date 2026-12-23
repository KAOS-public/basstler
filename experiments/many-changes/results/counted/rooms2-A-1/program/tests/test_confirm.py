"""Requirement 17: confirming."""

import pytest

from test_clock import book, booked, messages, now
from test_quota import before
from test_rooms import OK, refused


def set_confirm(send, minutes):
    return send("set_confirm", minutes=minutes)


def confirm(send, booking=1):
    return send("confirm", booking=booking)


@pytest.fixture
def confirming(send):
    """Two rooms, and bookings to be confirmed 120 minutes ahead."""
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=4)
    set_confirm(send, 120)


def test_set_confirm_answers_the_value_until_then(send):
    assert set_confirm(send, 120) == before(None)
    assert set_confirm(send, 1) == before(120)
    assert set_confirm(send, None) == before(1)
    assert set_confirm(send, 5) == before(None)


@pytest.mark.parametrize("minutes", [0, -1, 1.5, "120", True, [1]])
def test_bad_minutes_change_nothing(send, minutes):
    set_confirm(send, 30)
    assert set_confirm(send, minutes) == refused("bad_value")
    assert set_confirm(send, 1) == before(30)


def test_minutes_have_to_be_given(send):
    assert send("set_confirm") == refused("bad_value")


@pytest.mark.parametrize("time,left", [(480, [1]), (481, []), (600, [])])
def test_cancelled_less_than_the_minutes_ahead(send, confirming, time, left):
    book(send)
    assert now(send, time) == OK
    assert booked(send) == left


def test_cancellation_sends_a_message(send, confirming):
    book(send)
    now(send, 500)
    assert messages(send) == [("booked", 1), ("cancelled", 1)]


def test_started_booking_stays(send, confirming):
    book(send)
    now(send, 601)
    assert booked(send) == [1]


def test_confirmed_booking_stays_and_no_message(send, confirming):
    book(send)
    assert confirm(send) == OK
    assert confirm(send) == OK
    now(send, 600)
    assert booked(send) == [1]
    assert messages(send) == [("booked", 1)]


def test_only_now_cancels(send, confirming):
    set_confirm(send, None)
    book(send)
    now(send, 500)
    set_confirm(send, 120)
    assert booked(send) == [1]
    now(send, 500)
    assert booked(send) == []


def test_nothing_is_cancelled_when_not_set(send, confirming):
    book(send)
    set_confirm(send, None)
    now(send, 599)
    assert booked(send) == [1]


@pytest.mark.parametrize("number", [9, True, "1", None])
def test_unknown_booking(send, confirming, number):
    book(send)
    assert confirm(send, number) == refused("unknown_booking")


def test_started_booking_cannot_be_confirmed(send, confirming):
    book(send)
    confirm(send)
    now(send, 600)
    assert confirm(send) == OK
    now(send, 601)
    assert confirm(send) == refused("past")


@pytest.mark.parametrize("room,start,end", [
    ("red", 600, 660), ("blue", 610, 660), ("blue", 600, 650)])
def test_moved_booking_is_confirmed_again(send, confirming, room, start, end):
    book(send)
    confirm(send)
    send("move", booking=1, room=room, start=start, end=end)
    now(send, 500)
    assert booked(send, room) == []


def test_swapped_bookings_are_confirmed_again(send, confirming):
    book(send)
    book(send, 610, 670, room="red")
    confirm(send, 1)
    confirm(send, 2)
    send("swap", first=1, second=2)
    now(send, 500)
    assert booked(send) == booked(send, "red") == []


@pytest.mark.parametrize("fields,error", [
    ({"start": 600, "end": 660}, None),  # the place it has already
    ({"start": 0, "end": 2000}, "outside_hours"),
])
def test_same_place_or_refused_move_stays_confirmed(send, confirming, fields,
                                                    error):
    book(send)
    confirm(send)
    moved = send("move", booking=1, room="blue", **fields)
    assert moved.get("error") == error
    now(send, 500)
    assert booked(send) == [1]


def test_cancelled_booking_makes_way_for_waiting_one(send, confirming):
    book(send)
    book(send, wait=True)
    now(send, 500)
    assert booked(send) == [2]
    now(send, 500)
    assert booked(send) == []
