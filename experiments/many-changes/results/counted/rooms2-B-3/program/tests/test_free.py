import pytest

from test_rooms import OK, refused

DAY = 1440


def book(run, start, end, room="blue"):
    return run("book", room=room, start=start, end=end, person="ann")


def free(run, room="blue", **fields):
    return run("free", room=room, **fields)


def spans(*pairs):
    return {**OK, "free": [{"start": s, "end": e} for s, e in pairs]}


@pytest.fixture
def office(blue):
    """`blue`, open from 480 to 1080."""
    blue("set_hours", open=480, close=1080)
    return blue


def test_an_empty_room_is_free_during_the_opening_hours(office):
    assert free(office, day=0) == spans((480, 1080))
    assert free(office, day=2) == spans((2 * DAY + 480, 2 * DAY + 1080))


def test_bookings_split_the_free_time(office):
    book(office, 700, 800)
    book(office, 540, 600)
    assert free(office, day=0) == spans((480, 540), (600, 700), (800, 1080))


def test_bookings_that_touch_or_fill_the_day_leave_nothing_between(office):
    book(office, 480, 600)
    book(office, 600, 1080)
    assert free(office) == spans()


def test_the_gap_is_not_free(office):
    book(office, 540, 600)
    book(office, 630, 700)
    office("set_gap", room="blue", minutes=20)
    assert free(office) == spans((480, 520), (720, 1080))


def test_the_gap_reaches_into_the_neighbour_days(blue):
    book(blue, DAY - 10, DAY)
    book(blue, 2 * DAY, 2 * DAY + 10)
    blue("set_gap", room="blue", minutes=30)
    assert free(blue, day=1) == spans((DAY + 30, 2 * DAY - 30))


def test_bookings_outside_the_hours_count_only_with_their_gap(blue):
    book(blue, 400, 470)
    blue("set_hours", open=480, close=1080)
    blue("set_gap", room="blue", minutes=30)
    assert free(blue) == spans((500, 1080))


def test_other_rooms_and_cancelled_bookings_do_not_block(office):
    office("add_room", room="red", seats=1)
    book(office, 540, 600, room="red")
    book(office, 540, 600)
    office("cancel", booking=2)
    assert free(office) == spans((480, 1080))


def test_people_do_not_matter(office):
    assert free(office, people=100) == spans((480, 1080))


def test_day_left_out_is_today_and_whole_floats_count(office):
    assert free(office) == spans((480, 1080))
    assert repr(free(office, day=1.0)["free"][0]["start"]) == str(DAY + 480)


@pytest.mark.parametrize("day", [-1, 1.5, "0", None, float("inf")])
def test_bad_day_comes_before_unknown_room(run, day):
    assert free(run, day=day) == refused("bad_value")


def test_the_room_must_exist_as_given(blue):
    assert free(blue, room=" blue ") == refused("unknown_room")


def test_first_cuts_the_list(office):
    book(office, 540, 600)
    assert free(office, first=1) == spans((480, 540))
    assert free(office, first=0) == refused("bad_value")


@pytest.mark.parametrize("gap", [0, 1, 3])
def test_free_agrees_with_what_book_accepts(blue, gap):
    book(blue, 5, 8)
    book(blue, 14, 15)
    book(blue, 22, 25)
    blue("set_hours", open=2, close=24)
    blue("set_gap", room="blue", minutes=gap)
    stretches = free(blue)["free"]
    for start in range(27):
        for end in range(start + 1, 28):
            inside = any(s["start"] <= start and end <= s["end"]
                         for s in stretches)
            answer = book(blue, start, end)
            assert answer["ok"] == inside, (start, end)
            if answer["ok"]:
                blue("cancel", booking=answer["booking"])
