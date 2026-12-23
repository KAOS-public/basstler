import pytest
from conftest import refused

from refusal import Refused
from values import day_number, week_number

DAY = 1440


@pytest.fixture
def book(send):
    send("add_room", room="blue", seats=8)

    def book_blue(start, end, **fields):
        return send("book", room="blue", start=start, end=end,
                    person="ann", **fields)

    return book_blue


def hours(send, opening=480, closing=1080):
    return send("set_hours", open=opening, close=closing)


def before(opening, closing):
    return {"ok": True, "before": {"open": opening, "close": closing}}


def test_set_hours_answers_the_hours_valid_until_then(send):
    assert hours(send) == before(0, DAY)
    assert hours(send, 0.0, 1.0) == before(480, 1080)
    assert hours(send) == before(0, 1)


@pytest.mark.parametrize("opening, closing", [
    (-1, 10), (10, 10), (10, 9), (0, DAY + 1), (DAY, DAY + 1), (1.5, 10),
    (0, 10.5), ("0", 10), (0, None), (True, 10)])
def test_bad_hours_change_nothing(send, opening, closing):
    assert hours(send, opening, closing) == refused("bad_value")
    assert hours(send) == before(0, DAY)


@pytest.mark.parametrize("fields", [{}, {"open": 0}, {"close": 10}])
def test_hours_are_required(send, fields):
    assert send("set_hours", **fields) == refused("bad_value")


@pytest.mark.parametrize("start, end", [
    (0, DAY), (DAY - 1, DAY), (DAY, 2 * DAY)])
def test_whole_day_is_open_at_the_start(book, start, end):
    assert book(start, end)["ok"]


@pytest.mark.parametrize("start, end", [
    (DAY - 1, DAY + 1), (0, DAY + 1), (10, 3 * DAY)])
def test_booking_over_midnight_is_outside_hours(book, start, end):
    assert book(start, end) == refused("outside_hours")


@pytest.mark.parametrize("day", [0, 3])
@pytest.mark.parametrize("start, end, fits", [
    (480, 1080, True), (479, 600, False), (600, 1081, False),
    (0, 60, False), (1100, 1200, False)])
def test_opening_hours_hold_on_every_day(send, book, day, start, end, fits):
    hours(send)
    reply = book(day * DAY + start, day * DAY + end)
    assert reply.get("error") == (None if fits else "outside_hours")


def test_order_of_errors(send, book):
    book(500, 600)
    hours(send, 700, 800)
    assert book(500, 600, people=9) == refused("too_small")
    assert book(500, 600) == refused("outside_hours")
    assert book(600, 500) == refused("bad_value")


def test_refused_booking_uses_no_number(send, book):
    hours(send)
    book(0, 10)
    assert book(480, 490) == {"ok": True, "booking": 1, "minutes": 10}


def test_bookings_stay_when_hours_change(send, book):
    book(0, 60)
    hours(send)
    assert len(send("bookings", room="blue")["bookings"]) == 1
    assert send("cancel", booking=1) == {"ok": True}


@pytest.mark.parametrize("read, name", [
    (day_number, "day"), (week_number, "week")])
def test_day_and_week(read, name):
    assert read({}, 0) == 0
    assert read({name: 2.0}, 0) == 2
    for value in (-1, 1.5, "1", None, True):
        with pytest.raises(Refused):
            read({name: value}, 0)
