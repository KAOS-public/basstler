import pytest

from test_rooms import OK, refused

DAY = 1440


@pytest.fixture
def two(blue):
    """Booking 1 of ann in `blue` (8 seats), booking 2 of bob in `red` (4)."""
    blue("add_room", room="red", seats=4)
    book(blue, 600, 660, people=2)
    book(blue, 700, 730, room="red", person="bob")
    return blue


def book(run, start, end, room="blue", person="ann", **fields):
    return run("book", room=room, start=start, end=end, person=person,
               **fields)


def swap(run, first=1, second=2):
    return run("swap", first=first, second=second)


def places(run, room):
    return [(b["booking"], b["start"], b["end"], b["person"], b["people"])
            for b in run("bookings", room=room)["bookings"]]


def test_swap_exchanges_rooms_and_times(two):
    assert swap(two) == {**OK, "minutes": 90}
    assert places(two, "blue") == [(2, 600, 660, "bob", 1)]
    assert places(two, "red") == [(1, 700, 730, "ann", 2)]
    assert book(two, 0, 10)["booking"] == 3


def test_minutes_count_one_person_once(two):
    book(two, 0, 10)
    assert swap(two, 1, 3) == {**OK, "minutes": 70}


def test_messages_in_order_of_the_numbers(two):
    book(two, 0, 10)
    swap(two, 3, 1)
    sent = two("messages", person="ann")["messages"][-2:]
    assert [(m["kind"], m["booking"], m["start"]) for m in sent] == [
        ("moved", 1, 0), ("moved", 3, 600)]


@pytest.mark.parametrize("first,second,error", [
    (1, 1, "bad_value"),
    (1, 1.0, "bad_value"),
    (9, 9, "bad_value"),
    (1, 9, "unknown_booking"),
    (9, 1, "unknown_booking"),
    ("1", "1", "unknown_booking"),
    (None, None, "unknown_booking"),
    ([1], [1], "unknown_booking"),
])
def test_bad_numbers(two, first, second, error):
    assert swap(two, first, second) == refused(error)


def assert_refused_unchanged(run, error, first=1, second=2):
    before = places(run, "blue"), places(run, "red")
    assert swap(run, first, second) == refused(error)
    assert (places(run, "blue"), places(run, "red")) == before


def test_too_many_people_for_the_other_room(two):
    book(two, 800, 900, people=5)
    assert_refused_unchanged(two, "too_small", 2, 3)


def test_outside_hours(two):
    two("set_hours", open=600, close=700)
    assert_refused_unchanged(two, "outside_hours")


def test_error_order_counts_over_both_places(two):
    book(two, 800, 900, people=5)
    two("set_hours", open=850, close=900)
    assert_refused_unchanged(two, "too_small", 2, 3)
    assert_refused_unchanged(two, "too_small", 3, 2)


def test_old_places_are_no_obstacle_for_the_gap(two):
    two("set_gap", room="blue", minutes=100)
    assert swap(two)["ok"]


def test_gap_to_a_third_booking(two):
    book(two, 670, 680)
    two("set_gap", room="blue", minutes=11)
    assert_refused_unchanged(two, "taken")


def test_gap_between_the_two_new_places(two):
    book(two, 660, 690)
    two("set_gap", room="blue", minutes=1)
    assert_refused_unchanged(two, "taken", 1, 3)


def test_quota_counts_both_new_places_only(two):
    book(two, 800, 890, room="red")
    two("set_quota", person="ann", minutes=150)
    assert swap(two, 1, 3)["ok"]
    two("set_quota", person="ann", minutes=149)
    assert_refused_unchanged(two, "over_quota", 1, 3)


def test_quota_of_the_week_of_the_new_time(two):
    book(two, 7 * DAY, 7 * DAY + 90, person="bob")
    two("set_quota", person="ann", minutes=89)
    assert_refused_unchanged(two, "over_quota", 1, 3)
    two("set_quota", person="ann", minutes=90)
    assert swap(two, 1, 3)["ok"]


def test_series_stays(two):
    two("book_series", room="blue", start=0, end=10, person="cy",
        every=1, times=2)
    swap(two, 2, 3)
    assert two("cancel_series", series=1)["cancelled"] == 2
    assert places(two, "red") == []


def test_waiting_is_tried_after_a_swap(two):
    # A swap leaves the rooms as full as before, but can free a quota.
    two("set_quota", person="cy", minutes=150)
    book(two, 800, 890, room="red", person="cy")
    book(two, 900, 910, person="dee")
    assert book(two, 900, 960, person="cy", wait=True)["waiting"] == 1
    two("set_quota", person="cy", minutes=100)
    two("cancel", booking=4)
    assert two("waiting", room="blue")["waiting"] != []
    assert swap(two, 2, 3)["ok"]
    assert two("waiting", room="blue")["waiting"] == []
