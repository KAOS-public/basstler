import pytest

from test_rooms import refused

DAY = 1440


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=8)


def book(send, start, end, room="blue", people=1):
    return send("book", room=room, start=start, end=end, person="ann",
                people=people)


def free(send, **fields):
    answer = send("free", **{"room": "blue", **fields})
    assert answer["ok"], answer
    return [(span["start"], span["end"]) for span in answer["free"]]


def test_answer_shape(send, blue):
    send("set_hours", open=480, close=540)
    assert send("free", room="blue", day=0) == {
        "ok": True, "free": [{"start": 480, "end": 540}]}


def test_empty_room_is_free_all_day(send, blue):
    assert free(send, day=0) == [(0, DAY)]
    assert free(send, day=2) == [(2 * DAY, 3 * DAY)]


def test_day_left_out_is_the_present_one(send, blue):
    assert free(send) == [(0, DAY)]


def test_bookings_cut_the_opening_hours_earliest_first(send, blue):
    send("set_hours", open=480, close=1080)
    book(send, 900, 960)
    book(send, 600, 660)
    book(send, 660, 720)
    assert free(send) == [(480, 600), (720, 900), (960, 1080)]


def test_fully_booked_day(send, blue):
    book(send, 0, DAY)
    assert free(send) == []


def test_gap_is_left_around_bookings(send, blue):
    book(send, 600, 660)
    book(send, 690, 720)
    send("set_gap", room="blue", minutes=15)
    assert free(send) == [(0, 585), (735, DAY)]


def test_gap_reaches_over_midnight(send, blue):
    book(send, DAY - 60, DAY)
    book(send, 2 * DAY, 2 * DAY + 60)
    send("set_gap", room="blue", minutes=15)
    assert free(send, day=1) == [(DAY + 15, 2 * DAY - 15)]


def test_bookings_outside_changed_hours(send, blue):
    book(send, 0, 60)
    book(send, 450, 500)
    book(send, 1200, 1260)
    send("set_hours", open=480, close=1080)
    assert free(send) == [(500, 1080)]


def test_other_rooms_do_not_count(send, blue):
    send("add_room", room="red", seats=8)
    book(send, 0, 60, room="red")
    assert free(send) == [(0, DAY)]


def test_people_and_seats_do_not_matter(send, blue):
    book(send, 0, 60, people=8)
    assert free(send, people=99) == [(60, DAY)]


def test_first_shortens_the_list(send, blue):
    book(send, 600, 660)
    assert free(send, first=1) == [(0, 600)]


@pytest.mark.parametrize("fields", [{"day": -1}, {"day": 1.0}, {"day": True},
                                    {"day": None}, {"first": 0}])
def test_bad_value_comes_before_unknown_room(send, fields):
    assert send("free", room="none", **fields) == refused("bad_value")


def test_unknown_room(send):
    assert send("free", room="none", day=0) == refused("unknown_room")


@pytest.mark.parametrize("gap", [0, 1, 7])
def test_free_agrees_with_book(send, blue, gap):
    """Every short and every longest span is accepted exactly if it is free."""
    for start, end in [(DAY - 9, DAY), (DAY + 20, DAY + 30),
                       (DAY + 33, DAY + 40)]:
        book(send, start, end)
    send("set_gap", room="blue", minutes=gap)
    send("set_hours", open=0, close=60)
    spans = free(send, day=1)
    short = [(minute, minute + 1) for minute in range(DAY, DAY + 61)]
    for start, end in short + spans:
        fits = any(low <= start and end <= high for low, high in spans)
        answer = book(send, start, end)
        assert answer["ok"] is fits
        if fits:
            send("cancel", booking=answer["booking"])
