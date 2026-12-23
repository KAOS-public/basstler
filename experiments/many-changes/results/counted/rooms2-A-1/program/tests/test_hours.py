import pytest

from commands import CHANGING, PLACING, READING, SETTING
from errors import Refused
from test_rooms import refused
from values import day_or_week

DAY = 1440


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=8)


def book(send, start, end, room="blue", **fields):
    return send("book", room=room, start=start, end=end, person="ann",
                **fields)


def set_hours(send, opening, closing):
    return send("set_hours", open=opening, close=closing)


def before(opening, closing):
    return {"ok": True, "before": {"open": opening, "close": closing}}


@pytest.mark.parametrize("start,end", [(0, DAY), (DAY - 1, DAY),
                                       (DAY, 2 * DAY), (5 * DAY, 5 * DAY + 1)])
def test_whole_day_is_open_at_the_start(send, blue, start, end):
    assert book(send, start, end)["ok"]


@pytest.mark.parametrize("start,end", [(DAY - 1, DAY + 1), (0, DAY + 1),
                                       (600, DAY + 660), (0, 3 * DAY)])
def test_booking_must_lie_within_one_day(send, blue, start, end):
    assert book(send, start, end) == refused("outside_hours")


@pytest.mark.parametrize("day", [0, 3])
@pytest.mark.parametrize("start,end,fits", [
    (480, 1080, True), (600, 660, True), (479, 600, False),
    (600, 1081, False), (0, 60, False), (1100, 1200, False),
])
def test_booking_must_lie_within_the_hours(send, blue, day, start, end, fits):
    set_hours(send, 480, 1080)
    answer = book(send, day * DAY + start, day * DAY + end)
    assert answer["ok"] is fits
    assert fits or answer == refused("outside_hours")


def test_set_hours_answers_with_the_hours_before(send):
    assert set_hours(send, 480, 1080) == before(0, DAY)
    assert set_hours(send, 0, 1) == before(480, 1080)
    assert set_hours(send, 0, DAY) == before(0, 1)


@pytest.mark.parametrize("opening,closing", [
    (-1, 60), (60, 60), (61, 60), (0, DAY + 1), (0.0, 60), (0, 60.0),
    (False, 60), (0, True), ("0", 60), (None, 60), (0, None),
])
def test_bad_hours_change_nothing(send, opening, closing):
    assert set_hours(send, opening, closing) == refused("bad_value")
    assert set_hours(send, 0, DAY) == before(0, DAY)


@pytest.mark.parametrize("fields", [{}, {"open": 0}, {"close": 60}])
def test_both_hours_are_required(send, fields):
    assert send("set_hours", **fields) == refused("bad_value")


def test_outside_hours_comes_after_too_small_and_before_taken(send, blue):
    book(send, 0, 60)
    set_hours(send, 480, 1080)
    assert book(send, 0, 60, room="none") == refused("unknown_room")
    assert book(send, 0, 60, people=9) == refused("too_small")
    assert book(send, 0, 60) == refused("outside_hours")


def test_refused_booking_uses_no_number(send, blue):
    set_hours(send, 480, 1080)
    book(send, 0, 60)
    assert book(send, 480, 540) == {"ok": True, "booking": 1, "minutes": 60}


def test_bookings_stay_when_the_hours_change(send, blue):
    book(send, 0, 60)
    set_hours(send, 480, 1080)
    listed = send("bookings", room="blue")["bookings"]
    assert [entry["booking"] for entry in listed] == [1]


def test_exactly_the_setting_commands_are_named_set():
    assert all(name.startswith("set_") for name in SETTING)
    others = [*PLACING, *CHANGING, *READING]
    assert not any(name.startswith("set_") for name in others)


@pytest.mark.parametrize("field", ["day", "week"])
def test_day_and_week(field):
    assert day_or_week({}, field, 0) == 0
    assert day_or_week({field: 0}, field, 0) == 0
    assert day_or_week({field: 7}, field, 0) == 7


@pytest.mark.parametrize("field", ["day", "week"])
@pytest.mark.parametrize("value", [-1, 1.0, "1", True, None])
def test_bad_day_and_week(field, value):
    with pytest.raises(Refused) as refusal:
        day_or_week({field: value}, field, 0)
    assert refusal.value.code == "bad_value"
