import pytest

WEEK = 7 * 24 * 60


def book(ask, room, start, end, **fields):
    return ask(
        "book", room=room, start=start, end=end, person="ann", **fields
    )


def usage(ask, **fields):
    reply = ask("usage", **fields)
    assert reply["ok"]
    return [(r["room"], r["minutes"]) for r in reply["rooms"]]


@pytest.fixture
def hall(blue):
    """The rooms blue and red, joined as hall."""
    blue("add_room", room="red", seats=4)
    blue("join", room="hall", parts=["blue", "red"])
    return blue


def test_answer_has_this_shape(blue):
    book(blue, "blue", 600, 720)
    assert blue("usage", week=0) == {
        "ok": True, "rooms": [{"room": "blue", "minutes": 120}],
    }


def test_no_rooms(ask):
    assert usage(ask, week=0) == []


def test_every_room_in_the_order_of_rooms(hall):
    assert usage(hall, week=0) == [("hall", 0), ("blue", 0), ("red", 0)]


def test_joined_booking_counts_for_parts_but_not_the_other_way(hall):
    book(hall, "hall", 0, 60)
    book(hall, "blue", 100, 130)
    assert usage(hall, week=0) == [("hall", 60), ("blue", 90), ("red", 60)]


def test_only_bookings_of_the_week_count(blue):
    book(blue, "blue", WEEK - 60, WEEK)
    book(blue, "blue", WEEK, WEEK + 30)
    assert usage(blue, week=0) == [("blue", 60)]
    assert usage(blue, week=1) == [("blue", 30)]
    assert usage(blue, week=2) == [("blue", 0)]


def test_week_left_out_is_the_present_one(blue):
    book(blue, "blue", WEEK, WEEK + 30)
    assert usage(blue) == [("blue", 0)]
    blue("now", time=WEEK + 100)
    assert usage(blue) == [("blue", 30)]


def test_cancelled_waiting_and_blocked_times_do_not_count(blue):
    book(blue, "blue", 0, 60)
    book(blue, "blue", 0, 60, wait=True)
    blue("block", room="blue", start=100, end=200)
    assert usage(blue, week=0) == [("blue", 60)]
    blue("cancel_waiting", waiting=1)
    blue("cancel", booking=1)
    assert usage(blue, week=0) == [("blue", 0)]


def test_first_cuts_the_list(hall):
    assert usage(hall, week=0, first=2) == [("hall", 0), ("blue", 0)]


@pytest.mark.parametrize("week", [-1, 0.5, "0", None, True])
def test_bad_week(blue, week):
    assert blue("usage", week=week) == {"ok": False, "error": "bad_value"}
