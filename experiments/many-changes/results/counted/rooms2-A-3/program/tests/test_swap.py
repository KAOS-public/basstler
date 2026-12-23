import pytest
from conftest import refused


@pytest.fixture
def rooms(send):
    """Booking 1 (ann, 4 people) in blue and booking 2 (bo) in red."""
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=4)
    send("book", room="blue", start=600, end=660, person="ann", people=4)
    send("book", room="red", start=700, end=730, person="bo")


def swap(send, first=1, second=2):
    return send("swap", first=first, second=second)


def state(send):
    return [send("bookings", room=room)["bookings"]
            for room in ("blue", "red")]


def entry(booking, start, end, person, people=1):
    return {"booking": booking, "start": start, "end": end,
            "person": person, "people": people}


def test_swap_exchanges_rooms_and_times(send, rooms):
    assert swap(send) == {"ok": True, "minutes": 90}
    assert state(send) == [[entry(2, 600, 660, "bo")],
                           [entry(1, 700, 730, "ann", 4)]]


def test_minutes_count_a_person_once(send, rooms):
    send("book", room="red", start=0, end=10, person="ann")
    assert swap(send, 1, 3) == {"ok": True, "minutes": 70}


def test_both_persons_are_told_of_the_move(send, rooms):
    swap(send, 2, 1.0)
    assert send("messages", person="ann")["messages"][-1] == {
        "kind": "moved", "booking": 1, "room": "red",
        "start": 700, "end": 730}
    assert send("messages", person="bo")["messages"][-1] == {
        "kind": "moved", "booking": 2, "room": "blue",
        "start": 600, "end": 660}


def test_series_membership_is_kept(send, rooms):
    send("book_series", room="red", start=800, end=830, person="cy",
         every=1, times=2)
    assert swap(send, 1, 3)["ok"]
    assert send("cancel_series", series=1) == {"ok": True, "cancelled": 2}
    assert state(send)[0] == []


@pytest.mark.parametrize("first, second, error", [
    (1, 1, "bad_value"),
    (1, 1.0, "bad_value"),
    (9, 9, "bad_value"),
    (1, 9, "unknown_booking"),
    (9, 1, "unknown_booking"),
    ("1", "1", "unknown_booking"),
    ([1], 2, "unknown_booking"),
    (None, None, "unknown_booking")])
def test_wrong_numbers(send, rooms, first, second, error):
    before = state(send)
    assert swap(send, first, second) == refused(error)
    assert state(send) == before


def close_early(send):
    send("set_hours", open=0, close=700)


def limit(person):
    return lambda send: send("set_quota", person=person, minutes=10)


def crowd(room, start):
    """Books next to one of the two and only then asks for a gap."""
    def change(send):
        send("book", room=room, start=start, end=start + 30, person="cy")
        send("set_gap", room=room, minutes=15)
    return change


crowd_red, crowd_blue = crowd("red", 660), crowd("blue", 660)


@pytest.mark.parametrize("changes, error", [
    ([close_early], "outside_hours"),
    ([limit("ann")], "over_quota"),
    ([limit("bo")], "over_quota"),
    ([crowd_red], "taken"),
    ([crowd_blue], "taken"),
    # The error that comes first counts, whichever booking has it.
    ([limit("bo"), close_early], "outside_hours"),
    ([crowd_blue, close_early], "outside_hours"),
    ([crowd_blue, limit("bo")], "over_quota"),
    ([crowd_red, limit("bo")], "over_quota")])
def test_rules_of_a_new_booking(send, rooms, changes, error):
    for change in changes:
        change(send)
    before = state(send)
    assert swap(send) == refused(error)
    assert swap(send, 2, 1) == refused(error)
    assert state(send) == before


def test_too_small_comes_before_other_errors(send, rooms):
    send("add_room", room="tiny", seats=2)
    send("book", room="tiny", start=800, end=830, person="cy")
    close_early(send)
    assert swap(send, 1, 3) == refused("too_small")
    assert swap(send, 3, 1) == refused("too_small")


def test_gap_holds_between_the_two(send, rooms):
    send("book", room="blue", start=660, end=690, person="cy")
    send("set_gap", room="blue", minutes=5)
    assert swap(send, 1, 3) == refused("taken")


def test_quota_counts_the_new_times_only(send, rooms):
    send("book", room="red", start=20000, end=20060, person="ann")
    send("set_quota", person="ann", minutes=60)
    # ann's two bookings lie in different weeks and each week stays within 60.
    assert swap(send, 1, 3)["ok"]


def test_quota_holds_in_the_new_week(send, rooms):
    send("book", room="red", start=20000, end=20060, person="cy")
    send("book", room="red", start=20100, end=20130, person="ann")
    send("set_quota", person="ann", minutes=80)
    assert swap(send, 1, 3) == refused("over_quota")
