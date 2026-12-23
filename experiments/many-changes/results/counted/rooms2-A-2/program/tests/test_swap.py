import pytest

DAY = 1440
WEEK = 7 * DAY


def refused(code):
    return {"ok": False, "error": code}


def book(ask, start, end, room="blue", person="ann", **fields):
    return ask(
        "book", room=room, start=start, end=end, person=person, **fields
    )


def swap(ask, first=1, second=2):
    return ask("swap", first=first, second=second)


def listed(ask, room):
    return ask("bookings", room=room)["bookings"]


def state(ask):
    return listed(ask, "blue"), listed(ask, "red")


def entry(booking, start, end, person, people=1):
    return {
        "booking": booking, "start": start, "end": end,
        "person": person, "people": people,
    }


@pytest.fixture
def pair(blue):
    """Booking 1 of ann is in "blue" (8 seats), 2 of bob in "red" (4)."""
    blue("add_room", room="red", seats=4)
    book(blue, 540, 600, people=3)
    book(blue, 700, 820, room="red", person="bob")
    return blue


def test_rooms_and_times_are_exchanged(pair):
    assert swap(pair) == {"ok": True, "minutes": 180}
    assert state(pair) == (
        [entry(2, 540, 600, "bob")],
        [entry(1, 700, 820, "ann", 3)],
    )


def test_minutes_count_all_bookings_of_both_persons(pair):
    book(pair, 0, 10)
    book(pair, 20, 40, person="bob")
    book(pair, 50, 90, person="cat")
    assert swap(pair)["minutes"] == 210


def test_each_person_gets_a_message_of_a_move(pair):
    swap(pair, 2, 1)
    for person, booking, room in [("ann", 1, "red"), ("bob", 2, "blue")]:
        last = pair("messages", person=person)["messages"][-1]
        assert (last["kind"], last["booking"], last["room"]) == (
            "moved", booking, room,
        )


@pytest.mark.parametrize("first, second", [
    (1, 1), (1, 1.0), (9, 9),
])
def test_the_same_booking_twice(pair, first, second):
    assert swap(pair, first, second) == refused("bad_value")


@pytest.mark.parametrize("first, second", [
    (1, 9), (9, 1), (True, 1), (1, "1"), (None, 1), ([1], 2),
])
def test_unknown_booking(pair, first, second):
    old = state(pair)
    assert swap(pair, first, second) == refused("unknown_booking")
    assert state(pair) == old


def test_old_places_of_both_are_no_obstacle(blue):
    blue("set_gap", room="blue", minutes=10)
    book(blue, 0, 60)
    book(blue, 70, 100, person="bob")
    assert swap(blue)["ok"]
    assert listed(blue, "blue") == [
        entry(2, 0, 60, "bob"), entry(1, 70, 100, "ann"),
    ]


def test_new_places_keep_the_gap_to_each_other(blue):
    book(blue, 0, 60)
    book(blue, 60, 100, person="bob")
    blue("set_gap", room="blue", minutes=10)
    old = listed(blue, "blue")
    assert swap(blue) == refused("taken")
    assert listed(blue, "blue") == old


def test_gap_to_a_third_booking_holds(pair):
    book(pair, 610, 650)
    pair("set_gap", room="blue", minutes=20)
    old = state(pair)
    assert swap(pair) == refused("taken")
    assert state(pair) == old
    pair("set_gap", room="blue", minutes=10)
    assert swap(pair)["ok"]


@pytest.mark.parametrize("first, second", [(1, 2), (2, 1)])
def test_people_must_fit_the_new_room(pair, first, second):
    book(pair, 0, 60, person="cat", people=8)
    old = state(pair)
    assert swap(pair, 3, 2) == refused("too_small")
    assert state(pair) == old
    assert swap(pair, first, second)["ok"]


def test_hours_of_now_hold(pair):
    pair("set_hours", open=600, close=900)
    old = state(pair)
    assert swap(pair) == refused("outside_hours")
    assert state(pair) == old


@pytest.mark.parametrize("person", ["ann", "bob"])
def test_quota_holds_for_both(pair, person):
    pair("set_quota", person=person, minutes=30)
    old = state(pair)
    assert swap(pair) == refused("over_quota")
    assert state(pair) == old


def test_quota_does_not_count_the_old_times(pair):
    pair("set_quota", person="ann", minutes=120)
    pair("set_quota", person="bob", minutes=60)
    assert swap(pair)["ok"]


def test_quota_counts_both_new_places_of_one_person(blue):
    book(blue, 0, 60)
    book(blue, 100, 160)
    blue("set_quota", person="ann", minutes=119)
    assert swap(blue) == refused("over_quota")
    blue("set_quota", person="ann", minutes=120)
    assert swap(blue)["ok"]


@pytest.mark.parametrize("first, second", [(3, 2), (2, 3)])
def test_first_error_of_either_booking_wins(pair, first, second):
    # Booking 2 would be over quota, booking 3 is too big for "red".
    book(pair, 0, 60, people=5)
    pair("set_quota", person="bob", minutes=0)
    assert swap(pair, first, second) == refused("too_small")
