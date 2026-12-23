import pytest

from test_rooms import OK, refused

DAY = 1440


def find(run, people=1, minutes=60, **fields):
    return run("find", people=people, minutes=minutes, **fields)


def found(room, start):
    return {**OK, "room": room, "start": start}


def book(run, start, end, room="blue", **fields):
    return run("book", room=room, start=start, end=end, person="ann",
               **fields)


def test_an_empty_room_is_found_at_the_opening_time(blue):
    blue("set_hours", open=480, close=1080)
    assert find(blue, day=0) == found("blue", 480)
    assert find(blue, day=2) == found("blue", 2 * DAY + 480)
    assert find(blue) == found("blue", 480)


def test_the_first_stretch_that_is_long_enough_with_gap(blue):
    book(blue, 30, 100)
    book(blue, 190, 200)
    blue("set_gap", room="blue", minutes=10)
    assert find(blue, minutes=20) == found("blue", 0)
    assert find(blue, minutes=21) == found("blue", 110)
    assert find(blue, minutes=70) == found("blue", 110)
    assert find(blue, minutes=71) == found("blue", 210)


def test_blocked_time_is_passed_over(blue):
    blue("block", room="blue", start=0, end=100)
    assert find(blue) == found("blue", 100)


def test_the_earliest_time_wins_over_the_room_order(blue):
    blue("add_room", room="small", seats=2)
    book(blue, 0, 10, room="small")
    assert find(blue) == found("blue", 0)


@pytest.mark.parametrize("rooms, first", [
    ([("a", 4), ("z", 9)], "z"),
    ([("b", 4), ("a", 4)], "a"),
    ([("a", 4), ("B", 4)], "B"),
])
def test_equal_times_go_by_the_room_order(run, rooms, first):
    for name, seats in rooms:
        run("add_room", room=name, seats=seats)
    assert find(run) == found(first, 0)


def test_only_rooms_with_enough_seats(blue):
    blue("add_room", room="small", seats=2)
    assert find(blue, people=2) == found("blue", 0)
    assert find(blue, people=8) == found("blue", 0)
    assert find(blue, people=9) == refused("nothing_free")


def test_nothing_free(run):
    assert find(run) == refused("nothing_free")
    run("add_room", room="blue", seats=8)
    assert find(run, minutes=DAY) == found("blue", 0)
    assert find(run, minutes=DAY + 1) == refused("nothing_free")


def test_persons_and_quotas_do_not_matter(blue):
    blue("set_quota", person="ann", minutes=0)
    assert find(blue, person="ann") == found("blue", 0)


@pytest.mark.parametrize("field", ["people", "minutes", "day"])
@pytest.mark.parametrize("value", [-1, 1.5, "1", None])
def test_bad_values_come_before_nothing_free(run, field, value):
    fields = {"people": 1, "minutes": 1, field: value}
    assert run("find", **fields) == refused("bad_value")


@pytest.mark.parametrize("field", ["people", "minutes"])
def test_zero_is_bad(blue, field):
    assert find(blue, **{field: 0}) == refused("bad_value")


def test_find_books_nothing_and_ignores_first(blue):
    assert find(blue, first=0) == found("blue", 0)
    assert blue("bookings", room="blue") == {**OK, "bookings": []}
