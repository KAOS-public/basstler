import pytest
from conftest import refused, rooms  # noqa: F401

DAY = 1440


def book(send, room, start, end):
    return send("book", room=room, start=start, end=end, person="ann")


def find(send, people=4, minutes=60, **fields):
    return send("find", people=people, minutes=minutes, **fields)


def found(room, start):
    return {"ok": True, "room": room, "start": start}


def test_first_room_of_the_list_wins(send, rooms):
    assert find(send, day=0) == found("big", 0)
    assert find(send, day=2) == found("big", 2 * DAY)
    assert find(send) == found("big", 0)


def test_earliest_time_comes_before_room_order(send, rooms):
    book(send, "blue", 0, 100)
    book(send, "red", 0, 50)
    book(send, "big", 0, 20)
    assert find(send) == found("big", 20)


def test_only_rooms_with_enough_seats(send, rooms):
    book(send, "big", 0, 30)
    assert find(send, people=5) == found("big", 30)
    assert find(send, people=11) == refused("nothing_free")


def test_stretch_must_be_long_enough(send, rooms):
    send("set_hours", open=480, close=600)
    for room in ("blue", "red", "big"):
        book(send, room, 510, 540)
    assert find(send, minutes=30) == found("big", 480)
    assert find(send, minutes=31) == found("big", 540)
    assert find(send, minutes=60) == found("big", 540)
    assert find(send, minutes=61) == refused("nothing_free")


def test_gaps_and_blocks_are_kept(send, rooms):
    for room in ("red", "big"):
        send("block", room=room, start=0, end=DAY)
    book(send, "blue", 100, 200)
    send("set_gap", room="blue", minutes=15)
    send("block", room="blue", start=0, end=50)
    assert find(send, minutes=20) == found("blue", 65)
    assert find(send, minutes=21) == found("blue", 215)


def test_persons_and_quotas_do_not_matter(send, rooms):
    send("set_quota", person="ann", minutes=0)
    assert find(send, person="ann") == found("big", 0)


def test_find_books_nothing(send, rooms):
    find(send)
    assert send("bookings", room="blue")["bookings"] == []


def test_no_rooms(send):
    assert find(send) == refused("nothing_free")


def test_whole_floats_count(send, rooms):
    assert find(send, people=4.0, minutes=60.0, day=1.0) == found("big", DAY)


@pytest.mark.parametrize("name", ["people", "minutes"])
@pytest.mark.parametrize("value", [0, -1, 1.5, "4", None, True, [4]])
def test_bad_people_or_minutes(send, name, value):
    assert find(send, **{name: value}) == refused("bad_value")


@pytest.mark.parametrize("fields", [{"people": 4}, {"minutes": 60}])
def test_people_and_minutes_are_required(send, fields):
    assert send("find", **fields) == refused("bad_value")


@pytest.mark.parametrize("day", [-1, 1.5, "0", None])
def test_bad_day(send, day):
    assert find(send, day=day) == refused("bad_value")


def test_rooms_with_equal_seats_go_by_name(send, rooms):
    send("block", room="big", start=0, end=DAY)
    assert find(send) == found("blue", 0)
