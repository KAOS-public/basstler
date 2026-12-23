import pytest

from test_rooms import OK, refused

DAY = 1440
WEEK = 7 * DAY


def quota(run, minutes, person="ann"):
    return run("set_quota", person=person, minutes=minutes)


def book(run, start, end, room="blue", person="ann"):
    return run("book", room=room, start=start, end=end, person=person)


def move(run, start, end, booking=1, room="blue"):
    return run("move", booking=booking, room=room, start=start, end=end)


def series(run, every, times):
    return run("book_series", room="blue", start=0, end=100, person="ann",
               every=every, times=times)


def test_set_quota_answers_the_one_before(run):
    assert quota(run, 300) == {**OK, "before": None}
    assert quota(run, 0.0) == {**OK, "before": 300}
    assert quota(run, None) == {**OK, "before": 0}
    assert quota(run, 5) == {**OK, "before": None}
    assert quota(run, 5, person="Ann") == {**OK, "before": None}


@pytest.mark.parametrize("value", [-1, 1.5, "1", float("inf"), [1]])
def test_bad_quota_changes_nothing(run, value):
    quota(run, 7)
    assert quota(run, value) == refused("bad_value")
    assert quota(run, 7) == {**OK, "before": 7}


def test_quota_counts_all_rooms_of_one_week(blue):
    blue("add_room", room="red", seats=2)
    quota(blue, 100)
    assert book(blue, 0, 60)["ok"]
    day6 = 6 * DAY
    assert book(blue, day6, day6 + 41, room="red") == refused("over_quota")
    assert book(blue, day6, day6 + 40, room="red")["booking"] == 2
    assert book(blue, WEEK, WEEK + 100)["ok"]
    assert book(blue, 100, 200, person="bob")["ok"]
    blue("cancel", booking=1)
    assert book(blue, 0, 60)["ok"]


def test_no_limit_again(blue):
    quota(blue, 0)
    assert book(blue, 0, 1) == refused("over_quota")
    quota(blue, None)
    assert book(blue, 0, 1000)["ok"]


def test_over_quota_comes_directly_before_taken(blue):
    book(blue, 0, 100, person="bob")
    quota(blue, 10)
    assert book(blue, 0, 11) == refused("over_quota")
    assert book(blue, 0, 10) == refused("taken")
    blue("set_hours", open=0, close=5)
    assert book(blue, 0, 11) == refused("outside_hours")


def test_move_counts_the_booking_once(blue):
    book(blue, 0, 60)
    quota(blue, 60)
    assert move(blue, 100, 160)["ok"]
    assert move(blue, 100, 161) == refused("over_quota")


def test_move_into_a_full_week(blue):
    quota(blue, 100)
    book(blue, 0, 60)
    book(blue, WEEK, WEEK + 60)
    assert move(blue, WEEK + 100, WEEK + 160) == refused("over_quota")
    assert move(blue, WEEK + 100, WEEK + 140)["ok"]


def test_existing_bookings_stay_over_a_lowered_quota(blue):
    book(blue, 0, 60)
    book(blue, 60, 120)
    quota(blue, 50)
    assert len(blue("bookings", room="blue")["bookings"]) == 2
    assert move(blue, 200, 230) == refused("over_quota")
    assert move(blue, WEEK, WEEK + 50)["ok"]


def test_series_counts_its_earlier_bookings(blue):
    quota(blue, 200)
    assert series(blue, every=1, times=3) == refused("over_quota")
    assert blue("bookings", room="blue")["bookings"] == []
    assert series(blue, every=1, times=2)["bookings"] == [1, 2]
    quota(blue, 100)
    blue("cancel_series", series=1)
    assert series(blue, every=7, times=3)["ok"]


def test_quota_does_not_change_free(blue):
    quota(blue, 0)
    assert blue("free", room="blue")["free"] == [{"start": 0, "end": DAY}]
