import pytest

from helpers import OK, move, refused


def book(send, start=600, end=660, room="blue", person="ann", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def confirm(send, booking=1):
    return send("confirm", booking=booking)


def set_confirm(send, minutes=120):
    return send("set_confirm", minutes=minutes)


def now(send, time):
    assert send("now", time=time) == OK


def numbers(send, room="blue"):
    return [b["booking"] for b in send("bookings", room=room)["bookings"]]


def kinds(send, person="ann"):
    return [m["kind"] for m in send("messages", person=person)["messages"]]


def test_set_confirm_answers_the_value_before(send):
    assert set_confirm(send, 120) == {**OK, "before": None}
    assert set_confirm(send, 1) == {**OK, "before": 120}
    assert set_confirm(send, None) == {**OK, "before": 1}


@pytest.mark.parametrize("minutes", [0, -1, 1.5, "120"])
def test_set_confirm_refuses_bad_values(send, minutes):
    set_confirm(send, 30)
    assert set_confirm(send, minutes) == refused("bad_value")
    assert set_confirm(send, None) == {**OK, "before": 30}


def test_now_cancels_what_starts_too_soon(blue):
    set_confirm(blue)
    book(blue)
    now(blue, 480)
    assert numbers(blue) == [1]
    now(blue, 481)
    assert numbers(blue) == []
    assert kinds(blue) == ["booked", "cancelled"]


def test_booking_starting_now_is_cancelled_but_not_a_started_one(blue):
    book(blue, 100, 200)
    book(blue, 300, 400)
    set_confirm(blue, 1)
    now(blue, 300)
    assert numbers(blue) == [1]


def test_without_setting_nothing_is_cancelled(blue):
    book(blue)
    now(blue, 600)
    set_confirm(blue)
    set_confirm(blue, None)
    now(blue, 600)
    assert numbers(blue) == [1]


def test_setting_alone_cancels_nothing_but_the_same_time_again_does(blue):
    book(blue)
    now(blue, 600)
    set_confirm(blue)
    assert numbers(blue) == [1]
    now(blue, 600)
    assert numbers(blue) == []


def test_confirmed_booking_stays_and_confirm_is_silent(blue):
    set_confirm(blue)
    book(blue)
    assert confirm(blue) == OK
    assert confirm(blue) == OK
    now(blue, 600)
    assert numbers(blue) == [1]
    assert kinds(blue) == ["booked"]


@pytest.mark.parametrize("number", [2, 1.0, "1", None])
def test_confirm_unknown_booking(blue, number):
    book(blue)
    assert confirm(blue, number) == refused("unknown_booking")


def test_confirm_started_booking_is_past(blue):
    book(blue)
    now(blue, 600)
    assert confirm(blue) == OK
    now(blue, 601)
    assert confirm(blue) == refused("past")


def test_moved_booking_must_be_confirmed_again(blue):
    set_confirm(blue)
    book(blue)
    confirm(blue)
    assert move(blue, 700, 760)["ok"]
    now(blue, 600)
    assert numbers(blue) == []


def test_move_to_where_it_is_or_refused_keeps_confirmation(blue):
    set_confirm(blue)
    book(blue)
    confirm(blue)
    assert move(blue, 600, 660)["ok"]
    assert move(blue, 600, 2000) == refused("outside_hours")
    now(blue, 600)
    assert numbers(blue) == [1]


def test_swapped_bookings_must_be_confirmed_again(blue):
    set_confirm(blue)
    book(blue)
    book(blue, 700, 760)
    confirm(blue, 1)
    confirm(blue, 2)
    assert blue("swap", first=1, second=2)["ok"]
    now(blue, 580)
    assert numbers(blue) == [1]  # booking 2 is now at 600
    now(blue, 581)
    assert numbers(blue) == []


def test_series_bookings_are_confirmed_one_by_one(blue):
    set_confirm(blue, 5000)
    blue("book_series", room="blue", start=600, end=660, person="ann",
         every=1, times=3)
    confirm(blue, 2)
    now(blue, 0)
    assert numbers(blue) == [2]


def test_waiting_request_takes_the_freed_time_unconfirmed(blue):
    set_confirm(blue)
    book(blue)
    book(blue, person="bob", wait=True)
    now(blue, 500)
    assert numbers(blue) == [2]
    now(blue, 500)
    assert numbers(blue) == []
    assert kinds(blue, "bob") == ["booked", "cancelled"]
