import pytest

from helpers import book, refused


def find(run, minutes=60, people=4, day=0):
    return run("find", people=people, minutes=minutes, day=day)


def found(start, room="blue"):
    return {"ok": True, "room": room, "start": start}


def test_empty_room_is_free_from_the_start_of_the_day(run):
    assert find(run) == found(0)
    assert find(run, day=2) == found(2880)


def test_starts_when_the_room_opens(run):
    run("set_hours", open=480, close=600)
    assert find(run, day=1) == found(1920)
    assert find(run, minutes=120) == found(480)
    assert find(run, minutes=121) == refused("nothing_free")


def test_skips_stretches_that_are_too_short(run):
    run("set_gap", room="blue", minutes=10)
    book(run, 60, 100)
    book(run, 179, 200)
    assert find(run, minutes=50) == found(0)
    assert find(run, minutes=59) == found(110)
    assert find(run, minutes=60) == found(210)


def test_keeps_clear_of_blocks(run):
    run("block", room="blue", start=30, end=90)
    assert find(run) == found(90)


def test_earliest_room_wins_over_room_order(run):
    run("add_room", room="red", seats=20)
    book(run, 0, 10)
    assert find(run) == found(0, "red")


@pytest.mark.parametrize("name, seats, first", [
    ("red", 4, "red"), ("red", 9, "blue"),
    ("amber", 8, "amber"), ("cyan", 8, "blue"),
])
def test_equal_times_go_by_room_order(run, name, seats, first):
    run("add_room", room=name, seats=seats)
    assert find(run) == found(0, first)


def test_only_rooms_with_enough_seats(run):
    run("add_room", room="red", seats=4)
    assert find(run, people=8) == found(0)
    assert find(run, people=9) == refused("nothing_free")


def test_no_rooms(run):
    run("remove_room", room="blue")
    assert find(run) == refused("nothing_free")


def test_quotas_and_waiting_requests_do_not_matter(run):
    run("set_quota", person="ann", minutes=0)
    assert find(run) == found(0)
    run("set_quota", person="ann", minutes=None)
    book(run, 0, 10)
    run("book", room="blue", start=0, end=100, person="bob", wait=True)
    assert find(run) == found(10)


def test_books_nothing(run):
    find(run)
    assert run("bookings", room="blue")["bookings"] == []


@pytest.mark.parametrize("field, value", [
    ("people", 0), ("people", 2.0), ("people", None),
    ("minutes", 0), ("minutes", "60"),
    ("day", -1), ("day", 0.0),
])
def test_bad_values(run, field, value):
    assert find(run, **{field: value}) == refused("bad_value")


def test_bad_value_comes_before_nothing_free(run):
    assert find(run, people=99, day=-1) == refused("bad_value")


@pytest.mark.parametrize("gap", [0, 15])
def test_agrees_with_what_book_accepts(run, gap):
    run("set_hours", open=100, close=400)
    run("set_gap", room="blue", minutes=gap)
    book(run, 130, 170)
    run("block", room="blue", start=250, end=260)
    start = find(run, minutes=60)["start"]
    for earlier in range(100, start):
        assert not book(run, earlier, earlier + 60)["ok"]
    assert book(run, start, start + 60)["ok"]
