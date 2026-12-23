"""Limiting the minutes a person can have booked in one week."""
import pytest

from conftest import move, refused

DAY = 1440
WEEK = 7 * DAY


def set_quota(send, minutes, person="ann"):
    return send("set_quota", person=person, minutes=minutes)


def book(send, start, end, person="ann", room="blue", people=1):
    return send("book", room=room, start=start, end=end, person=person,
                people=people)


def series(send, every, times):
    return send("book_series", room="blue", start=0, end=100, person="ann",
                every=every, times=times)


def test_set_quota_answers_the_quota_before(blue):
    assert set_quota(blue, 300.0) == {"ok": True, "before": None}
    answer = set_quota(blue, None)
    assert repr(answer["before"]) == "300"
    assert set_quota(blue, 0)["before"] is None
    assert set_quota(blue, 5)["before"] == 0


@pytest.mark.parametrize("minutes", [-1, 1.5, "300", float("inf")])
def test_bad_quota_changes_nothing(blue, minutes):
    set_quota(blue, 300)
    assert set_quota(blue, minutes) == refused("bad_value")
    assert set_quota(blue, None)["before"] == 300


def test_exactly_the_quota_is_allowed_over_all_rooms(blue):
    blue("add_room", room="red", seats=4)
    set_quota(blue, 300)
    assert book(blue, 0, 200)["ok"]
    assert book(blue, 0, 101, room="red") == refused("over_quota")
    assert book(blue, 0, 100, room="red")["ok"]


def test_quota_is_per_person_and_null_lifts_it(blue):
    set_quota(blue, 0)
    assert book(blue, 0, 10) == refused("over_quota")
    assert book(blue, 0, 10, person="Ann")["ok"]
    set_quota(blue, None)
    assert book(blue, 10, 20)["ok"]


def test_weeks_are_counted_apart(blue):
    set_quota(blue, 100)
    assert book(blue, 6 * DAY, 6 * DAY + 100)["ok"]
    assert book(blue, 6 * DAY + 200, 6 * DAY + 201) == refused("over_quota")
    assert book(blue, WEEK, WEEK + 100)["ok"]


def test_cancelled_bookings_do_not_count(blue):
    set_quota(blue, 100)
    book(blue, 0, 100)
    blue("cancel", booking=1)
    assert book(blue, 0, 100)["ok"]


def test_move_counts_the_booking_only_once(blue):
    set_quota(blue, 100)
    book(blue, 0, 100)
    assert move(blue, 200, 300)["ok"]
    assert move(blue, 200, 301) == refused("over_quota")


def test_move_into_a_full_week(blue):
    set_quota(blue, 100)
    book(blue, 0, 100)
    book(blue, WEEK, WEEK + 100)
    assert move(blue, WEEK + 200, WEEK + 201) == refused("over_quota")
    assert blue("bookings", room="blue")["bookings"][0]["start"] == 0


def test_lowered_quota_keeps_bookings_but_refuses_moves(blue):
    book(blue, 0, 100)
    set_quota(blue, 50)
    assert len(blue("bookings", room="blue")["bookings"]) == 1
    assert move(blue, 0, 100) == refused("over_quota")
    assert move(blue, 0, 50)["ok"]


@pytest.mark.parametrize("every", [1, 7])
def test_series_counts_its_own_bookings_by_week(blue, every):
    set_quota(blue, 100)
    answer = series(blue, every=every, times=2)
    if every == 7:
        assert answer["ok"]
    else:
        assert answer == refused("over_quota")
        assert blue("bookings", room="blue")["bookings"] == []


def test_error_order(blue):
    book(blue, 0, 100, person="bo")
    set_quota(blue, 0)
    assert book(blue, 0, 100, people=5) == refused("too_small")
    assert book(blue, 0, 100) == refused("over_quota")
    blue("set_hours", open=480, close=600)
    assert book(blue, 0, 100) == refused("outside_hours")


def test_free_ignores_quotas(blue):
    set_quota(blue, 0)
    assert blue("free", room="blue")["free"] == [{"start": 0, "end": DAY}]
