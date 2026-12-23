import pytest

from test_rooms import OK, refused

DAY = 1440
WEEK = 7 * DAY


def book(run, room, start, end, **fields):
    return run("book", room=room, start=start, end=end, person="ann",
               **fields)


def usage(run, **fields):
    """The usage as (room, minutes) pairs, in the order of the answer."""
    answer = run("usage", **fields)
    assert answer["ok"]
    return [(r["room"], r["minutes"]) for r in answer["rooms"]]


def test_the_answer_lists_every_room(blue):
    book(blue, "blue", 0, 120)
    blue("add_room", room="red", seats=2)
    assert blue("usage", week=0) == {**OK, "rooms": [
        {"room": "blue", "minutes": 120}, {"room": "red", "minutes": 0}]}


def test_without_rooms_the_list_is_empty(run):
    assert run("usage", week=0) == {**OK, "rooms": []}


def test_only_bookings_of_that_week_count(blue):
    book(blue, "blue", 0, 10)
    book(blue, "blue", WEEK - 20, WEEK)
    book(blue, "blue", WEEK, WEEK + 40)
    assert usage(blue, week=0) == [("blue", 30)]
    assert usage(blue, week=1) == [("blue", 40)]
    assert usage(blue, week=2) == [("blue", 0)]


def test_a_week_left_out_is_the_present_one(blue):
    book(blue, "blue", WEEK, WEEK + 40)
    assert usage(blue) == [("blue", 0)]
    blue("now", time=WEEK + 100)
    assert usage(blue) == [("blue", 40)]  # also though it is past


def test_joined_bookings_count_for_parts_but_not_the_other_way(run):
    for name, seats in (("a", 3), ("b", 2), ("c", 1)):
        run("add_room", room=name, seats=seats)
    run("join", room="ab", parts=["a", "b"])
    run("join", room="bc", parts=["b", "c"])
    book(run, "ab", 0, 60)
    book(run, "a", 60, 90)
    assert usage(run, week=0) == [
        ("ab", 60), ("a", 90), ("bc", 0), ("b", 60), ("c", 0)]


def test_cancelled_waiting_and_blocked_time_do_not_count(blue):
    book(blue, "blue", 0, 60)
    book(blue, "blue", 0, 60, wait=True)
    blue("block", room="blue", start=100, end=200)
    assert usage(blue, week=0) == [("blue", 60)]
    blue("cancel_waiting", waiting=1)
    blue("cancel", booking=1)
    assert usage(blue, week=0) == [("blue", 0)]


def test_first_cuts_the_sorted_list(blue):
    blue("add_room", room="big", seats=20)
    assert usage(blue, week=0, first=1) == [("big", 0)]


@pytest.mark.parametrize("fields", [
    {"week": -1}, {"week": 0.5}, {"week": None}, {"week": "0"},
    {"week": 0, "first": 0}])
def test_bad_values_are_refused(blue, fields):
    assert blue("usage", **fields) == refused("bad_value")
