import pytest

from test_rooms import OK, refused
from test_usage import DAY, book


def plan(run, **fields):
    answer = run("plan", **fields)
    assert answer["ok"]
    return answer["bookings"]


def numbers(run, **fields):
    return [b["booking"] for b in plan(run, **fields)]


def test_a_booking_is_listed_with_all_its_fields(blue):
    book(blue, "blue", 60, 120, people=3)
    assert blue("plan", day=0) == {**OK, "bookings": [
        {"booking": 1, "room": "blue", "start": 60, "end": 120,
         "person": "ann", "people": 3, "confirmed": False}]}


def test_confirmed_shows_and_a_move_takes_it_away(blue):
    book(blue, "blue", 60, 120)
    blue("confirm", booking=1)
    assert plan(blue, day=0)[0]["confirmed"] is True
    blue("move", booking=1, room="blue", start=200, end=260)
    assert plan(blue, day=0)[0]["confirmed"] is False


def test_sorted_by_start_then_by_the_order_of_rooms(run):
    for name, seats in (("small", 1), ("b", 5), ("a", 5), ("big", 9)):
        run("add_room", room=name, seats=seats)
    book(run, "small", 60, 90)
    book(run, "b", 60, 90)
    book(run, "big", 100, 130)
    book(run, "a", 60, 90)
    book(run, "big", 0, 30)
    assert [(b["start"], b["room"]) for b in plan(run, day=0)] == [
        (0, "big"), (60, "a"), (60, "b"), (60, "small"), (100, "big")]


def test_only_bookings_of_that_day(blue):
    book(blue, "blue", DAY - 30, DAY)
    book(blue, "blue", DAY, DAY + 30)
    assert numbers(blue, day=0) == [1]
    assert numbers(blue, day=1) == [2]
    assert numbers(blue, day=2) == []


def test_a_day_left_out_is_the_present_one(blue):
    book(blue, "blue", DAY, DAY + 30)
    assert numbers(blue) == []
    blue("now", time=DAY + 100)
    assert numbers(blue) == [1]  # also though it is past


def test_a_joined_booking_is_listed_once_under_its_room(run):
    run("add_room", room="a", seats=2)
    run("add_room", room="b", seats=2)
    run("join", room="ab", parts=["a", "b"])
    book(run, "ab", 0, 60)
    assert [b["room"] for b in plan(run, day=0)] == ["ab"]


def test_cancelled_and_waiting_are_not_listed(blue):
    book(blue, "blue", 0, 60)
    book(blue, "blue", 0, 60, wait=True)
    assert numbers(blue, day=0) == [1]
    blue("cancel", booking=1)  # the waiting request is booked after it
    assert numbers(blue, day=0) == [2]


def test_without_rooms_the_list_is_empty(run):
    assert run("plan", day=0) == {**OK, "bookings": []}


def test_first_cuts_the_sorted_list(blue):
    book(blue, "blue", 100, 130)
    book(blue, "blue", 0, 30)
    assert numbers(blue, day=0, first=1) == [2]


@pytest.mark.parametrize("fields", [
    {"day": -1}, {"day": 0.5}, {"day": None}, {"day": "0"},
    {"day": 0, "first": 0}])
def test_bad_values_are_refused(blue, fields):
    assert blue("plan", **fields) == refused("bad_value")
