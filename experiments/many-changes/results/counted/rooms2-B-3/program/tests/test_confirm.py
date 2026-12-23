import pytest

from test_clock import PAST, book, booked, kinds, now
from test_rooms import OK, refused


def confirm(run, booking=1):
    return run("confirm", booking=booking)


def need(run, minutes=120):
    return run("set_confirm", minutes=minutes)


def test_set_confirm_answers_what_was_before(blue):
    assert need(blue) == {**OK, "before": None}
    assert need(blue, 60.0) == {**OK, "before": 120}
    assert need(blue, None) == {**OK, "before": 60}
    for wrong in (0, -1, 1.5, "60"):
        assert need(blue, wrong) == refused("bad_value")


def test_confirm_refusals_and_no_message(blue):
    book(blue)
    assert confirm(blue, 2) == refused("unknown_booking")
    assert confirm(blue, None) == refused("unknown_booking")
    assert confirm(blue) == OK
    assert confirm(blue) == OK
    assert kinds(blue) == ["booked"]
    now(blue, 540)
    assert confirm(blue) == OK
    now(blue, 541)
    assert confirm(blue) == PAST


def test_now_cancels_unconfirmed_within_the_time(blue):
    need(blue)
    book(blue, 500, 510)  # started by then
    book(blue, 600, 610)  # starts at the new time
    book(blue, 719, 720)
    book(blue, 720, 730)  # exactly the minutes ahead
    book(blue, 650, 660)
    confirm(blue, 5)
    now(blue, 600)
    assert booked(blue) == [1, 5, 4]
    assert kinds(blue)[5:] == ["cancelled", "cancelled"]


def test_nothing_is_cancelled_when_not_set(blue):
    book(blue)
    need(blue)
    need(blue, None)
    now(blue, 539)
    assert booked(blue) == [1]


@pytest.mark.parametrize("start,left", [(540, [1]), (700, [])])
def test_new_time_must_be_confirmed_again(blue, start, left):
    need(blue, 1000)
    book(blue)
    confirm(blue)
    blue("move", booking=1, room="blue", start=start, end=start + 60)
    now(blue, 0)
    assert booked(blue) == left


def test_new_room_and_swap_must_be_confirmed_again(blue):
    blue("add_room", room="red", seats=2)
    need(blue, 1000)
    book(blue)
    book(blue, 700, 800)
    book(blue, 820, 830)
    for number in (1, 2, 3):
        confirm(blue, number)
    blue("swap", first=1, second=2)
    blue("move", booking=3, room="red", start=820, end=830)
    now(blue, 0)
    assert booked(blue) == []
    assert booked(blue, "red") == []


def test_waiting_request_takes_the_freed_time(blue):
    book(blue)
    book(blue, person="bob", wait=True)
    need(blue)
    now(blue, 500)
    assert booked(blue) == [2]
    assert kinds(blue, "bob") == ["booked"]
    now(blue, 500)
    assert booked(blue) == []
