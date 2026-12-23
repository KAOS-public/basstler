import pytest
from conftest import book, refused

DAY = 1440


def swap(send, first=1, second=2):
    return send("swap", first=first, second=second)


def state(send):
    return [send("bookings", room=room)["bookings"]
            for room in ("blue", "red")]


def places(send, room):
    return [(entry["booking"], entry["start"], entry["end"])
            for entry in send("bookings", room=room)["bookings"]]


def test_exchanges_rooms_and_times(two):
    book(two, 0, 100, people=2)
    book(two, 200, 230, room="red", person="bo")
    assert swap(two) == {"ok": True, "minutes": 130}
    assert state(two) == [
        [{"booking": 2, "start": 0, "end": 100, "person": "bo", "people": 1}],
        [{"booking": 1, "start": 200, "end": 230, "person": "ann",
          "people": 2}]]
    assert book(two, 500, 510)["booking"] == 3


def test_minutes_count_each_person_once(two):
    book(two, 0, 100)
    book(two, 200, 230)
    book(two, 300, 305)
    assert swap(two, 1.0, 2.0) == {"ok": True, "minutes": 135}


def test_old_places_are_no_obstacle(two):
    two("set_gap", room="blue", minutes=10)
    book(two, 0, 100)
    book(two, 110, 130)
    assert swap(two)["ok"]
    assert places(two, "blue") == [(2, 0, 100), (1, 110, 130)]


def test_new_places_are_obstacles_to_each_other(two):
    book(two, 0, 100)
    book(two, 100, 130)
    two("set_gap", room="blue", minutes=10)
    assert swap(two) == refused("taken")


@pytest.mark.parametrize("first,second,error", [
    (1, 1, "bad_value"),
    (1, 1.0, "bad_value"),
    (9, 9, "bad_value"),
    (1, 9, "unknown_booking"),
    (9, 1, "unknown_booking"),
    ("1", "1", "unknown_booking"),
    (None, 2, "unknown_booking"),
])
def test_numbers(two, first, second, error):
    book(two, 0, 100)
    book(two, 200, 300)
    assert swap(two, first, second) == refused(error)


@pytest.mark.parametrize("command,fields,error", [
    ("set_hours", {"open": 0, "close": 250}, "outside_hours"),
    ("set_gap", {"room": "red", "minutes": 200}, "taken"),
    ("set_quota", {"person": "bo", "minutes": 50}, "over_quota"),
])
def test_refused_swap_changes_nothing(two, command, fields, error):
    book(two, 0, 100)
    book(two, 200, 300, room="red", person="bo")
    book(two, 400, 410, room="red", person="cy")
    two(command, **fields)
    before = state(two)
    assert swap(two) == refused(error)
    assert state(two) == before
    assert len(two("messages", person="ann")["messages"]) == 1


@pytest.mark.parametrize("first,second", [(1, 2), (2, 1)])
def test_first_error_of_either_place_wins(two, first, second):
    book(two, 0, 100, people=3)
    book(two, 200, 300, room="red")
    two("set_hours", open=0, close=250)
    assert swap(two, first, second) == refused("too_small")


def test_blocks_touching_both_places(two):
    book(two, 0, 100)
    book(two, 200, 230, room="red")
    two("block", room="blue", start=100, end=150)
    two("block", room="red", start=150, end=200)
    assert swap(two)["ok"]


def test_quota_counts_both_new_times_and_no_old_one(two):
    week = 7 * DAY
    book(two, 0, 100)
    book(two, week, week + 100, room="red")
    two("set_quota", person="ann", minutes=100)
    assert swap(two)["ok"]


def test_quota_ignores_the_other_person(two):
    book(two, 0, 100)
    book(two, 200, 300, room="red", person="bo")
    two("set_quota", person="ann", minutes=100)
    two("set_quota", person="bo", minutes=100)
    assert swap(two)["ok"]


def test_messages_in_the_order_of_the_numbers(two):
    book(two, 0, 100)
    book(two, 200, 300, room="red")
    assert swap(two, 2, 1)["ok"]
    assert two("messages", person="ann")["messages"][2:] == [
        {"kind": "moved", "booking": 1, "room": "red", "start": 200,
         "end": 300},
        {"kind": "moved", "booking": 2, "room": "blue", "start": 0,
         "end": 100}]


def test_waiting_tried_after_the_swap(two):
    book(two, 0, 100)
    book(two, 200, 230, room="red")
    two("book", room="blue", start=50, end=90, person="bo", wait=True)
    assert swap(two)["ok"]
    assert places(two, "blue") == [(2, 0, 100)]  # still taken
    two("cancel", booking=2)
    two("book", room="red", start=200, end=230, person="cy", wait=True)
    book(two, 600, 700)
    assert swap(two, 1, 4)["ok"]
    assert places(two, "red") == [(4, 200, 230)]


def test_series_keeps_its_swapped_booking(two):
    two("book_series", room="blue", start=0, end=10, person="ann", every=1,
        times=2)
    book(two, 500, 600, room="red")
    assert swap(two, 1, 3)["ok"]
    assert two("cancel_series", series=1) == {"ok": True, "cancelled": 2}
    assert places(two, "blue") == [(3, 0, 10)]
