import pytest

DAY = 1440


def refused(code):
    return {"ok": False, "error": code}


def free(*times):
    return {"ok": True, "free": [{"start": s, "end": e} for s, e in times]}


def book(ask, start, end, room="blue", **fields):
    return ask(
        "book", room=room, start=start, end=end, person="ann", **fields
    )


def test_an_empty_room_is_free_all_day(blue):
    assert blue("free", room="blue", day=0) == free((0, DAY))
    assert blue("free", room="blue", day=2.0) == free((2 * DAY, 3 * DAY))


def test_day_can_be_left_out(blue):
    book(blue, 0, 60)
    assert blue("free", room="blue") == free((60, DAY))


def test_bookings_and_hours_limit_the_free_times(blue):
    blue("set_hours", open=480, close=1080)
    book(blue, 600, 660)
    book(blue, 540, 600)
    book(blue, DAY + 480, DAY + 1080)
    assert blue("free", room="blue", day=0) == free((480, 540), (660, 1080))
    assert blue("free", room="blue", day=1) == free()
    assert blue("free", room="blue", day=2) == free(
        (2 * DAY + 480, 2 * DAY + 1080)
    )


def test_gap_is_left_on_both_sides(blue):
    book(blue, 600, 660)
    blue("set_gap", room="blue", minutes=15)
    assert blue("free", room="blue", day=0) == free((0, 585), (675, DAY))


def test_gap_reaches_into_other_days(blue):
    book(blue, DAY - 60, DAY)
    blue("set_gap", room="blue", minutes=30)
    assert blue("free", room="blue", day=1) == free((DAY + 30, 2 * DAY))
    blue("set_gap", room="blue", minutes=DAY + 30)
    assert blue("free", room="blue", day=1) == free()


def test_bookings_from_before_new_rules(blue):
    book(blue, 0, 60)
    book(blue, 500, 700)
    book(blue, 710, 720)
    book(blue, 1200, 1300)
    blue("set_hours", open=480, close=1080)
    blue("set_gap", room="blue", minutes=30)
    assert blue("free", room="blue", day=0) == free((750, 1080))


def test_other_rooms_and_seats_do_not_matter(blue):
    blue("add_room", room="red", seats=1)
    book(blue, 0, 60)
    assert blue("free", room="red", day=0) == free((0, DAY))


def test_cancel_and_move_change_the_free_times(blue):
    book(blue, 0, 60)
    blue("move", booking=1, room="blue", start=60, end=120)
    assert blue("free", room="blue") == free((0, 60), (120, DAY))
    blue("cancel", booking=1)
    assert blue("free", room="blue") == free((0, DAY))


def test_exactly_the_free_times_can_be_booked(blue):
    blue("set_hours", open=10, close=40)
    book(blue, 20, 25)
    blue("set_gap", room="blue", minutes=3)
    assert blue("free", room="blue") == free((10, 17), (28, 40))
    for start, end in [(9, 17), (10, 18), (27, 40), (28, 41)]:
        assert not book(blue, start, end)["ok"]
    assert book(blue, 10, 17)["ok"]
    assert book(blue, 28, 40)["ok"]


def test_first_limits_the_list(blue):
    book(blue, 60, 120)
    assert blue("free", room="blue", first=1) == free((0, 60))


@pytest.mark.parametrize("day", [-1, 0.5, "0", None, True])
def test_bad_day(ask, day):
    assert ask("free", room="none", day=day) == refused("bad_value")


def test_unknown_room(ask):
    assert ask("free", room="blue", day=0) == refused("unknown_room")
