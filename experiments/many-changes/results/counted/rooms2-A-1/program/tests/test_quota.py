import pytest

from test_rooms import refused

DAY = 1440
WEEK = 7 * DAY


@pytest.fixture
def rooms(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=4)


def set_quota(send, minutes, person="ann"):
    return send("set_quota", person=person, minutes=minutes)


def book(send, start, end, room="blue", person="ann", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def move(send, start, end, booking=1, room="blue"):
    return send("move", booking=booking, room=room, start=start, end=end)


def series(send, every, times):
    return send("book_series", room="blue", start=0, end=60, person="ann",
                every=every, times=times)


def listed(send, room="blue"):
    return send("bookings", room=room)["bookings"]


def before(minutes):
    return {"ok": True, "before": {"minutes": minutes}}


def test_answers_the_quota_valid_until_then(send):
    assert set_quota(send, 300) == before(None)
    assert set_quota(send, 0) == before(300)
    assert set_quota(send, None) == before(0)
    assert set_quota(send, 5) == before(None)


@pytest.mark.parametrize("minutes", [-1, 1.5, 300.0, "300", True, False, [1]])
def test_bad_minutes_change_nothing(send, minutes):
    set_quota(send, 300)
    assert set_quota(send, minutes) == refused("bad_value")
    assert set_quota(send, 1) == before(300)


def test_minutes_have_to_be_given(send):
    set_quota(send, 300)
    assert send("set_quota", person="ann") == refused("bad_value")
    assert set_quota(send, 1) == before(300)


def test_quota_may_be_reached_but_not_passed(send, rooms):
    set_quota(send, 100)
    assert book(send, 0, 60)["ok"]
    assert book(send, 0, 41, room="red") == refused("over_quota")
    assert book(send, 0, 40, room="red")["ok"]


def test_quota_of_zero_and_lifted_quota(send, rooms):
    set_quota(send, 0)
    assert book(send, 0, 1) == refused("over_quota")
    set_quota(send, None)
    assert book(send, 0, 1)["ok"]


def test_quota_is_per_person(send, rooms):
    set_quota(send, 0)
    assert book(send, 0, 60, person="bob")["ok"]


@pytest.mark.parametrize("person", [["ann", "bob"], {"name": "ann"}])
def test_person_that_does_not_hash(send, rooms, person):
    assert set_quota(send, 0, person) == before(None)
    assert book(send, 0, 60, person=person) == refused("over_quota")


def test_quota_is_per_week(send, rooms):
    set_quota(send, 60)
    assert book(send, WEEK - 60, WEEK)["ok"]
    assert book(send, WEEK, WEEK + 60)["ok"]
    assert book(send, 0, 1) == refused("over_quota")
    assert book(send, 2 * WEEK - 1, 2 * WEEK) == refused("over_quota")


def test_existing_bookings_stay(send, rooms):
    book(send, 0, 60)
    set_quota(send, 30)
    assert len(listed(send)) == 1
    # Even a shorter time is refused while it is still over the quota.
    assert move(send, 0, 40) == refused("over_quota")
    assert move(send, 0, 30)["ok"]


def test_move_does_not_count_the_old_time(send, rooms):
    set_quota(send, 60)
    book(send, 0, 60)
    assert move(send, 100, 160, room="red")["ok"]


def test_move_into_a_full_week_changes_nothing(send, rooms):
    set_quota(send, 60)
    book(send, 0, 60)
    book(send, WEEK, WEEK + 60)
    old = listed(send)
    assert move(send, WEEK + 100, WEEK + 101) == refused("over_quota")
    assert listed(send) == old
    assert len(send("messages", person="ann")["messages"]) == 2


def test_series_over_quota_books_nothing(send, rooms):
    set_quota(send, 120)
    assert series(send, every=1, times=3) == refused("over_quota")
    assert listed(send) == []
    assert series(send, every=7, times=3)["ok"]


@pytest.mark.parametrize("fields,error", [
    ({"people": 9}, "too_small"),
    ({"start": 0, "end": 60}, "outside_hours"),
    ({}, "over_quota"),
])
def test_place_of_over_quota_in_the_order_of_errors(send, rooms, fields,
                                                    error):
    book(send, 500, 560, person="bob")
    send("set_hours", open=480, close=1080)
    set_quota(send, 0)
    wish = {"start": 500, "end": 560, **fields}
    assert book(send, **wish) == refused(error)
