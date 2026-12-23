import pytest

from test_rooms import refused

DAY = 1440


@pytest.fixture
def rooms(send):
    for name, seats in [("big", 20), ("red", 8), ("blue", 8), ("tiny", 2)]:
        send("add_room", room=name, seats=seats)


def book(send, room, start, end, **fields):
    answer = send("book", room=room, start=start, end=end, person="ann",
                  **fields)
    assert answer["ok"], answer


def find(send, people=4, minutes=60, **fields):
    return send("find", people=people, minutes=minutes, **fields)


def found(room, start):
    return {"ok": True, "room": room, "start": start}


def test_first_room_in_listing_order_with_enough_seats(send, rooms):
    assert find(send, day=0) == found("big", 0)
    assert find(send, people=2) == found("big", 0)
    assert find(send, people=8) == found("big", 0)
    assert find(send, people=9) == found("big", 0)


def test_earlier_time_beats_listing_order(send, rooms):
    book(send, "blue", 0, 60)
    book(send, "red", 0, 30)
    book(send, "big", 0, 10)
    assert find(send) == found("big", 10)


def test_too_short_spans_are_passed_over(send, rooms):
    for room in ["blue", "red", "big"]:
        book(send, room, 30, 100)
    assert find(send, minutes=30) == found("big", 0)
    assert find(send, minutes=31) == found("big", 100)


def test_day_hours_gap_and_blocks_count(send, rooms):
    send("set_hours", open=480, close=600)
    assert find(send, day=2) == found("big", 2 * DAY + 480)
    book(send, "blue", 480, 500)
    send("set_gap", room="blue", minutes=15)
    send("block", room="red", start=0, end=520)
    send("block", room="big", start=0, end=530)
    assert find(send) == found("blue", 515)


def test_whole_open_day_fits_but_no_longer(send, rooms):
    send("set_hours", open=480, close=600)
    assert find(send, minutes=120) == found("big", 480)
    assert find(send, minutes=121) == refused("nothing_free")


def test_nothing_free(send):
    assert find(send) == refused("nothing_free")
    send("add_room", room="tiny", seats=2)
    assert find(send) == refused("nothing_free")


def test_quota_does_not_matter(send, rooms):
    send("set_quota", person="ann", minutes=0)
    assert find(send, person="ann") == found("big", 0)


def test_find_books_nothing(send, rooms):
    find(send)
    assert send("bookings", room="blue") == {"ok": True, "bookings": []}


@pytest.mark.parametrize("field", ["people", "minutes"])
@pytest.mark.parametrize("value", [0, -1, 1.5, 4.0, "4", None, True])
def test_bad_people_and_minutes(send, field, value):
    assert find(send, **{field: value}) == refused("bad_value")


@pytest.mark.parametrize("fields", [{"people": 4}, {"minutes": 60}])
def test_people_and_minutes_are_required(send, fields):
    assert send("find", **fields) == refused("bad_value")


@pytest.mark.parametrize("day", [-1, 1.0, True, None])
def test_bad_day(send, day):
    assert find(send, day=day) == refused("bad_value")
