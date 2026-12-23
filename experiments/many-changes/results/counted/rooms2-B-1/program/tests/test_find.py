import pytest

from conftest import refused

DAY = 1440


def found(room, start):
    return {"ok": True, "room": room, "start": start}


def find(send, people=1, minutes=60, **fields):
    return send("find", people=people, minutes=minutes, **fields)


def book(send, start, end, room="blue", **fields):
    return send("book", room=room, start=start, end=end, person="a", **fields)


def test_empty_room_on_the_asked_day(blue):
    blue("set_hours", open=480, close=600)
    assert find(blue, people=4, day=0) == found("blue", 480)
    assert find(blue, day=1) == found("blue", DAY + 480)
    assert find(blue) == found("blue", 480)


def test_without_rooms_or_seats_nothing_is_free(send):
    assert find(send) == refused("nothing_free")
    send("add_room", room="blue", seats=4)
    assert find(send, people=5) == refused("nothing_free")


def test_length_must_fit_the_hours_exactly(blue):
    blue("set_hours", open=100, close=160)
    assert find(blue, minutes=60) == found("blue", 100)
    assert find(blue, minutes=61) == refused("nothing_free")


def test_first_stretch_long_enough(blue):
    book(blue, 30, 40)
    book(blue, 100, 110)
    assert find(blue, minutes=30) == found("blue", 0)
    assert find(blue, minutes=31) == found("blue", 40)
    assert find(blue, minutes=61) == found("blue", 110)


def test_gap_and_blocks_count(blue):
    book(blue, 0, 10)
    blue("set_gap", room="blue", minutes=5)
    assert find(blue) == found("blue", 15)
    blue("block", room="blue", start=50, end=90)
    assert find(blue) == found("blue", 95)


def test_earliest_start_beats_room_order(blue):
    blue("add_room", room="big", seats=9)
    book(blue, 0, 10)
    assert find(blue) == found("big", 0)


@pytest.mark.parametrize("rooms, winner", [
    ([("a", 2), ("b", 3)], "b"),
    ([("b", 2), ("a", 2)], "a"),
    ([("a", 2), ("Z", 2)], "Z"),
])
def test_equal_start_goes_to_the_first_of_the_room_order(send, rooms, winner):
    for name, seats in rooms:
        send("add_room", room=name, seats=seats)
    assert find(send) == found(winner, 0)


def test_quotas_persons_and_first_do_not_matter(blue):
    blue("set_quota", person="a", minutes=0)
    assert find(blue, person="a", first=0) == found("blue", 0)


def test_waiting_requests_are_tried_only_after_accepted_finds(blue,
                                                           monkeypatch):
    from hotel import Hotel
    tried = []
    monkeypatch.setattr(Hotel, "try_waiting", lambda self: tried.append(1))
    find(blue, people=9)
    assert tried == []
    find(blue)
    assert tried == [1]


def test_find_books_nothing(blue):
    find(blue)
    assert blue("bookings", room="blue")["bookings"] == []


def test_whole_numbers_are_answered_as_integers(blue):
    answer = find(blue, people=4.0, minutes=60.0, day=1.0)
    assert repr(answer["start"]) == "1440"


@pytest.mark.parametrize("fields", [
    {"people": 0}, {"people": 1.5}, {"people": None}, {"minutes": 0},
    {"minutes": "60"}, {"day": -1}, {"day": None},
])
def test_bad_values_come_before_nothing_free(send, fields):
    assert find(send, **fields) == refused("bad_value")
