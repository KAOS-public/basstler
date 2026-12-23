import pytest

DAY = 1440
NOTHING_FREE = {"ok": False, "error": "nothing_free"}
BAD_VALUE = {"ok": False, "error": "bad_value"}


def found(room, start):
    return {"ok": True, "room": room, "start": start}


def find(ask, people=1, minutes=60, **fields):
    return ask("find", people=people, minutes=minutes, **fields)


def book(ask, start, end, room="blue", **fields):
    return ask(
        "book", room=room, start=start, end=end, person="ann", **fields
    )


def test_an_empty_room_is_found_at_the_start_of_the_day(blue):
    assert find(blue, day=0) == found("blue", 0)
    assert find(blue, day=2.0) == found("blue", 2 * DAY)


def test_day_can_be_left_out(blue):
    assert find(blue, people=8.0, minutes=60.0) == found("blue", 0)


def test_no_room_at_all(ask):
    assert find(ask) == NOTHING_FREE


def test_too_few_seats(blue):
    assert find(blue, people=9) == NOTHING_FREE


def test_first_stretch_that_is_long_enough(blue):
    book(blue, 30, 100)
    book(blue, 159, 200)
    assert find(blue, minutes=30) == found("blue", 0)
    assert find(blue, minutes=59) == found("blue", 100)
    assert find(blue, minutes=60) == found("blue", 200)


def test_hours_gap_and_blocks_count(blue):
    blue("set_hours", open=480, close=1080)
    blue("set_gap", room="blue", minutes=15)
    book(blue, 480, 540)
    blue("block", room="blue", start=575, end=585)
    assert find(blue, minutes=5) == found("blue", 555)
    assert find(blue, minutes=6) == found("blue", 600)
    assert find(blue, minutes=480) == found("blue", 600)
    assert find(blue, minutes=481) == NOTHING_FREE
    assert find(blue, minutes=600, day=1) == found("blue", DAY + 480)
    assert find(blue, minutes=601, day=1) == NOTHING_FREE


def test_earlier_time_beats_the_order_of_rooms(blue):
    blue("add_room", room="big", seats=20)
    book(blue, 0, 60)
    assert find(blue) == found("big", 0)


@pytest.mark.parametrize("people, room", [(1, "big"), (9, "big")])
def test_same_time_takes_the_first_room_of_lists(ask, people, room):
    for name, seats in [("red", 8), ("big", 20), ("blue", 8), ("tiny", 2)]:
        ask("add_room", room=name, seats=seats)
    assert find(ask, people=people) == found(room, 0)


def test_quotas_do_not_matter(blue):
    blue("set_quota", person="ann", minutes=0)
    assert find(blue, person="ann") == found("blue", 0)


def test_finding_books_nothing(blue):
    find(blue)
    assert blue("bookings", room="blue")["bookings"] == []


@pytest.mark.parametrize("field", ["people", "minutes"])
@pytest.mark.parametrize("value", [0, -1, 1.5, "2", None, True])
def test_bad_people_or_minutes(ask, field, value):
    assert find(ask, **{field: value}) == BAD_VALUE


@pytest.mark.parametrize("fields", [{"people": 1}, {"minutes": 1}])
def test_people_and_minutes_are_required(blue, fields):
    assert blue("find", **fields) == BAD_VALUE


@pytest.mark.parametrize("day", [-1, 0.5, "0", None, True])
def test_bad_day(ask, day):
    assert find(ask, day=day) == BAD_VALUE
