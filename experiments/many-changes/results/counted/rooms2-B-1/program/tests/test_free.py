import pytest

from conftest import refused

DAY = 1440


def stretches(*pairs):
    return {"ok": True, "free": [{"start": s, "end": e} for s, e in pairs]}


def book(send, start, end, room="blue"):
    return send("book", room=room, start=start, end=end, person="a")


def test_empty_room_is_free_within_the_hours(blue):
    assert blue("free", room="blue", day=0) == stretches((0, DAY))
    blue("set_hours", open=480, close=540)
    assert blue("free", room="blue", day=0) == stretches((480, 540))
    assert blue("free", room="blue", day=2) == stretches((3360, 3420))


def test_day_left_out_is_today(blue):
    assert blue("free", room="blue") == blue("free", room="blue", day=0)


def test_bookings_split_the_day_until_cancelled(blue):
    blue("set_hours", open=100, close=200)
    book(blue, 150, 160)
    book(blue, 100, 110)
    assert blue("free", room="blue") == stretches((110, 150), (160, 200))
    blue("cancel", booking=1)
    assert blue("free", room="blue") == stretches((110, 200))


def test_gap_surrounds_bookings_but_not_the_hours(blue):
    blue("set_hours", open=100, close=200)
    book(blue, 130, 140)
    blue("set_gap", room="blue", minutes=10)
    assert blue("free", room="blue") == stretches((100, 120), (150, 200))
    blue("set_gap", room="blue", minutes=30)
    assert blue("free", room="blue") == stretches((170, 200))


def test_gap_reaches_over_midnight(blue):
    book(blue, DAY - 10, DAY)
    book(blue, 2 * DAY, 2 * DAY + 10)
    blue("set_gap", room="blue", minutes=5)
    assert blue("free", room="blue", day=1) == stretches((DAY + 5, 2 * DAY - 5))


def test_booking_outside_the_hours_blocks_through_the_gap(blue):
    book(blue, 80, 95)
    blue("set_hours", open=100, close=200)
    blue("set_gap", room="blue", minutes=10)
    assert blue("free", room="blue") == stretches((105, 200))


def test_nothing_free(blue):
    book(blue, 0, DAY)
    assert blue("free", room="blue") == stretches()


def test_other_rooms_and_people_do_not_count(blue):
    blue("add_room", room="red", seats=1)
    book(blue, 0, 10, room="red")
    answer = blue("free", room="blue", people=99, person="a")
    assert answer == stretches((0, DAY))


def test_first(blue):
    book(blue, 10, 20)
    assert blue("free", room="blue", first=1) == stretches((0, 10))
    assert blue("free", room="blue", first=0) == refused("bad_value")


@pytest.mark.parametrize("day", [-1, 0.5, "0", None])
def test_bad_day_comes_before_unknown_room(send, day):
    assert send("free", room="no", day=day) == refused("bad_value")


def test_whole_day_number_and_unknown_room(blue):
    assert repr(blue("free", room="blue", day=1.0)["free"][0]["start"]) == "1440"
    assert blue("free", room=" blue") == refused("unknown_room")


@pytest.mark.parametrize("gap", [0, 1, 3])
def test_free_agrees_with_book(blue, gap):
    """Every time inside a stretch can be booked, every other one cannot."""
    for start, end in [(2, 4), (10, 13), (13, 14), (20, 22)]:
        book(blue, start, end)
    blue("set_hours", open=3, close=25)
    blue("set_gap", room="blue", minutes=gap)
    free = blue("free", room="blue")["free"]
    for start in range(28):
        for end in range(start + 1, 29):
            inside = any(f["start"] <= start and end <= f["end"] for f in free)
            answer = book(blue, start, end)
            assert answer["ok"] == inside, (start, end)
            if answer["ok"]:
                blue("cancel", booking=answer["booking"])
