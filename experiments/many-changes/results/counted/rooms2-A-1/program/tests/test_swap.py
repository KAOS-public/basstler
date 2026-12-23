import pytest

from test_move import book, listed, rooms  # noqa: F401
from test_rooms import refused


def swap(send, first=1, second=2):
    return send("swap", first=first, second=second)


def entry(booking, start, end, person, people=1):
    return {"booking": booking, "start": start, "end": end, "person": person,
            "people": people}


def state(send):
    return listed(send, "blue"), listed(send, "red")


def test_swap_exchanges_rooms_and_times(send, rooms):
    book(send, 0, 60, people=3)
    book(send, 600, 720, room="red", person="bob", people=2)
    assert swap(send) == {"ok": True, "minutes": 180}
    assert state(send) == ([entry(2, 0, 60, "bob", 2)],
                           [entry(1, 600, 720, "ann", 3)])


def test_swap_within_a_room_ignores_old_places(send, rooms):
    book(send, 0, 60)
    book(send, 60, 180, person="bob")
    assert swap(send)["ok"]
    assert listed(send, "blue") == [entry(2, 0, 60, "bob"),
                                    entry(1, 60, 180, "ann")]


def test_swap_sends_a_message_for_both(send, rooms):
    book(send, 0, 60)
    book(send, 600, 660, room="red", person="bob")
    swap(send, 2, 1)
    for person, number, room, start in [("ann", 1, "red", 600),
                                        ("bob", 2, "blue", 0)]:
        assert send("messages", person=person)["messages"][-1] == {
            "kind": "moved", "booking": number, "room": room,
            "start": start, "end": start + 60}


@pytest.mark.parametrize("first,second,error", [
    (1, 1, "bad_value"),
    (9, 9, "bad_value"),
    (1, 9, "unknown_booking"),
    (9, 1, "unknown_booking"),
    (1, True, "unknown_booking"),
    ([1], [1], "unknown_booking"),
])
def test_swap_of_wrong_numbers(send, rooms, first, second, error):
    book(send, 0, 60)
    assert swap(send, first, second) == refused(error)


@pytest.mark.parametrize("command,fields,error", [
    # The first booking now lies outside the hours, so no one may get its place.
    ("set_hours", {"open": 550, "close": 1080}, "outside_hours"),
    ("set_quota", {"person": "ann", "minutes": 30}, "over_quota"),
    ("set_quota", {"person": "bob", "minutes": 30}, "over_quota"),
])
def test_rules_hold_for_both(send, rooms, command, fields, error):
    book(send, 500, 560)
    book(send, 600, 660, room="red", person="bob")
    send(command, **fields)
    before = state(send)
    assert swap(send) == refused(error)
    assert state(send) == before


@pytest.mark.parametrize("first,second", [(1, 2), (2, 1)])
def test_too_small_room_refuses_in_either_order(send, rooms, first, second):
    book(send, 0, 60, people=5)
    book(send, 0, 60, room="red", person="bob")
    before = state(send)
    assert swap(send, first, second) == refused("too_small")
    assert state(send) == before
    assert len(send("messages", person="bob")["messages"]) == 1


@pytest.mark.parametrize("first,second", [(1, 2), (2, 1)])
def test_order_of_errors_holds_over_both(send, rooms, first, second):
    book(send, 0, 60, people=5)
    book(send, 600, 660, room="red", person="bob")
    send("set_hours", open=480, close=1080)
    assert swap(send, first, second) == refused("too_small")


def test_new_places_must_keep_the_gap_to_each_other(send, rooms):
    book(send, 0, 60)
    book(send, 60, 120)
    send("set_gap", room="blue", minutes=10)
    before = state(send)
    assert swap(send) == refused("taken")
    assert state(send) == before


def test_new_place_must_keep_the_gap_to_others(send, rooms):
    book(send, 0, 60)
    book(send, 70, 130, person="bob")
    book(send, 600, 660, room="red", person="cid")
    send("set_gap", room="blue", minutes=20)
    assert swap(send, 1, 3) == refused("taken")


def test_quota_counts_both_new_places_together(send, rooms):
    book(send, 0, 60)
    book(send, 600, 720, room="red")
    send("set_quota", person="ann", minutes=180)
    assert swap(send) == {"ok": True, "minutes": 180}


def test_quota_follows_the_week(send, rooms):
    week = 7 * 1440
    book(send, 0, 60)
    book(send, week, week + 120, person="bob")
    book(send, week + 200, week + 260)
    send("set_quota", person="ann", minutes=120)
    assert swap(send) == refused("over_quota")


def test_series_stays_with_its_booking(send, rooms):
    send("book_series", room="blue", start=0, end=60, person="ann", every=1,
         times=2)
    book(send, 600, 660, room="red", person="bob")
    swap(send, 1, 3)
    assert send("cancel_series", series=1) == {"ok": True, "cancelled": 2}
    assert state(send) == ([entry(3, 0, 60, "bob")], [])


def test_swap_lets_a_waiting_request_in_by_freeing_quota(send, rooms):
    week = 7 * 1440
    book(send, 0, 120)
    book(send, week, week + 60, person="bob")
    book(send, 600, 660, room="red", person="bob")
    send("book", room="red", start=600, end=660, person="ann", wait=True)
    send("set_quota", person="ann", minutes=150)
    send("cancel", booking=3)  # ann would now be over quota, so keeps waiting
    assert listed(send, "red") == []
    swap(send)
    assert listed(send, "red") == [entry(4, 600, 660, "ann")]
