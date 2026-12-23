import pytest
from conftest import book, refused

OK = {"ok": True}
DAY = 1440


def test_set_hours_answers_the_hours_before(send):
    assert send("set_hours", open=480.0, close=1080) == {
        "ok": True, "before": {"open": 0, "close": DAY}}
    answer = send("set_hours", open=0, close=DAY)
    assert answer == {"ok": True, "before": {"open": 480, "close": 1080}}
    assert repr(answer["before"]["open"]) == "480"


@pytest.mark.parametrize("opening,closing", [
    (-1, 10), (10, 10), (10, 9), (0, DAY + 1), (DAY, DAY + 1), (1.5, 10),
    (0, 10.5), ("0", 10), (0, None),
])
def test_bad_hours_change_nothing(send, opening, closing):
    answer = send("set_hours", open=opening, close=closing)
    assert answer == refused("bad_value")
    assert send("set_hours", open=0, close=1)["before"] == {
        "open": 0, "close": DAY}


@pytest.mark.parametrize("start,end", [
    (0, DAY), (DAY - 1, DAY), (DAY, 2 * DAY), (3 * DAY + 5, 3 * DAY + 9),
])
def test_within_one_day(blue, start, end):
    assert book(blue, start, end)["ok"]


@pytest.mark.parametrize("start,end", [
    (DAY - 1, DAY + 1), (0, DAY + 1), (100, 2 * DAY + 200),
])
def test_across_days_is_refused(blue, start, end):
    assert book(blue, start, end) == refused("outside_hours")


@pytest.mark.parametrize("day", [0, 2])
def test_opening_hours_hold_every_day(blue, day):
    blue("set_hours", open=480, close=1080)
    midnight = day * DAY
    for start, end in [(479, 500), (1000, 1081), (0, 100), (1100, 1200)]:
        answer = book(blue, midnight + start, midnight + end)
        assert answer == refused("outside_hours")
    assert book(blue, midnight + 480, midnight + 1080)["ok"]


def test_order_of_errors_and_no_number_used(blue):
    book(blue, 0, 100)
    blue("set_hours", open=480, close=1080)
    assert book(blue, 0, 100, room="no") == refused("unknown_room")
    assert book(blue, 0, 100, people=5) == refused("too_small")
    assert book(blue, 0, 100) == refused("outside_hours")  # before taken
    assert book(blue, 480, 500)["booking"] == 2


def test_existing_bookings_stay(blue):
    book(blue, 0, 600)
    blue("set_hours", open=480, close=1080)
    assert len(blue("bookings", room="blue")["bookings"]) == 1
    assert book(blue, 500, 700) == refused("taken")
    assert blue("cancel", booking=1) == OK
    assert book(blue, 0, 600) == refused("outside_hours")
