import pytest

from test_rooms import refused

DAY = 1440


@pytest.fixture
def rooms(send):
    for name, seats in [("tiny", 2), ("red", 8), ("blue", 8), ("big", 20)]:
        send("add_room", room=name, seats=seats)


def book(send, room, start, end, person="ann", **fields):
    answer = send("book", room=room, start=start, end=end, person=person,
                  **fields)
    assert answer["ok"], answer


def planned(send, **fields):
    """The numbers of the bookings in the plan."""
    answer = send("plan", **fields)
    assert answer["ok"], answer
    return [entry["booking"] for entry in answer["bookings"]]


def test_entry_has_all_fields(send, rooms):
    book(send, "red", 60, 90, person="bob", people=3)
    entry = {"booking": 1, "room": "red", "start": 60, "end": 90,
             "person": "bob", "people": 3, "confirmed": False}
    assert send("plan", day=0) == {"ok": True, "bookings": [entry]}
    send("confirm", booking=1)
    assert send("plan", day=0) == {
        "ok": True, "bookings": [{**entry, "confirmed": True}]}


def test_sorted_by_start_then_listing_order_of_rooms(send, rooms):
    for room in ["tiny", "red", "blue", "big"]:
        book(send, room, 60, 90)
    book(send, "tiny", 0, 30)
    assert planned(send, day=0) == [5, 4, 3, 2, 1]


def test_only_bookings_of_that_day(send, rooms):
    book(send, "red", DAY - 60, DAY)
    book(send, "red", DAY, DAY + 60)
    book(send, "red", 2 * DAY, 2 * DAY + 60)
    assert planned(send, day=0) == [1]
    assert planned(send, day=1) == [2]
    assert planned(send, day=3) == []


def test_past_bookings_stay_and_day_defaults_to_today(send, rooms):
    book(send, "red", 0, 60)
    book(send, "red", DAY, DAY + 60)
    send("now", time=DAY + 100)
    assert planned(send, day=0) == [1]
    assert planned(send) == [2]


def test_joined_room_is_listed_once_under_its_name(send, rooms):
    send("join", room="both", parts=["red", "blue"])
    book(send, "both", 0, 60)
    answer = send("plan", day=0)
    assert [entry["room"] for entry in answer["bookings"]] == ["both"]


def test_first_cuts_the_list(send, rooms):
    book(send, "red", 0, 60)
    book(send, "blue", 0, 60)
    assert planned(send, day=0, first=1) == [2]


def test_no_rooms(send):
    assert send("plan", day=0) == {"ok": True, "bookings": []}


@pytest.mark.parametrize("day", [-1, 1.0, "0", True, None])
def test_bad_day(send, day):
    assert send("plan", day=day) == refused("bad_value")
