import pytest

DAY = 1440


def refused(code):
    return {"ok": False, "error": code}


def before(opening, closing):
    return {"ok": True, "before": {"open": opening, "close": closing}}


def book(ask, start, end, **fields):
    return ask(
        "book", room="blue", start=start, end=end, person="ann", **fields
    )


def test_set_hours_answers_with_the_hours_valid_until_then(ask):
    assert ask("set_hours", open=480, close=1080) == before(0, DAY)
    assert ask("set_hours", open=0.0, close=1.0) == before(480, 1080)
    assert ask("set_hours", open=0, close=DAY) == before(0, 1)


@pytest.mark.parametrize("fields", [
    {}, {"open": 0}, {"close": 10},
    {"open": -1, "close": 10}, {"open": 10, "close": 10},
    {"open": 10, "close": 9}, {"open": 0, "close": DAY + 1},
    {"open": 1.5, "close": 10}, {"open": 0, "close": "10"},
    {"open": True, "close": 10}, {"open": DAY, "close": DAY},
])
def test_bad_hours_change_nothing(ask, fields):
    assert ask("set_hours", **fields) == refused("bad_value")
    assert ask("set_hours", open=1, close=2) == before(0, DAY)


@pytest.mark.parametrize("day", [0, 3])
@pytest.mark.parametrize("start, end", [
    (480, 540), (1020, 1080), (480, 1080),
])
def test_booking_within_the_hours(blue, day, start, end):
    blue("set_hours", open=480, close=1080)
    assert book(blue, day * DAY + start, day * DAY + end)["ok"]


@pytest.mark.parametrize("day", [0, 3])
@pytest.mark.parametrize("start, end", [
    (479, 540), (1020, 1081), (0, 60), (1100, 1200), (480, DAY + 540),
])
def test_booking_outside_the_hours(blue, day, start, end):
    blue("set_hours", open=480, close=1080)
    answer = book(blue, day * DAY + start, day * DAY + end)
    assert answer == refused("outside_hours")
    assert blue("bookings", room="blue")["bookings"] == []


@pytest.mark.parametrize("start, end", [
    (0, DAY), (DAY - 1, DAY), (DAY, 2 * DAY),
])
def test_booking_may_end_at_the_end_of_its_day(blue, start, end):
    assert book(blue, start, end)["ok"]


@pytest.mark.parametrize("start, end", [
    (DAY - 1, DAY + 1), (0, DAY + 1), (0, 3 * DAY),
])
def test_booking_must_lie_within_one_day(blue, start, end):
    assert book(blue, start, end) == refused("outside_hours")


def test_order_of_errors(blue):
    book(blue, 0, 60)
    blue("set_hours", open=480, close=1080)
    assert book(blue, 0, 60, people=9) == refused("too_small")
    assert book(blue, 0, 60) == refused("outside_hours")


def test_existing_bookings_stay(blue):
    book(blue, 0, 60)
    blue("set_hours", open=480, close=1080)
    assert len(blue("bookings", room="blue")["bookings"]) == 1
    assert blue("cancel", booking=1) == {"ok": True}
