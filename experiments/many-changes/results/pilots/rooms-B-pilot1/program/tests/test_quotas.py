import pytest

from helpers import OK, book, refused

WEEK = 7 * 1440


@pytest.fixture(autouse=True)
def second_room(run):
    run("add_room", room="red", seats=8)


def quota(run, minutes, person="ann"):
    return run("set_quota", person=person, minutes=minutes)


def move(run, number, start, end):
    return run("move", booking=number, room="blue", start=start, end=end)


def series(run, every, times=3):
    return run("book_series", room="blue", start=0, end=100, person="ann",
               every=every, times=times)


def state(run):
    return (run("bookings", room="blue"), run("bookings", room="red"),
            run("messages", person="ann"))


def test_quota_counts_all_rooms_of_one_person(run):
    assert quota(run, 300) == OK
    assert book(run, 0, 200)["ok"]
    assert book(run, 0, 500, room="red", person="bob")["ok"]
    assert book(run, 1440, 1541, room="red") == refused("over_quota")
    assert book(run, 1440, 1540, room="red") == {"ok": True, "booking": 3}
    assert book(run, 2880, 2881) == refused("over_quota")


def test_each_week_has_its_own_minutes(run):
    quota(run, 100)
    assert book(run, WEEK - 100, WEEK)["ok"]
    assert book(run, WEEK, WEEK + 100)["ok"]
    assert book(run, 0, 1) == refused("over_quota")
    assert book(run, 2 * WEEK - 1, 2 * WEEK) == refused("over_quota")


def test_zero_and_no_limit(run):
    quota(run, 0)
    assert book(run, 0, 1) == refused("over_quota")
    assert quota(run, None) == OK
    assert book(run, 0, 1000)["ok"]


@pytest.mark.parametrize("minutes", [-1, 1.5, 300.0, "300"])
def test_bad_quota_changes_nothing(run, minutes):
    quota(run, 10)
    assert quota(run, minutes) == refused("bad_value")
    assert book(run, 0, 11) == refused("over_quota")
    assert book(run, 0, 10)["ok"]


def test_old_bookings_stay_but_cannot_be_moved_over_quota(run):
    book(run, 0, 200)
    before = state(run)
    assert quota(run, 100) == OK
    assert state(run) == before
    assert move(run, 1, 0, 200) == refused("over_quota")
    assert move(run, 1, 0, 101) == refused("over_quota")
    assert state(run) == before
    assert move(run, 1, 0, 100) == OK
    assert run("cancel", booking=1) == OK


def test_move_does_not_count_the_old_time(run):
    quota(run, 100)
    book(run, 0, 100)
    assert move(run, 1, 50, 150) == OK


def test_move_counts_the_week_moved_to(run):
    quota(run, 100)
    book(run, 0, 100)
    book(run, WEEK, WEEK + 60)
    assert move(run, 2, 200, 260) == refused("over_quota")
    assert move(run, 1, WEEK + 100, WEEK + 200) == refused("over_quota")
    assert move(run, 1, 2 * WEEK, 2 * WEEK + 100) == OK


def test_series_counts_its_own_bookings(run):
    quota(run, 200)
    before = state(run)
    assert series(run, every=1) == refused("over_quota")
    assert state(run) == before
    assert series(run, every=7) == {
        "ok": True, "series": 1, "bookings": [1, 2, 3]}


def test_series_is_refused_for_a_later_week(run):
    quota(run, 150)
    book(run, WEEK + 200, WEEK + 300)
    before = state(run)
    assert series(run, every=7) == refused("over_quota")
    assert state(run) == before


@pytest.mark.parametrize("changes,code", [
    ({"people": 9}, "too_small"),
    ({"end": 2000}, "outside_hours"),
    ({}, "over_quota"),
])
def test_over_quota_comes_directly_before_taken(run, changes, code):
    book(run, 0, 100, person="bob")
    quota(run, 10)
    request = {"room": "blue", "start": 0, "end": 100, "person": "ann"}
    assert run("book", **{**request, **changes}) == refused(code)


def test_free_ignores_quotas(run):
    quota(run, 0)
    assert run("free", room="blue", day=0)["free"] == [
        {"start": 0, "end": 1440}]
