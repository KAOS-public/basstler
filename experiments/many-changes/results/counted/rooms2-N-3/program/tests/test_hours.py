import pytest

from helpers import OK, refused

DAY = 1440


def book(send, start, end, room="blue", people=1):
    return send("book", room=room, start=start, end=end, person="ann",
                people=people)


def set_hours(send, opening, closing):
    return send("set_hours", open=opening, close=closing)


def before(opening, closing):
    return {**OK, "before": {"open": opening, "close": closing}}


def test_set_hours_answers_with_the_hours_until_then(send):
    assert set_hours(send, 480, 1080) == before(0, DAY)
    assert set_hours(send, 0, 1) == before(480, 1080)
    assert set_hours(send, 0, DAY) == before(0, 1)


@pytest.mark.parametrize("opening, closing", [
    (-1, 100), (100, 100), (101, 100), (0, DAY + 1), (1.5, 100),
    (0, 100.0), ("0", 100), (0, None),
])
def test_bad_hours_change_nothing(send, opening, closing):
    assert set_hours(send, opening, closing) == refused("bad_value")
    assert set_hours(send, 0, DAY) == before(0, DAY)


@pytest.mark.parametrize("day", [0, 3])
@pytest.mark.parametrize("start, end", [(480, 540), (1020, 1080), (480, 1080)])
def test_booking_within_the_hours(blue, day, start, end):
    set_hours(blue, 480, 1080)
    assert book(blue, day * DAY + start, day * DAY + end)["ok"]


@pytest.mark.parametrize("day", [0, 3])
@pytest.mark.parametrize(
    "start, end", [(479, 540), (1020, 1081), (0, 60), (1080, 1140)]
)
def test_booking_outside_the_hours(blue, day, start, end):
    set_hours(blue, 480, 1080)
    answer = book(blue, day * DAY + start, day * DAY + end)
    assert answer == refused("outside_hours")


def test_booking_may_end_at_the_end_of_its_day(blue):
    assert book(blue, DAY - 60, DAY)["ok"]
    assert book(blue, DAY, 2 * DAY)["ok"]


@pytest.mark.parametrize(
    "start, end", [(DAY - 1, DAY + 1), (0, DAY + 1), (100, 2 * DAY + 200)]
)
def test_booking_over_two_days_is_outside_hours(blue, start, end):
    assert book(blue, start, end) == refused("outside_hours")


def test_order_of_errors_around_outside_hours(blue):
    book(blue, 0, 60)
    set_hours(blue, 480, 1080)
    assert book(blue, 0, 60, people=9) == refused("too_small")
    assert book(blue, 0, 60) == refused("outside_hours")
    assert book(blue, 0, 60, room="red") == refused("unknown_room")


def test_existing_bookings_stay_when_the_hours_change(blue):
    book(blue, 0, 60)
    set_hours(blue, 480, 1080)
    listed = blue("bookings", room="blue")["bookings"]
    assert [entry["booking"] for entry in listed] == [1]
    assert blue("cancel", booking=1) == OK


def test_refused_booking_uses_no_number(blue):
    set_hours(blue, 480, 1080)
    book(blue, 0, 60)
    assert book(blue, 480, 540)["booking"] == 1
