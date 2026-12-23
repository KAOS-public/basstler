import pytest
from conftest import OK, refused

DAY = 1440
WEEK = 7 * DAY


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=8)


def quota(send, minutes=120, person="ann"):
    return send("set_quota", person=person, minutes=minutes)


def book(send, start=0, length=60, room="blue", person="ann", **fields):
    return send("book", room=room, start=start, end=start + length,
                person=person, **fields)


def series(send, start=0, every=1, times=3, **fields):
    command = {"room": "blue", "person": "ann", **fields}
    return send("book_series", start=start, end=start + 60, every=every,
                times=times, **command)


def move(send, start, length=60, booking=1, room="blue"):
    return send("move", booking=booking, room=room, start=start,
                end=start + length)


def state(send):
    return [send("bookings", room="blue"), send("bookings", room="red"),
            send("messages", person="ann")]


def test_set_quota_answers_the_quota_valid_until_then(send):
    assert quota(send, 300) == {"ok": True, "before": None}
    assert quota(send, 0.0) == {"ok": True, "before": 300}
    assert quota(send, None) == {"ok": True, "before": 0}
    assert quota(send, 10) == {"ok": True, "before": None}
    assert quota(send, 10, person="bo") == {"ok": True, "before": None}


@pytest.mark.parametrize("minutes", [-1, 1.5, "15", True, [15]])
def test_bad_quota_changes_nothing(send, minutes):
    quota(send, 50)
    assert quota(send, minutes) == refused("bad_value")
    assert quota(send) == {"ok": True, "before": 50}


def test_minutes_are_required(send):
    assert send("set_quota", person="ann") == refused("bad_value")


def test_quota_counts_all_rooms_of_one_week(send, blue):
    quota(send)
    assert book(send)["ok"]
    assert book(send, 6 * DAY, room="red")["ok"]
    assert book(send, 100, 1) == refused("over_quota")
    assert book(send, 100, person="bo")["ok"]
    assert book(send, WEEK, 120)["ok"]


def test_quota_of_zero_and_no_limit(send, blue):
    quota(send, 0)
    assert book(send, length=1) == refused("over_quota")
    quota(send, None)
    assert book(send, length=600)["ok"]


def test_bookings_stay_when_the_quota_changes(send, blue):
    book(send, length=200)
    before = state(send)
    quota(send, 60)
    assert state(send) == before
    assert move(send, 0, 61) == refused("over_quota")
    assert move(send, 0, 60)["ok"]


def test_move_does_not_count_the_old_time(send, blue):
    book(send, length=120)
    quota(send)
    assert move(send, 30, 120, room="red")["ok"]


def test_move_into_a_full_week(send, blue):
    book(send)
    book(send, WEEK, 120)
    quota(send)
    before = state(send)
    assert move(send, WEEK + 200) == refused("over_quota")
    assert state(send) == before


@pytest.mark.parametrize("every, fits", [(3, False), (4, True), (7, True)])
def test_series_counts_its_own_bookings_per_week(send, blue, every, fits):
    quota(send)
    reply = series(send, every=every)
    assert reply.get("error") == (None if fits else "over_quota")
    assert len(send("bookings", room="blue")["bookings"]) == 3 * fits


@pytest.mark.parametrize("taken_at", [0, WEEK, 2 * WEEK])
def test_over_quota_comes_before_taken_in_a_series(send, blue, taken_at):
    book(send, taken_at, person="bo")
    book(send, WEEK + 600, person="ann")
    quota(send, 60)
    before = state(send)
    assert series(send, every=7) == refused("over_quota")
    assert state(send) == before
    quota(send, 120)
    assert series(send, every=7) == refused("taken")
    assert state(send) == before


def test_order_of_errors(send, blue):
    book(send, person="bo")
    quota(send, 0)
    send("set_hours", open=0, close=600)
    assert book(send) == refused("over_quota")
    assert book(send, 700) == refused("outside_hours")
    assert book(send, people=9) == refused("too_small")
    assert book(send, room="green") == refused("unknown_room")
    assert move(send, 0, booking=9) == refused("unknown_booking")


def test_person_that_cannot_be_hashed(send, blue):
    assert quota(send, 0, person=["cy"]) == {"ok": True, "before": None}
    assert book(send, person=["cy"]) == refused("over_quota")
    assert book(send) == {**OK, "booking": 1, "minutes": 60}
