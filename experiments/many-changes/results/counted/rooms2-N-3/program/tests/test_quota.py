import pytest

from helpers import OK, move, refused

DAY = 1440
WEEK = 7 * DAY


def quota(send, minutes, person="ann"):
    return send("set_quota", person=person, minutes=minutes)


def book(send, start, end, room="blue", person="ann", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def series(send, every, times):
    return send("book_series", room="blue", start=0, end=60, person="ann",
                every=every, times=times)


def test_answers_with_the_quota_before_of_that_person(send):
    assert quota(send, 300) == {**OK, "before": None}
    assert quota(send, 0) == {**OK, "before": 300}
    assert quota(send, 10, person="bob") == {**OK, "before": None}
    assert quota(send, None) == {**OK, "before": 0}
    assert quota(send, 5) == {**OK, "before": None}


@pytest.mark.parametrize("minutes", [-1, 1.5, "300"])
def test_bad_value_changes_nothing(send, minutes):
    quota(send, 100)
    assert quota(send, minutes) == refused("bad_value")
    assert quota(send, None) == {**OK, "before": 100}


def test_quota_can_be_filled_but_not_exceeded(blue):
    quota(blue, 100)
    assert book(blue, 0, 60)["ok"]
    assert book(blue, 100, 141) == refused("over_quota")
    assert book(blue, 100, 140)["booking"] == 2
    assert book(blue, 200, 201) == refused("over_quota")
    assert book(blue, 200, 300, person="bob")["ok"]


def test_counts_over_all_rooms_but_only_within_the_week(blue):
    blue("add_room", room="red", seats=4)
    quota(blue, 60)
    book(blue, WEEK - 60, WEEK)
    assert book(blue, 0, 1, room="red") == refused("over_quota")
    assert book(blue, WEEK, WEEK + 60, room="red")["ok"]
    assert book(blue, 2 * WEEK - 1, 2 * WEEK) == refused("over_quota")
    assert book(blue, 2 * WEEK, 2 * WEEK + 60)["ok"]


def test_cancelled_bookings_and_no_limit_do_not_count(blue):
    quota(blue, 60)
    book(blue, 0, 60)
    blue("cancel", booking=1)
    assert book(blue, 0, 60)["ok"]
    quota(blue, None)
    assert book(blue, 60, 600)["ok"]


def test_move_does_not_count_the_old_time(blue):
    quota(blue, 60)
    book(blue, 0, 60)
    assert move(blue, 100, 160)["ok"]
    assert move(blue, 100, 161) == refused("over_quota")


def test_move_into_a_full_week_is_refused(blue):
    quota(blue, 60)
    book(blue, 0, 60)
    book(blue, WEEK, WEEK + 60)
    assert move(blue, 100, 101, booking=2) == refused("over_quota")
    starts = [b["start"] for b in blue("bookings", room="blue")["bookings"]]
    assert starts == [0, WEEK]


def test_bookings_stay_when_the_quota_drops(blue):
    book(blue, 0, 60)
    book(blue, 100, 160)
    quota(blue, 30)
    assert len(blue("bookings", room="blue")["bookings"]) == 2
    assert move(blue, 200, 210) == refused("over_quota")
    blue("cancel", booking=2)
    assert move(blue, 200, 230)["ok"]


def test_series_counts_its_earlier_bookings(blue):
    quota(blue, 119)
    assert series(blue, every=1, times=2) == refused("over_quota")
    assert blue("bookings", room="blue")["bookings"] == []
    assert series(blue, every=7, times=3)["bookings"] == [1, 2, 3]


@pytest.mark.parametrize("changes, error", [
    ({"people": 9}, "too_small"),
    ({"end": 2000}, "outside_hours"),
    ({}, "over_quota"),
])
def test_order_of_errors(blue, changes, error):
    book(blue, 0, 60, person="bob")
    quota(blue, 0)
    request = {"start": 0, "end": 60, **changes}
    assert book(blue, **request) == refused(error)


def test_quota_does_not_change_free(blue):
    before = blue("free", room="blue")
    quota(blue, 0)
    assert blue("free", room="blue") == before
