import pytest

from test_rooms import OK, refused

DAY = 1440


def book(run, start, end, room="blue", **fields):
    return run("book", room=room, start=start, end=end, person="ann",
               **fields)


def set_hours(run, opening, closing):
    return run("set_hours", open=opening, close=closing)


def test_set_hours_answers_the_hours_before(run):
    assert set_hours(run, 480, 1080) == {
        **OK, "before": {"open": 0, "close": DAY}}
    assert set_hours(run, 0, 1) == {
        **OK, "before": {"open": 480, "close": 1080}}


def test_whole_floats_are_kept_as_whole_numbers(run):
    set_hours(run, 480.0, 1080.0)
    before = set_hours(run, 0, DAY)["before"]
    assert repr(before) == "{'open': 480, 'close': 1080}"


@pytest.mark.parametrize("opening,closing", [
    (-1, 10), (10, 10), (10, 9), (0, 1441), (1.5, 10), (0, 10.5),
    ("0", 10), (0, None), (0, float("inf"))])
def test_bad_hours_change_nothing(run, opening, closing):
    assert set_hours(run, opening, closing) == refused("bad_value")
    assert set_hours(run, 0, DAY)["before"] == {"open": 0, "close": DAY}


@pytest.mark.parametrize("start,end", [
    (0, DAY), (DAY - 1, DAY), (DAY, 2 * DAY)])
def test_a_booking_may_end_at_the_end_of_its_day(blue, start, end):
    assert book(blue, start, end)["ok"]


@pytest.mark.parametrize("start,end", [
    (DAY - 1, DAY + 1), (0, DAY + 1), (100, DAY + 200)])
def test_a_booking_lies_within_one_day(blue, start, end):
    assert book(blue, start, end) == refused("outside_hours")


@pytest.mark.parametrize("day", [0, 3])
def test_hours_hold_on_every_day(blue, day):
    set_hours(blue, 480, 1080)
    base = day * DAY
    for start, end in [(479, 500), (1000, 1081), (0, 10), (1080, 1090)]:
        assert book(blue, base + start, base + end) == refused("outside_hours")
    assert book(blue, base + 480, base + 1080)["booking"] == 1


def test_too_small_comes_before_outside_hours(blue):
    set_hours(blue, 480, 1080)
    assert book(blue, 0, 10, people=9) == refused("too_small")


def test_outside_hours_comes_before_taken(blue):
    book(blue, 0, 10)
    set_hours(blue, 480, 1080)
    assert book(blue, 0, 10) == refused("outside_hours")


def test_unknown_room_comes_before_outside_hours(run):
    assert book(run, 0, DAY + 1) == refused("unknown_room")


def test_existing_bookings_stay_when_the_hours_change(blue):
    book(blue, 0, 500)
    set_hours(blue, 480, 1080)
    assert len(blue("bookings", room="blue")["bookings"]) == 1
    assert book(blue, 480, 600) == refused("taken")
    assert blue("cancel", booking=1) == OK
