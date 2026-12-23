import json
import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"
OK = {"ok": True}


@pytest.fixture
def send():
    """Sends a command to a running program and returns its answer."""
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:

        def send_command(do, **fields):
            process.stdin.write(json.dumps({"do": do, **fields}) + "\n")
            process.stdin.flush()
            return json.loads(process.stdout.readline())

        yield send_command
        process.stdin.close()


@pytest.fixture
def blue(send):
    assert send("add_room", room="blue", seats=8) == OK
    return send


def refused(code):
    return {"ok": False, "error": code}


def book(send, start, end, room="blue", person="ann", **fields):
    return send(
        "book", room=room, start=start, end=end, person=person, **fields
    )


def booked(number):
    return {"ok": True, "booking": number}


def test_room_name_in_use(blue):
    assert blue("add_room", room="blue", seats=8) == refused("exists")


def test_bookings_are_numbered_and_sorted_by_start(blue):
    assert book(blue, 600, 660, person="bob") == booked(1)
    assert book(blue, 540, 600) == booked(2)
    assert blue("bookings", room="blue") == {
        "ok": True,
        "bookings": [
            {
                "booking": 2,
                "start": 540,
                "end": 600,
                "person": "ann",
                "people": 1,
            },
            {
                "booking": 1,
                "start": 600,
                "end": 660,
                "person": "bob",
                "people": 1,
            },
        ],
    }


@pytest.mark.parametrize(
    "start, end", [(540, 600), (500, 541), (599, 700), (550, 560), (500, 700)]
)
def test_overlap_is_taken(blue, start, end):
    book(blue, 540, 600)
    assert book(blue, start, end) == refused("taken")


def test_refused_booking_uses_no_number(blue):
    book(blue, 0, 10)
    book(blue, 0, 10)
    assert book(blue, 10, 20) == booked(2)


def test_rooms_are_independent(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 540, 600)
    assert book(blue, 540, 600, room="red") == booked(2)


def test_cancel_frees_the_time_and_keeps_numbers_unique(blue):
    book(blue, 540, 600)
    assert blue("cancel", booking=1) == OK
    assert blue("bookings", room="blue") == {"ok": True, "bookings": []}
    assert blue("cancel", booking=1) == refused("unknown_booking")
    assert book(blue, 540, 600) == booked(2)


@pytest.mark.parametrize("number", [7, "1", [1], None, True, 1.0])
def test_unknown_booking(blue, number):
    book(blue, 540, 600)
    assert blue("cancel", booking=number) == refused("unknown_booking")


@pytest.mark.parametrize(
    "start, end",
    [
        (-1, 10),
        (10, 10),
        (10, 5),
        (1.5, 10),
        (0, 10.5),
        ("0", 10),
        (0, None),
        (False, 10),
        (0, True),
    ],
)
def test_bad_times(blue, start, end):
    assert book(blue, start, end) == refused("bad_value")


def test_bad_value_comes_before_unknown_room(send):
    assert book(send, 10, 5) == refused("bad_value")


@pytest.mark.parametrize("do", ["book", "bookings"])
def test_unknown_room(send, do):
    answer = send(do, room="blue", start=0, end=10, person="ann")
    assert answer == refused("unknown_room")


@pytest.mark.parametrize("do", ["fly", "", None, ["book"]])
def test_unknown_command(send, do):
    assert send(do) == refused("unknown_command")


NOT_A_COUNT = [0, -1, 1.5, 8.0, "8", None, True, [8]]


@pytest.mark.parametrize("seats", NOT_A_COUNT)
def test_bad_seats(send, seats):
    assert send("add_room", room="blue", seats=seats) == refused("bad_value")
    assert send("rooms") == {"ok": True, "rooms": []}


def test_seats_are_required(send):
    assert send("add_room", room="blue") == refused("bad_value")


def test_bad_seats_come_before_exists(blue):
    assert blue("add_room", room="blue", seats=0) == refused("bad_value")


def test_rooms_are_sorted_by_seats_then_name(send):
    for room, seats in [("red", 8), ("big", 20), ("blue", 8), ("tiny", 1)]:
        send("add_room", room=room, seats=seats)
    assert send("rooms") == {
        "ok": True,
        "rooms": [
            {"room": "tiny", "seats": 1},
            {"room": "blue", "seats": 8},
            {"room": "red", "seats": 8},
            {"room": "big", "seats": 20},
        ],
    }


def test_people_are_listed(blue):
    assert book(blue, 0, 10, people=8) == booked(1)
    assert blue("bookings", room="blue")["bookings"][0]["people"] == 8


@pytest.mark.parametrize("people", NOT_A_COUNT)
def test_bad_people(blue, people):
    assert book(blue, 0, 10, people=people) == refused("bad_value")


def test_bad_people_come_before_unknown_room(send):
    assert book(send, 0, 10, people=0) == refused("bad_value")


def test_too_many_people_use_no_number(blue):
    assert book(blue, 0, 10, people=9) == refused("too_small")
    assert book(blue, 0, 10) == booked(1)


def test_too_small_comes_before_taken(blue):
    book(blue, 0, 10)
    assert book(blue, 0, 10, people=9) == refused("too_small")


DAY = 1440


def set_hours(send, opening, closing):
    return send("set_hours", open=opening, close=closing)


@pytest.mark.parametrize(
    "start, end",
    [(0, DAY), (DAY - 10, DAY), (DAY, 2 * DAY), (5 * DAY + 60, 5 * DAY + 90)],
)
def test_at_the_start_every_whole_day_is_open(blue, start, end):
    assert book(blue, start, end) == booked(1)


@pytest.mark.parametrize(
    "start, end", [(DAY - 10, DAY + 1), (0, DAY + 1), (100, 2 * DAY + 200)]
)
def test_booking_over_two_days_is_outside_hours(blue, start, end):
    assert book(blue, start, end) == refused("outside_hours")


@pytest.mark.parametrize("day", [0, 3 * DAY])
@pytest.mark.parametrize("start, end", [(480, 1080), (480, 481), (1079, 1080)])
def test_booking_within_hours(blue, day, start, end):
    assert set_hours(blue, 480, 1080) == OK
    assert book(blue, day + start, day + end) == booked(1)


@pytest.mark.parametrize("day", [0, 3 * DAY])
@pytest.mark.parametrize(
    "start, end",
    [(479, 500), (1000, 1081), (0, 60), (1100, 1200), (1000, DAY + 500)],
)
def test_booking_outside_hours_uses_no_number(blue, day, start, end):
    set_hours(blue, 480, 1080)
    assert book(blue, day + start, day + end) == refused("outside_hours")
    assert book(blue, 480, 540) == booked(1)


def test_hours_can_be_widened_again(blue):
    set_hours(blue, 480, 1080)
    assert set_hours(blue, 0, DAY) == OK
    assert book(blue, 0, DAY) == booked(1)


@pytest.mark.parametrize(
    "opening, closing",
    [
        (-1, 100),
        (100, 100),
        (100, 99),
        (0, DAY + 1),
        (DAY, DAY + 1),
        (1.5, 100),
        (0, 100.0),
        ("0", 100),
        (None, 100),
        (0, None),
        (False, 100),
        (0, True),
    ],
)
def test_bad_hours_change_nothing(blue, opening, closing):
    set_hours(blue, 480, 1080)
    assert set_hours(blue, opening, closing) == refused("bad_value")
    assert book(blue, 479, 500) == refused("outside_hours")
    assert book(blue, 480, 1080) == booked(1)


@pytest.mark.parametrize("fields", [{}, {"open": 0}, {"close": 100}])
def test_hours_are_required(send, fields):
    assert send("set_hours", **fields) == refused("bad_value")


def test_existing_bookings_stay_when_hours_change(blue):
    book(blue, 0, 60)
    before = blue("bookings", room="blue")
    set_hours(blue, 480, 1080)
    assert blue("bookings", room="blue") == before
    assert blue("cancel", booking=1) == OK


def test_too_small_comes_before_outside_hours(blue):
    set_hours(blue, 480, 1080)
    assert book(blue, 0, 10, people=9) == refused("too_small")


def test_outside_hours_comes_before_taken(blue):
    book(blue, 0, 60)
    set_hours(blue, 480, 1080)
    assert book(blue, 0, 60) == refused("outside_hours")


def move(send, start, end, room="blue", booking=1):
    return send("move", booking=booking, room=room, start=start, end=end)


def listed(send, room="blue"):
    return send("bookings", room=room)["bookings"]


def test_move_to_another_room_keeps_number_person_and_people(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 540, 600, person="bob", people=3)
    assert move(blue, 600, 660, room="red") == OK
    assert listed(blue) == []
    assert listed(blue, "red") == [
        {
            "booking": 1,
            "start": 600,
            "end": 660,
            "person": "bob",
            "people": 3,
        }
    ]
    assert book(blue, 540, 600) == booked(2)


@pytest.mark.parametrize("start, end", [(540, 600), (570, 630), (500, 700)])
def test_own_old_time_is_no_obstacle(blue, start, end):
    book(blue, 540, 600)
    assert move(blue, start, end) == OK
    assert [(b["start"], b["end"]) for b in listed(blue)] == [(start, end)]


@pytest.mark.parametrize(
    "fields, code",
    [
        ({"start": 700, "end": 700}, "bad_value"),
        ({"start": "700"}, "bad_value"),
        ({"room": "green"}, "unknown_room"),
        ({"booking": 9}, "unknown_booking"),
        ({"booking": True}, "unknown_booking"),
        ({"room": "tiny"}, "too_small"),
        ({"start": 0, "end": 60}, "outside_hours"),
        ({"start": 1000, "end": DAY + 500}, "outside_hours"),
        ({"start": 630, "end": 690}, "taken"),
        # With several errors, the highest ranked one is answered.
        ({"end": 0, "room": "green"}, "bad_value"),
        ({"room": "green", "booking": 9}, "unknown_room"),
        ({"booking": 9, "start": 0, "end": 60}, "unknown_booking"),
        ({"room": "tiny", "start": 0, "end": 60}, "too_small"),
    ],
)
def test_refused_move_changes_nothing(blue, fields, code):
    blue("add_room", room="tiny", seats=1)
    set_hours(blue, 480, 1080)
    book(blue, 540, 600, people=2)
    book(blue, 660, 720)
    before = listed(blue), listed(blue, "tiny")
    command = {"booking": 1, "room": "blue", "start": 800, "end": 860}
    assert blue("move", **{**command, **fields}) == refused(code)
    assert (listed(blue), listed(blue, "tiny")) == before


def test_cancelled_booking_cannot_be_moved(blue):
    book(blue, 540, 600)
    blue("cancel", booking=1)
    assert move(blue, 600, 660) == refused("unknown_booking")


def set_gap(send, minutes, room="blue"):
    return send("set_gap", room=room, minutes=minutes)


@pytest.mark.parametrize(
    "start, end", [(500, 526), (500, 540), (600, 660), (614, 660), (550, 560)]
)
def test_booking_closer_than_the_gap_is_taken(blue, start, end):
    book(blue, 540, 600)
    assert set_gap(blue, 15) == OK
    assert book(blue, start, end) == refused("taken")
    assert book(blue, 700, 760) == booked(2)


@pytest.mark.parametrize("start, end", [(500, 525), (615, 660)])
def test_booking_may_leave_exactly_the_gap(blue, start, end):
    book(blue, 540, 600)
    set_gap(blue, 15)
    assert book(blue, start, end) == booked(2)


def test_gap_reaches_over_midnight(blue):
    set_gap(blue, 15)
    book(blue, DAY - 60, DAY)
    assert book(blue, DAY + 14, DAY + 60) == refused("taken")


def test_gap_is_only_for_its_room(blue):
    blue("add_room", room="red", seats=8)
    set_gap(blue, 15)
    book(blue, 540, 600, room="red")
    assert book(blue, 600, 660, room="red") == booked(2)


def test_gap_of_zero_removes_the_gap(blue):
    set_gap(blue, 15)
    book(blue, 540, 600)
    assert set_gap(blue, 0) == OK
    assert book(blue, 600, 660) == booked(2)


def test_existing_bookings_stay_when_the_gap_changes(blue):
    book(blue, 540, 600)
    book(blue, 600, 660)
    before = listed(blue)
    assert set_gap(blue, 15) == OK
    assert listed(blue) == before


def test_gap_is_not_needed_towards_opening_hours(blue):
    set_hours(blue, 480, 1080)
    set_gap(blue, 15)
    assert book(blue, 480, 1080) == booked(1)


def test_move_keeps_the_gap_of_the_target_room(blue):
    blue("add_room", room="red", seats=8)
    set_gap(blue, 15, room="red")
    book(blue, 540, 600)
    book(blue, 540, 600, room="red")
    assert move(blue, 600, 660, room="red") == refused("taken")
    assert move(blue, 615, 660, room="red") == OK


def test_own_old_time_needs_no_gap(blue):
    book(blue, 540, 600)
    set_gap(blue, 15)
    assert move(blue, 605, 665) == OK


@pytest.mark.parametrize("minutes", [-1, 1.5, 15.0, "15", None, True, [15]])
def test_bad_gap_changes_nothing(blue, minutes):
    set_gap(blue, 15)
    book(blue, 540, 600)
    assert set_gap(blue, minutes) == refused("bad_value")
    assert book(blue, 614, 660) == refused("taken")
    assert book(blue, 615, 660) == booked(2)


def test_minutes_are_required(blue):
    assert blue("set_gap", room="blue") == refused("bad_value")


def test_gap_for_unknown_room(send):
    assert set_gap(send, 15) == refused("unknown_room")
    assert set_gap(send, -1) == refused("bad_value")


def free(send, day=0, room="blue"):
    return send("free", room=room, day=day)


def free_times(*times):
    return {"ok": True, "free": [{"start": s, "end": e} for s, e in times]}


@pytest.mark.parametrize("day", [0, 3])
def test_empty_room_is_free_for_the_whole_day(blue, day):
    assert free(blue, day) == free_times((day * DAY, (day + 1) * DAY))


def test_free_times_lie_between_hours_and_bookings(blue):
    set_hours(blue, 480, 1080)
    book(blue, DAY + 660, DAY + 720)
    book(blue, DAY + 540, DAY + 600)
    book(blue, DAY + 600, DAY + 630)
    assert free(blue, day=1) == free_times(
        (DAY + 480, DAY + 540),
        (DAY + 630, DAY + 660),
        (DAY + 720, DAY + 1080),
    )
    assert free(blue, day=0) == free_times((480, 1080))


def test_free_times_keep_the_gap(blue):
    set_hours(blue, 480, 1080)
    set_gap(blue, 15)
    book(blue, 490, 540)
    book(blue, 570, 600)
    book(blue, 700, 760)
    assert free(blue) == free_times((615, 685), (775, 1080))


def test_free_times_keep_the_gap_over_midnight(blue):
    set_gap(blue, 15)
    book(blue, DAY - 60, DAY - 5)
    book(blue, 2 * DAY + 5, 2 * DAY + 60)
    assert free(blue, day=1) == free_times((DAY + 10, 2 * DAY - 10))


def test_full_day_has_no_free_times(blue):
    set_hours(blue, 480, 540)
    book(blue, 480, 540)
    assert free(blue) == free_times()


def test_bookings_outside_the_hours_and_in_other_rooms(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 0, 60)
    book(blue, 1200, 1260)
    book(blue, 600, 660, room="red")
    set_hours(blue, 480, 1080)
    assert free(blue) == free_times((480, 1080))


def test_cancelled_booking_is_free_again(blue):
    book(blue, 540, 600)
    blue("cancel", booking=1)
    assert free(blue) == free_times((0, DAY))


def test_exactly_the_free_times_can_be_booked(blue):
    set_hours(blue, 100, 160)
    book(blue, 100, 105)
    book(blue, 120, 130)
    book(blue, 134, 140)
    set_gap(blue, 3)
    stretches = free(blue)["free"]
    for minute in range(90, 170):
        is_free = any(s["start"] <= minute < s["end"] for s in stretches)
        answer = book(blue, minute, minute + 1)
        assert answer["ok"] == is_free, minute
        if answer["ok"]:
            blue("cancel", booking=answer["booking"])
    for stretch in stretches:
        answer = book(blue, stretch["start"], stretch["end"])
        assert answer["ok"]


@pytest.mark.parametrize("day", [-1, 1.5, 0.0, "0", None, True, [0]])
def test_bad_day(blue, day):
    assert free(blue, day) == refused("bad_value")


def test_day_is_required(blue):
    assert blue("free", room="blue") == refused("bad_value")


def test_free_for_unknown_room(send):
    assert free(send) == refused("unknown_room")
    assert free(send, day=-1) == refused("bad_value")


def messages(send, person="ann"):
    answer = send("messages", person=person)
    assert answer["ok"]
    return answer["messages"]


def message(kind, start, end, booking=1, room="blue"):
    return {
        "kind": kind,
        "booking": booking,
        "room": room,
        "start": start,
        "end": end,
    }


def test_person_nobody_heard_of_has_no_messages(send):
    assert send("messages", person="ann") == {"ok": True, "messages": []}


def test_booking_moving_and_cancelling_send_messages_oldest_first(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 540, 600)
    move(blue, 600, 660, room="red")
    blue("cancel", booking=1)
    assert messages(blue) == [
        message("booked", 540, 600),
        message("moved", 600, 660, room="red"),
        message("cancelled", 600, 660, room="red"),
    ]


def test_each_person_gets_only_their_own_messages(blue):
    book(blue, 0, 10)
    book(blue, 10, 20, person="bob")
    move(blue, 30, 40, booking=2)
    assert messages(blue) == [message("booked", 0, 10)]
    assert messages(blue, "bob") == [
        message("booked", 10, 20, booking=2),
        message("moved", 30, 40, booking=2),
    ]


def test_move_to_the_same_place_sends_a_message(blue):
    book(blue, 0, 10)
    assert move(blue, 0, 10) == OK
    assert messages(blue)[1:] == [message("moved", 0, 10)]


def test_refused_commands_send_no_messages(blue):
    book(blue, 0, 10)
    book(blue, 0, 10)
    book(blue, 20, 30)
    move(blue, 20, 30)
    blue("cancel", booking=9)
    assert messages(blue) == [
        message("booked", 0, 10),
        message("booked", 20, 30, booking=2),
    ]


@pytest.mark.parametrize("person", [["ann"], {"name": "ann"}, None, 7])
def test_any_person_that_can_book_gets_messages(blue, person):
    assert book(blue, 0, 10, person=person) == booked(1)
    assert messages(blue, person) == [message("booked", 0, 10)]


def book_series(send, start=540, end=600, every=7, times=3, **fields):
    command = {"room": "blue", "person": "ann", **fields}
    return send(
        "book_series",
        start=start,
        end=end,
        every=every,
        times=times,
        **command,
    )


def series_booked(series, *numbers):
    return {"ok": True, "series": series, "bookings": list(numbers)}


def cancel_series(send, series=1):
    return send("cancel_series", series=series)


def cancelled(count):
    return {"ok": True, "cancelled": count}


def test_series_books_the_same_time_every_few_days(blue):
    assert book_series(blue, people=2) == series_booked(1, 1, 2, 3)
    assert [(b["start"], b["end"], b["people"]) for b in listed(blue)] == [
        (540, 600, 2),
        (7 * DAY + 540, 7 * DAY + 600, 2),
        (14 * DAY + 540, 14 * DAY + 600, 2),
    ]
    assert messages(blue) == [
        message("booked", day * DAY + 540, day * DAY + 600, booking=number)
        for number, day in [(1, 0), (2, 7), (3, 14)]
    ]


def test_series_and_bookings_are_numbered(blue):
    book(blue, 0, 10)
    assert book_series(blue, times=2) == series_booked(1, 2, 3)
    assert book_series(blue, 700, 760, times=1) == series_booked(2, 4)
    assert book(blue, 800, 860) == booked(5)


def test_people_of_a_series_can_be_left_out(blue):
    book_series(blue, times=1)
    assert listed(blue)[0]["people"] == 1


@pytest.mark.parametrize("field", ["every", "times", "people"])
@pytest.mark.parametrize("value", NOT_A_COUNT)
def test_bad_series_values(blue, field, value):
    assert book_series(blue, **{field: value}) == refused("bad_value")
    assert listed(blue) == []


@pytest.mark.parametrize("fields", [{"every": 1}, {"times": 1}])
def test_every_and_times_are_required(blue, fields):
    answer = blue(
        "book_series", room="blue", start=0, end=10, person="ann", **fields
    )
    assert answer == refused("bad_value")


def test_bad_series_times_come_before_unknown_room(send):
    assert book_series(send, 10, 5) == refused("bad_value")
    assert book_series(send, times=0) == refused("bad_value")
    assert book_series(send) == refused("unknown_room")


@pytest.mark.parametrize(
    "fields, code",
    [
        ({"people": 9}, "too_small"),
        ({"start": 0, "end": 60}, "outside_hours"),
        ({}, "taken"),
    ],
)
def test_refused_series_books_nothing(blue, fields, code):
    set_hours(blue, 480, 1080)
    book(blue, 7 * DAY + 540, 7 * DAY + 600, person="bob")
    before = listed(blue)
    assert book_series(blue, **fields) == refused(code)
    assert listed(blue) == before
    assert messages(blue) == []
    assert book_series(blue, 700, 760, times=1) == series_booked(1, 2)


def test_series_bookings_keep_the_gap_among_themselves(blue):
    set_gap(blue, DAY)
    assert book_series(blue, every=1) == refused("taken")
    assert listed(blue) == []
    assert book_series(blue, every=2) == series_booked(1, 1, 2, 3)


def test_cancel_series_cancels_what_still_exists(blue):
    blue("add_room", room="red", seats=8)
    book_series(blue)
    book(blue, 0, 10, person="bob")
    blue("cancel", booking=1)
    move(blue, 800, 860, room="red", booking=2)
    assert cancel_series(blue) == cancelled(2)
    assert listed(blue, "red") == []
    assert [b["booking"] for b in listed(blue)] == [4]
    assert messages(blue)[-2:] == [
        message("cancelled", 800, 860, booking=2, room="red"),
        message("cancelled", 14 * DAY + 540, 14 * DAY + 600, booking=3),
    ]
    assert cancel_series(blue) == refused("unknown_series")


def test_cancel_series_leaves_other_series(blue):
    book_series(blue, times=1)
    book_series(blue, 700, 760, times=1)
    assert cancel_series(blue, 2) == cancelled(1)
    assert [b["booking"] for b in listed(blue)] == [1]


def test_series_with_no_booking_left_is_unknown(blue):
    book_series(blue, times=1)
    blue("cancel", booking=1)
    assert cancel_series(blue) == refused("unknown_series")
    assert book_series(blue, times=1) == series_booked(2, 2)


@pytest.mark.parametrize("series", [0, 2, "1", [1], None, True, 1.0])
def test_unknown_series(blue, series):
    book_series(blue)
    assert cancel_series(blue, series) == refused("unknown_series")
    assert len(listed(blue)) == 3


WEEK = 7 * DAY


def set_quota(send, minutes, person="ann"):
    return send("set_quota", person=person, minutes=minutes)


def test_quota_limits_the_minutes_of_a_week_over_all_rooms(blue):
    blue("add_room", room="red", seats=8)
    assert set_quota(blue, 100) == OK
    assert book(blue, 0, 60) == booked(1)
    assert book(blue, 6 * DAY, 6 * DAY + 41, room="red") == refused(
        "over_quota"
    )
    assert book(blue, 6 * DAY, 6 * DAY + 40, room="red") == booked(2)
    assert book(blue, 100, 101) == refused("over_quota")


def test_every_week_and_person_has_its_own_minutes(blue):
    set_quota(blue, 60)
    assert book(blue, WEEK - 60, WEEK) == booked(1)
    assert book(blue, WEEK, WEEK + 60) == booked(2)
    assert book(blue, 0, 600, person="bob") == booked(3)


def test_quota_of_zero_and_removing_the_quota(blue):
    set_quota(blue, 0)
    assert book(blue, 0, 1) == refused("over_quota")
    assert set_quota(blue, None) == OK
    assert book(blue, 0, 600) == booked(1)


@pytest.mark.parametrize("person", [["ann"], {"name": "ann"}, None, 7])
def test_any_person_can_have_a_quota(blue, person):
    assert set_quota(blue, 0, person) == OK
    assert book(blue, 0, 10, person=person) == refused("over_quota")


@pytest.mark.parametrize("minutes", [-1, 1.5, 60.0, "60", True, [60]])
def test_bad_quota_changes_nothing(blue, minutes):
    set_quota(blue, 10)
    assert set_quota(blue, minutes) == refused("bad_value")
    assert book(blue, 0, 11) == refused("over_quota")
    assert book(blue, 0, 10) == booked(1)


def test_quota_minutes_are_required(blue):
    set_quota(blue, 10)
    assert blue("set_quota", person="ann") == refused("bad_value")
    assert book(blue, 0, 11) == refused("over_quota")


def test_existing_bookings_stay_when_the_quota_changes(blue):
    book(blue, 0, 60)
    before = listed(blue)
    assert set_quota(blue, 10) == OK
    assert listed(blue) == before
    # Even a shorter booking would still be more than the quota.
    assert move(blue, 0, 30) == refused("over_quota")
    assert move(blue, 0, 10) == OK


def test_move_counts_the_moved_booking_once_in_its_new_week(blue):
    set_quota(blue, 60)
    book(blue, 0, 60)
    book(blue, WEEK, WEEK + 30)
    assert move(blue, 100, 160) == OK
    assert move(blue, WEEK + 100, WEEK + 131) == refused("over_quota")
    assert move(blue, WEEK + 100, WEEK + 130) == OK


@pytest.mark.parametrize("every", [1, 7])
def test_series_counts_its_bookings_of_each_week(blue, every):
    set_quota(blue, 120)
    answer = book_series(blue, every=every)
    if every == 7:
        assert answer == series_booked(1, 1, 2, 3)
    else:
        assert answer == refused("over_quota")
        assert listed(blue) == []
        assert messages(blue) == []
        assert book_series(blue, every=1, times=2) == series_booked(1, 1, 2)


def test_over_quota_ranks_between_outside_hours_and_taken(blue):
    set_hours(blue, 480, 1080)
    book(blue, 540, 600, person="bob")
    set_quota(blue, 0)
    assert book(blue, 540, 600) == refused("over_quota")
    assert book(blue, 0, 60) == refused("outside_hours")


def test_over_quota_of_a_later_series_booking_comes_before_taken(blue):
    book(blue, 540, 600, person="bob")
    set_quota(blue, 60)
    assert book_series(blue, every=1, times=2) == refused("over_quota")


def wait(send, start=540, end=600, **fields):
    return book(send, start, end, wait=True, **fields)


def waits(number):
    return {"ok": True, "waiting": number}


def waiting(send, room="blue"):
    return send("waiting", room=room)["waiting"]


def waiting_numbers(send, room="blue"):
    return [request["waiting"] for request in waiting(send, room)]


def cancel_waiting(send, number=1):
    return send("cancel_waiting", waiting=number)


def test_taken_booking_waits_and_is_listed(blue):
    assert wait(blue) == booked(1)
    assert wait(blue, person="bob", people=3) == waits(1)
    assert wait(blue, 550, 560) == waits(2)
    assert blue("waiting", room="blue") == {
        "ok": True,
        "waiting": [
            {
                "waiting": 1,
                "start": 540,
                "end": 600,
                "person": "bob",
                "people": 3,
            },
            {
                "waiting": 2,
                "start": 550,
                "end": 560,
                "person": "ann",
                "people": 1,
            },
        ],
    }
    assert len(listed(blue)) == 1
    assert messages(blue, "bob") == []


def test_waiting_lists_only_its_room(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 540, 600)
    book(blue, 540, 600, room="red")
    wait(blue, room="red")
    wait(blue)
    assert waiting_numbers(blue) == [2]
    assert waiting_numbers(blue, "red") == [1]


@pytest.mark.parametrize("value", [False, None, 1, "true"])
def test_only_true_waits(blue, value):
    book(blue, 540, 600)
    assert book(blue, 540, 600, wait=value) == refused("taken")
    assert waiting(blue) == []


@pytest.mark.parametrize(
    "fields, code",
    [
        ({"start": 600, "end": 600}, "bad_value"),
        ({"room": "green"}, "unknown_room"),
        ({"people": 9}, "too_small"),
        ({"start": 0, "end": 60}, "outside_hours"),
        ({"person": "bob"}, "over_quota"),
    ],
)
def test_other_errors_refuse_a_waiting_booking(blue, fields, code):
    set_hours(blue, 480, 1080)
    set_quota(blue, 0, "bob")
    book(blue, 540, 600)
    command = {"start": 540, "end": 600, **fields}
    assert wait(blue, **command) == refused(code)
    assert waiting(blue) == []


def test_cancel_books_the_waiting_request_and_does_not_say_so(blue):
    book(blue, 540, 600)
    wait(blue, person="bob", people=2)
    assert blue("cancel", booking=1) == OK
    assert waiting(blue) == []
    assert listed(blue) == [
        {"booking": 2, "start": 540, "end": 600, "person": "bob", "people": 2}
    ]
    assert messages(blue, "bob") == [message("booked", 540, 600, booking=2)]
    assert cancel_waiting(blue) == refused("unknown_waiting")


def test_requests_are_tried_in_the_order_of_their_numbers(blue):
    book(blue, 540, 660)
    wait(blue, 540, 600)
    wait(blue, 570, 630)
    wait(blue, 600, 660)
    blue("cancel", booking=1)
    assert [(b["booking"], b["start"]) for b in listed(blue)] == [
        (2, 540),
        (3, 600),
    ]
    assert waiting_numbers(blue) == [2]


@pytest.mark.parametrize(
    "do, fields",
    [
        ("move", {"booking": 1, "room": "blue", "start": 700, "end": 760}),
        ("set_gap", {"room": "blue", "minutes": 0}),
    ],
)
def test_other_commands_can_free_the_time(blue, do, fields):
    set_gap(blue, 15)
    book(blue, 540, 600)
    wait(blue, 600, 660)
    assert blue(do, **fields) == OK
    assert waiting(blue) == []


def test_cancel_series_books_waiting_requests(blue):
    book_series(blue, times=2)
    wait(blue)
    assert cancel_series(blue) == cancelled(2)
    assert [b["booking"] for b in listed(blue)] == [3]


@pytest.mark.parametrize(
    "block, unblock",
    [
        (
            ("set_hours", {"open": 700, "close": 800}),
            ("set_hours", {"open": 0, "close": DAY}),
        ),
        (
            ("set_quota", {"person": "bob", "minutes": 0}),
            ("set_quota", {"person": "bob", "minutes": None}),
        ),
    ],
)
def test_waiting_request_must_meet_all_rules(blue, block, unblock):
    book(blue, 540, 600)
    wait(blue, person="bob")
    assert blue(block[0], **block[1]) == OK
    blue("cancel", booking=1)
    assert waiting_numbers(blue) == [1]
    assert listed(blue) == []
    assert blue(unblock[0], **unblock[1]) == OK
    assert waiting(blue) == []


def test_cancelled_request_is_never_booked(blue):
    book(blue, 540, 600)
    wait(blue)
    assert cancel_waiting(blue) == OK
    assert cancel_waiting(blue) == refused("unknown_waiting")
    blue("cancel", booking=1)
    assert listed(blue) == []
    book(blue, 540, 600)
    assert wait(blue) == waits(2)


@pytest.mark.parametrize("number", [0, 2, "1", [1], None, True, 1.0])
def test_unknown_waiting(blue, number):
    book(blue, 540, 600)
    wait(blue)
    assert cancel_waiting(blue, number) == refused("unknown_waiting")
    assert waiting_numbers(blue) == [1]


def test_waiting_for_unknown_room(send):
    assert send("waiting", room="blue") == refused("unknown_room")


def block(send, start=540, end=600, room="blue"):
    return send("block", room=room, start=start, end=end)


def unblock(send, number=1):
    return send("unblock", block=number)


def blocked(number):
    return {"ok": True, "block": number}


def test_blocks_are_numbered_and_may_overlap(blue):
    assert block(blue) == blocked(1)
    assert block(blue) == blocked(2)
    assert unblock(blue, 1) == OK
    assert block(blue) == blocked(3)


def test_block_may_span_several_days_whatever_the_hours_are(blue):
    set_hours(blue, 480, 1080)
    assert block(blue, 0, 3 * DAY) == blocked(1)
    assert free(blue, day=1) == free_times()


@pytest.mark.parametrize(
    "start, end", [(-1, 10), (10, 10), (1.5, 10), ("0", 10), (0, True)]
)
def test_bad_block_times(send, start, end):
    assert block(send, start, end) == refused("bad_value")


def test_refused_block_uses_no_number(blue):
    assert block(blue, room="green") == refused("unknown_room")
    assert block(blue) == blocked(1)


def test_block_cancels_the_overlapping_bookings_of_its_room(blue):
    blue("add_room", room="red", seats=8)
    set_gap(blue, 15)
    book(blue, 480, 540)  # ends as the block starts
    book(blue, 900, 960)
    book(blue, 600, 660)  # starts as the block ends
    book(blue, 560, 580, room="red")
    move(blue, 555, 585, booking=2)
    assert block(blue, 540, 600) == blocked(1)
    assert [b["booking"] for b in listed(blue)] == [1, 3]
    assert [b["booking"] for b in listed(blue, "red")] == [4]
    assert messages(blue)[-1] == message("cancelled", 555, 585, booking=2)


def test_block_sends_messages_in_the_order_of_the_booking_numbers(blue):
    book(blue, 600, 660)
    book(blue, 500, 560)
    block(blue, 550, 610)
    assert messages(blue)[2:] == [
        message("cancelled", 600, 660, booking=1),
        message("cancelled", 500, 560, booking=2),
    ]


@pytest.mark.parametrize(
    "start, end", [(540, 600), (500, 541), (599, 700), (550, 560), (500, 700)]
)
def test_booking_overlapping_a_block_is_blocked(blue, start, end):
    block(blue, 540, 600)
    assert book(blue, start, end) == refused("blocked")
    assert book(blue, 700, 760) == booked(1)


def test_gap_does_not_matter_towards_a_block(blue):
    set_gap(blue, 15)
    block(blue, 540, 600)
    assert free(blue) == free_times((0, 540), (600, DAY))
    assert book(blue, 480, 540) == booked(1)
    assert book(blue, 600, 660) == booked(2)


def test_block_is_only_for_its_room(blue):
    blue("add_room", room="red", seats=8)
    block(blue)
    assert book(blue, 540, 600, room="red") == booked(1)
    assert move(blue, 540, 600) == refused("blocked")


def test_series_reaching_into_a_block_books_nothing(blue):
    block(blue, WEEK + 540, WEEK + 600)
    assert book_series(blue) == refused("blocked")
    assert listed(blue) == []


def test_blocked_ranks_between_outside_hours_and_over_quota(blue):
    set_hours(blue, 480, 1080)
    set_quota(blue, 0)
    block(blue, 0, DAY)
    assert book(blue, 0, 60) == refused("outside_hours")
    assert book(blue, 540, 600) == refused("blocked")
    assert book(blue, 540, 600, people=9) == refused("too_small")


def test_blocked_booking_does_not_wait(blue):
    block(blue)
    assert wait(blue) == refused("blocked")
    assert waiting(blue) == []


def test_waiting_request_is_booked_only_after_the_block_ends(blue):
    book(blue, 540, 660)
    wait(blue, 600, 660, person="bob")
    block(blue, 540, 660)
    assert listed(blue) == []
    assert waiting_numbers(blue) == [1]
    assert unblock(blue) == OK
    assert waiting(blue) == []
    assert messages(blue, "bob") == [message("booked", 600, 660, booking=2)]


def test_block_can_free_a_time_for_a_waiting_request(blue):
    book(blue, 500, 600)
    wait(blue, 560, 660)
    block(blue, 500, 550)
    assert [b["booking"] for b in listed(blue)] == [2]


def test_time_is_blocked_until_every_block_has_ended(blue):
    block(blue)
    block(blue)
    unblock(blue, 1)
    assert book(blue, 540, 600) == refused("blocked")
    unblock(blue, 2)
    assert book(blue, 540, 600) == booked(1)


@pytest.mark.parametrize("number", [0, 2, "1", [1], None, True, 1.0])
def test_unknown_block(blue, number):
    block(blue)
    assert unblock(blue, number) == refused("unknown_block")
    assert book(blue, 540, 600) == refused("blocked")


def test_ended_block_is_unknown(blue):
    block(blue)
    assert unblock(blue) == OK
    assert unblock(blue) == refused("unknown_block")


def remove_room(send, room="blue"):
    return send("remove_room", room=room)


def test_removed_room_is_unknown_and_not_listed(blue):
    blue("add_room", room="red", seats=8)
    assert remove_room(blue) == OK
    assert blue("rooms") == {"ok": True, "rooms": [{"room": "red", "seats": 8}]}
    assert book(blue, 540, 600) == refused("unknown_room")
    assert remove_room(blue) == refused("unknown_room")


def test_removing_a_room_cancels_its_bookings_in_number_order(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 600, 660)
    book(blue, 540, 600, room="red")
    book(blue, 500, 560)
    assert remove_room(blue) == OK
    assert messages(blue)[3:] == [
        message("cancelled", 600, 660, booking=1),
        message("cancelled", 500, 560, booking=3),
    ]
    assert [b["booking"] for b in listed(blue, "red")] == [2]
    assert blue("cancel", booking=1) == refused("unknown_booking")


def test_new_room_of_the_same_name_has_nothing_of_the_old_one(blue):
    set_gap(blue, 60)
    book(blue, 540, 600)
    wait(blue)
    block(blue, 700, 800)
    remove_room(blue)
    assert blue("add_room", room="blue", seats=2) == OK
    assert listed(blue) == []
    assert waiting(blue) == []
    assert free(blue) == free_times((0, DAY))
    assert cancel_waiting(blue) == refused("unknown_waiting")
    assert unblock(blue) == refused("unknown_block")
    # No gap is left, and numbers are not used again.
    assert book(blue, 540, 600) == booked(2)
    assert book(blue, 600, 660) == booked(3)
    assert block(blue, 700, 800) == blocked(2)
    assert wait(blue) == waits(2)


def test_removing_a_room_keeps_waiting_requests_and_blocks_of_others(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 540, 600, room="red")
    wait(blue, room="red")
    block(blue, 700, 800, room="red")
    remove_room(blue)
    assert waiting_numbers(blue, "red") == [1]
    assert book(blue, 700, 800, room="red") == refused("blocked")


def test_removing_a_room_frees_quota_for_waiting_requests(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 540, 600, room="red", person="bob")
    book(blue, 0, 60)
    wait(blue, room="red")
    set_quota(blue, 60)
    blue("cancel", booking=1)
    assert waiting_numbers(blue, "red") == [1]
    remove_room(blue)
    assert waiting(blue, "red") == []
    assert [b["booking"] for b in listed(blue, "red")] == [3]


def test_removing_a_room_keeps_the_rest_of_a_series(blue):
    blue("add_room", room="red", seats=8)
    book_series(blue, times=2)
    move(blue, 540, 600, room="red", booking=2)
    remove_room(blue)
    assert cancel_series(blue) == cancelled(1)


def test_remove_unknown_room(send):
    assert remove_room(send) == refused("unknown_room")


def swap(send, first=1, second=2):
    return send("swap", first=first, second=second)


def test_swap_exchanges_rooms_and_times_only(blue):
    blue("add_room", room="red", seats=4)
    book(blue, 540, 600, person="ann", people=2)
    book(blue, 700, 800, room="red", person="bob", people=3)
    assert swap(blue) == OK
    assert listed(blue) == [
        {"booking": 2, "start": 540, "end": 600, "person": "bob", "people": 3}
    ]
    assert listed(blue, "red") == [
        {"booking": 1, "start": 700, "end": 800, "person": "ann", "people": 2}
    ]
    assert messages(blue)[1:] == [message("moved", 700, 800, room="red")]
    assert messages(blue, "bob")[1:] == [
        message("moved", 540, 600, booking=2)
    ]


def test_swap_sends_messages_in_the_order_of_the_booking_numbers(blue):
    book(blue, 540, 600)
    book(blue, 700, 760)
    assert swap(blue, 2, 1) == OK
    assert messages(blue)[2:] == [
        message("moved", 700, 760, booking=1),
        message("moved", 540, 600, booking=2),
    ]


def test_old_places_need_no_gap_in_a_swap(blue):
    book(blue, 540, 600)
    book(blue, 605, 700)
    set_gap(blue, 5)
    assert swap(blue) == OK


def test_swapped_bookings_keep_the_gap_between_themselves(blue):
    book(blue, 540, 600)
    book(blue, 600, 660)
    set_gap(blue, 15)
    assert swap(blue) == refused("taken")


@pytest.mark.parametrize(
    "first, second, code",
    [
        (1, 1, "bad_value"),
        (9, 9, "bad_value"),
        (9, 1, "unknown_booking"),
        (1, 9, "unknown_booking"),
        (1, True, "unknown_booking"),
        (1, 1.0, "unknown_booking"),
        ("1", "1", "unknown_booking"),
    ],
)
def test_swap_of_wrong_numbers(blue, first, second, code):
    book(blue, 540, 600)
    assert swap(blue, first, second) == refused(code)


def two_bookings_in_two_rooms(send):
    """Booking 1 in blue at 540, booking 2 in red (4 seats) at 700."""
    send("add_room", room="red", seats=4)
    book(send, 540, 600, people=2)
    book(send, 700, 760, room="red", person="bob")


def assert_swap_refused(send, code):
    def state():
        return listed(send), listed(send, "red"), messages(send)

    before = state()
    assert swap(send) == refused(code)
    assert state() == before
    assert swap(send, 2, 1) == refused(code)
    assert state() == before


@pytest.mark.parametrize(
    "do, fields, code",
    [
        ("set_hours", {"open": 600, "close": 800}, "outside_hours"),
        ("set_quota", {"person": "bob", "minutes": 0}, "over_quota"),
    ],
)
def test_swap_must_meet_the_rules(blue, do, fields, code):
    two_bookings_in_two_rooms(blue)
    blue(do, **fields)
    assert_swap_refused(blue, code)


def test_swap_into_a_too_small_room(blue):
    blue("add_room", room="red", seats=4)
    book(blue, 540, 600, people=5)
    book(blue, 700, 760, room="red")
    assert_swap_refused(blue, "too_small")


def test_swap_keeps_the_gap_of_the_new_room(blue):
    two_bookings_in_two_rooms(blue)
    book(blue, 770, 800, room="red")
    set_gap(blue, 15, room="red")  # booking 1 would end 10 minutes before
    assert_swap_refused(blue, "taken")


def test_highest_ranked_error_of_both_places_is_answered(blue):
    blue("add_room", room="red", seats=4)
    book(blue, 540, 600)
    book(blue, 700, 760, room="red", people=1)
    book(blue, 100, 160, people=5)
    set_hours(blue, 600, 800)  # the new place of booking 2 is outside
    assert swap(blue, 2, 3) == refused("too_small")


def test_swap_counts_each_booking_once_in_its_new_week(blue):
    set_quota(blue, 90)
    book(blue, 0, 60)
    book(blue, WEEK, WEEK + 30)
    assert swap(blue) == OK


def test_swap_can_free_quota_for_a_waiting_request(blue):
    book(blue, 540, 600)
    book(blue, 700, 730, person="bob")
    book(blue, 900, 930, person="bob")
    wait(blue, 900, 930)
    set_quota(blue, 60)
    blue("cancel", booking=3)  # the time is free, but ann has no minutes left
    assert waiting_numbers(blue) == [1]
    assert swap(blue) == OK  # ann's booking now has only 30 minutes
    assert waiting(blue) == []


def test_swapped_booking_stays_in_its_series(blue):
    book_series(blue, times=1)
    book(blue, 700, 760)
    swap(blue)
    assert cancel_series(blue) == cancelled(1)
    assert [b["booking"] for b in listed(blue)] == [2]


def find(send, people=4, minutes=60, day=0):
    return send("find", people=people, minutes=minutes, day=day)


def found(room, start):
    return {"ok": True, "room": room, "start": start}


def test_find_takes_the_first_room_in_list_order(send):
    for room, seats in [("big", 20), ("red", 8), ("blue", 8), ("tiny", 3)]:
        send("add_room", room=room, seats=seats)
    assert find(send) == found("blue", 0)


def test_find_prefers_an_earlier_time_over_list_order(blue):
    blue("add_room", room="big", seats=20)
    book(blue, 0, 30)
    assert find(blue) == found("big", 0)


def test_find_skips_too_short_stretches_and_keeps_the_gap(blue):
    blue("set_gap", room="blue", minutes=10)
    book(blue, 69, 100)
    book(blue, 180, 200)
    assert find(blue) == found("blue", 110)
    assert find(blue, minutes=61) == found("blue", 210)


def test_find_can_end_where_the_gap_begins(blue):
    blue("set_gap", room="blue", minutes=10)
    book(blue, 70, 100)
    assert find(blue) == found("blue", 0)


def test_find_keeps_to_hours_and_blocks_of_that_day(blue):
    blue("set_hours", open=540, close=660)
    blue("block", room="blue", start=1980, end=2040)
    assert find(blue, day=1) == found("blue", 2040)
    assert find(blue, minutes=61, day=1) == refused("nothing_free")
    assert find(blue, minutes=120, day=2) == found("blue", 3420)
    assert find(blue, minutes=121, day=2) == refused("nothing_free")


def test_find_ignores_quotas(blue):
    blue("set_quota", person="ann", minutes=0)
    assert blue(
        "find", people=4, minutes=60, day=0, person="ann"
    ) == found("blue", 0)


def test_find_books_nothing(blue):
    assert find(blue) == found("blue", 0)
    assert book(blue, 0, 60) == booked(1)


def test_nothing_free_without_a_large_enough_room(send):
    assert find(send) == refused("nothing_free")
    send("add_room", room="blue", seats=3)
    assert find(send) == refused("nothing_free")


@pytest.mark.parametrize("field", ["people", "minutes"])
@pytest.mark.parametrize("value", NOT_A_COUNT)
def test_bad_find_counts(send, field, value):
    assert find(send, **{field: value}) == refused("bad_value")


@pytest.mark.parametrize("day", [-1, 1.5, "0", None, True])
def test_bad_find_day(send, day):
    assert find(send, day=day) == refused("bad_value")


@pytest.mark.parametrize("missing", ["people", "minutes", "day"])
def test_find_requires_every_value(send, missing):
    fields = {"people": 4, "minutes": 60, "day": 0}
    del fields[missing]
    assert send("find", **fields) == refused("bad_value")


def join(send, room="hall", parts=("blue", "red")):
    return send("join", room=room, parts=list(parts))


@pytest.fixture
def hall(blue):
    """blue and red joined to hall, and green joined with red to lounge."""
    assert blue("add_room", room="red", seats=4) == OK
    assert blue("add_room", room="green", seats=2) == OK
    assert join(blue) == OK
    assert join(blue, "lounge", ["red", "green"]) == OK
    return blue


def test_joined_room_has_the_seats_of_its_parts(hall):
    assert hall("rooms")["rooms"] == [
        {"room": "green", "seats": 2},
        {"room": "red", "seats": 4},
        {"room": "lounge", "seats": 6},
        {"room": "blue", "seats": 8},
        {"room": "hall", "seats": 12},
    ]
    assert book(hall, 0, 10, room="hall", people=13) == refused("too_small")
    assert book(hall, 0, 10, room="hall", people=12) == booked(1)


def test_a_part_named_twice_counts_once(blue):
    blue("add_room", room="red", seats=4)
    assert join(blue, parts=["blue", "red", "blue"]) == OK
    assert {"room": "hall", "seats": 12} in blue("rooms")["rooms"]


@pytest.mark.parametrize(
    "parts",
    [
        None,
        "blue",
        [],
        ["blue"],
        ["blue", "blue"],
        ["blue", 1],
        ["blue", ["red"]],
        ["hall", "green"],
        ["hall", "nowhere"],
    ],
)
def test_bad_parts(hall, parts):
    assert hall("join", room="new", parts=parts) == refused("bad_value")


def test_parts_are_required(blue):
    assert blue("join", room="hall") == refused("bad_value")


def test_join_errors_by_rank(hall):
    assert join(hall, "blue", ["blue", "nowhere"]) == refused("unknown_room")
    assert join(hall, "blue", ["blue", "red"]) == refused("exists")
    assert join(hall, "hall", ["blue", "green"]) == refused("exists")


@pytest.mark.parametrize(
    "first, second",
    [("hall", "blue"), ("blue", "hall"), ("hall", "lounge"), ("hall", "hall")],
)
def test_rooms_in_each_others_way(hall, first, second):
    book(hall, 540, 600, room=first)
    assert book(hall, 540, 600, room=second) == refused("taken")
    assert free(hall, room=second) == free_times((0, 540), (600, DAY))
    block(hall, 700, 800, room=first)
    assert book(hall, 700, 800, room=second) == refused("blocked")


@pytest.mark.parametrize(
    "first, second",
    [("blue", "red"), ("blue", "lounge"), ("green", "hall")],
)
def test_rooms_not_in_each_others_way(hall, first, second):
    book(hall, 540, 600, room=first)
    block(hall, 700, 800, room=first)
    assert book(hall, 540, 600, room=second) == booked(2)
    assert book(hall, 700, 800, room=second) == booked(3)


@pytest.mark.parametrize("wide", ["hall", "blue"])
@pytest.mark.parametrize("first, second", [("hall", "blue"), ("blue", "hall")])
def test_the_larger_gap_is_kept(hall, wide, first, second):
    set_gap(hall, 5, room="hall")
    set_gap(hall, 5, room="blue")
    set_gap(hall, 15, room=wide)
    book(hall, 540, 600, room=first)
    assert free(hall, room=second) == free_times((0, 525), (615, DAY))
    assert book(hall, 614, 660, room=second) == refused("taken")
    assert book(hall, 615, 660, room=second) == booked(2)


def test_lists_show_only_their_own_room(hall):
    book(hall, 540, 600, room="hall")
    wait(hall, room="blue")
    assert listed(hall) == []
    assert len(listed(hall, "hall")) == 1
    assert waiting_numbers(hall) == [1]
    assert waiting(hall, "hall") == []
    hall("cancel", booking=1)
    assert [b["booking"] for b in listed(hall)] == [2]


def test_block_cancels_bookings_of_all_rooms_in_its_way(hall):
    book(hall, 540, 600, room="blue")
    book(hall, 540, 600, room="lounge")
    book(hall, 600, 660, room="hall")
    book(hall, 700, 760, room="green")
    block(hall, 500, 800, room="red")
    assert listed(hall, "hall") == listed(hall, "lounge") == []
    # blue and green are not in the way of red.
    assert len(listed(hall)) == len(listed(hall, "green")) == 1


def test_bookings_from_before_joining_count(blue):
    blue("add_room", room="red", seats=4)
    book(blue, 540, 600)
    book(blue, 540, 600, room="red")
    assert join(blue) == OK
    assert free(blue, room="hall") == free_times((0, 540), (600, DAY))
    assert find(blue, people=9) == found("hall", 0)
    assert book(blue, 540, 600, room="hall") == refused("taken")


def test_move_and_swap_heed_joined_rooms(hall):
    book(hall, 540, 600, room="hall")
    book(hall, 700, 760, room="green")
    assert move(hall, 540, 600, room="blue", booking=2) == refused("taken")
    assert move(hall, 540, 600, room="blue", booking=1) == OK
    assert swap(hall) == OK


def test_removing_a_part_removes_its_joined_rooms(hall):
    book(hall, 0, 60, room="lounge")
    book(hall, 100, 160, room="hall")
    book(hall, 200, 260, room="red")
    book(hall, 300, 360, room="blue")
    wait(hall, 100, 160, room="hall")
    block(hall, 800, 900, room="hall")
    assert remove_room(hall, "red") == OK
    assert [r["room"] for r in hall("rooms")["rooms"]] == ["green", "blue"]
    assert [m["booking"] for m in messages(hall)[4:]] == [1, 2, 3]
    assert [b["booking"] for b in listed(hall)] == [4]
    assert cancel_waiting(hall) == refused("unknown_waiting")
    assert unblock(hall) == refused("unknown_block")


def test_removing_a_joined_room_keeps_its_parts(hall):
    book(hall, 0, 60, room="blue")
    assert remove_room(hall, "hall") == OK
    assert len(listed(hall)) == 1
    assert len(hall("rooms")["rooms"]) == 4


def set_now(send, time):
    return send("now", time=time)


def test_now_may_stay_or_grow(send):
    assert set_now(send, 0) == OK
    assert set_now(send, 600) == OK
    assert set_now(send, 600) == OK
    assert set_now(send, 599) == refused("bad_value")


@pytest.mark.parametrize("time", [-1, 1.5, 600.0, "600", None, True, [600]])
def test_bad_now_changes_nothing(blue, time):
    assert set_now(blue, time) == refused("bad_value")
    assert book(blue, 0, 10) == booked(1)


def test_time_of_now_is_required(send):
    assert send("now") == refused("bad_value")


@pytest.mark.parametrize(
    "do, fields",
    [
        ("book", {"person": "ann"}),
        ("book", {"person": "ann", "wait": True}),
        ("book_series", {"person": "ann", "every": 1, "times": 3}),
        ("block", {}),
    ],
)
def test_nothing_can_start_before_now(blue, do, fields):
    set_now(blue, 600)
    answer = blue(do, room="blue", start=599, end=700, **fields)
    assert answer == refused("past")
    assert listed(blue) == []
    assert blue(do, room="blue", start=600, end=700, **fields)["ok"]


def test_past_comes_directly_before_too_small(blue):
    set_hours(blue, 480, 1080)
    set_now(blue, 600)
    assert book(blue, 0, 60, people=9) == refused("past")
    assert book(blue, 0, 60, room="green") == refused("unknown_room")


def started_and_coming(send):
    """Booking 1 has started, booking 2 has not; now is 600."""
    book(send, 540, 660)
    book(send, 700, 760)
    set_now(send, 600)


@pytest.mark.parametrize(
    "do, fields",
    [
        ("cancel", {"booking": 1}),
        ("move", {"booking": 1, "room": "blue", "start": 800, "end": 860}),
        ("move", {"booking": 2, "room": "blue", "start": 500, "end": 530}),
        ("swap", {"first": 1, "second": 2}),
        ("swap", {"first": 2, "second": 1}),
    ],
)
def test_started_booking_and_past_times_stay(blue, do, fields):
    started_and_coming(blue)
    before = listed(blue), messages(blue)
    assert blue(do, **fields) == refused("past")
    assert (listed(blue), messages(blue)) == before


def test_unknown_booking_comes_before_past(blue):
    started_and_coming(blue)
    assert swap(blue, 1, 9) == refused("unknown_booking")


def test_booking_starting_now_can_still_be_cancelled(blue):
    book(blue, 600, 660)
    set_now(blue, 600)
    assert blue("cancel", booking=1) == OK


def test_cancel_series_leaves_and_does_not_count_started_bookings(blue):
    book_series(blue)
    set_now(blue, 541)
    assert cancel_series(blue) == cancelled(2)
    assert [b["booking"] for b in listed(blue)] == [1]
    assert cancel_series(blue) == refused("unknown_series")


def test_block_leaves_started_bookings(blue):
    started_and_coming(blue)
    assert block(blue, 600, 800) == blocked(1)
    assert [b["booking"] for b in listed(blue)] == [1]


def test_refused_block_in_the_past_uses_no_number(blue):
    set_now(blue, 600)
    assert block(blue, 500, 700) == refused("past")
    assert block(blue, 600, 700) == blocked(1)


def test_remove_room_removes_started_bookings_without_a_message(blue):
    started_and_coming(blue)
    assert remove_room(blue) == OK
    assert messages(blue)[2:] == [message("cancelled", 700, 760, booking=2)]
    assert blue("cancel", booking=1) == refused("unknown_booking")


def test_overdue_waiting_request_ends_without_a_message(blue):
    book(blue, 540, 660)
    wait(blue, 570, 600, person="bob")
    wait(blue, 600, 630, person="bob")
    set_now(blue, 600)
    assert waiting_numbers(blue) == [2]
    assert messages(blue, "bob") == []
    assert cancel_waiting(blue) == refused("unknown_waiting")


def test_free_and_find_start_no_earlier_than_now(blue):
    set_now(blue, DAY + 600)
    assert free(blue, day=0) == free_times()
    assert free(blue, day=1) == free_times((DAY + 600, 2 * DAY))
    assert free(blue, day=2) == free_times((2 * DAY, 3 * DAY))
    assert find(blue, day=0) == refused("nothing_free")
    assert find(blue, day=1) == found("blue", DAY + 600)


def set_confirm(send, minutes):
    return send("set_confirm", minutes=minutes)


def confirm(send, booking=1):
    return send("confirm", booking=booking)


def numbers(send, room="blue"):
    return [b["booking"] for b in listed(send, room)]


def test_confirm_may_be_repeated_and_sends_no_message(blue):
    book(blue, 540, 600)
    before = messages(blue)
    assert confirm(blue) == OK
    assert confirm(blue) == OK
    assert messages(blue) == before


@pytest.mark.parametrize("number", [7, "1", None, True, 1.0])
def test_confirm_unknown_booking(blue, number):
    book(blue, 540, 600)
    assert confirm(blue, number) == refused("unknown_booking")


def test_only_a_booking_started_before_now_cannot_be_confirmed(blue):
    book(blue, 540, 600)
    set_now(blue, 540)
    assert confirm(blue) == OK
    set_now(blue, 541)
    assert confirm(blue) == refused("past")


@pytest.mark.parametrize("minutes", [0, -1, 1.5, "8", True, [8]])
def test_bad_confirm_minutes_change_nothing(blue, minutes):
    set_confirm(blue, 100)
    assert set_confirm(blue, minutes) == refused("bad_value")
    book(blue, 540, 600)
    set_now(blue, 500)
    assert numbers(blue) == []


def test_confirm_minutes_are_required(blue):
    assert blue("set_confirm") == refused("bad_value")


@pytest.mark.parametrize("minutes", [None, "never set"])
def test_without_confirm_minutes_nothing_is_cancelled(blue, minutes):
    if minutes is None:
        set_confirm(blue, 100)
        set_confirm(blue, None)
    book(blue, 540, 600)
    set_now(blue, 540)
    assert numbers(blue) == [1]


def test_now_cancels_unconfirmed_bookings_starting_too_soon(blue):
    book(blue, 499, 500)  # started before the new time
    book(blue, 500, 510)  # starts at the new time
    book(blue, 619, 620)  # one minute too soon
    book(blue, 620, 630)  # exactly in time
    book(blue, 510, 520)  # confirmed
    confirm(blue, 5)
    set_confirm(blue, 120)
    assert numbers(blue) == [1, 2, 5, 3, 4]  # only now cancels
    before = len(messages(blue))
    assert set_now(blue, 500) == OK
    assert numbers(blue) == [1, 5, 4]
    assert messages(blue)[before:] == [
        message("cancelled", 500, 510, booking=2),
        message("cancelled", 619, 620, booking=3),
    ]


def test_repeated_now_cancels_later_made_bookings(blue):
    set_confirm(blue, 100)
    set_now(blue, 500)
    assert book(blue, 540, 600) == booked(1)
    set_now(blue, 500)
    assert numbers(blue) == []


@pytest.mark.parametrize(
    "do, fields",
    [
        ("move", {"booking": 1, "room": "blue", "start": 550, "end": 600}),
        ("move", {"booking": 1, "room": "blue", "start": 540, "end": 590}),
        ("move", {"booking": 1, "room": "red", "start": 540, "end": 600}),
        ("swap", {"first": 1, "second": 2}),
    ],
)
def test_new_place_or_time_needs_a_new_confirmation(blue, do, fields):
    blue("add_room", room="red", seats=8)
    book(blue, 540, 600)
    book(blue, 700, 760)
    confirm(blue, 1)
    confirm(blue, 2)
    assert blue(do, **fields) == OK
    set_confirm(blue, 1000)
    set_now(blue, 500)
    assert 1 not in numbers(blue) + numbers(blue, "red")


def test_move_to_the_same_place_stays_confirmed(blue):
    book(blue, 540, 600)
    confirm(blue)
    assert move(blue, 540, 600) == OK
    set_confirm(blue, 100)
    set_now(blue, 500)
    assert numbers(blue) == [1]


def test_refused_move_stays_confirmed(blue):
    book(blue, 540, 600)
    confirm(blue)
    assert move(blue, 550, 600, room="red") == refused("unknown_room")
    set_confirm(blue, 100)
    set_now(blue, 500)
    assert numbers(blue) == [1]


def test_cancelled_unconfirmed_booking_frees_time_for_waiting(blue):
    book(blue, 540, 600)
    wait(blue, person="bob")
    set_confirm(blue, 100)
    set_now(blue, 500)
    assert [b["person"] for b in listed(blue)] == ["bob"]
    set_now(blue, 500)
    assert numbers(blue) == []


WEEK = 7 * 24 * 60


def usage(send, week=0):
    return send("usage", week=week)


def used(**minutes):
    """The answer of usage; the rooms are expected in the order given."""
    rooms = [{"room": name, "minutes": m} for name, m in minutes.items()]
    return {"ok": True, "rooms": rooms}


def test_usage_without_rooms_is_empty(send):
    assert usage(send) == used()


def test_usage_lists_every_room_in_list_order(blue):
    blue("add_room", room="red", seats=2)
    blue("add_room", room="amber", seats=8)
    book(blue, 540, 600)
    book(blue, 600, 660, person="bob")
    assert usage(blue) == used(red=0, amber=0, blue=120)


def test_usage_counts_only_that_week(blue):
    book(blue, 0, 10)
    book(blue, WEEK - 20, WEEK)
    book(blue, WEEK, WEEK + 40)
    assert usage(blue, 0) == used(blue=30)
    assert usage(blue, 1) == used(blue=40)
    assert usage(blue, 2) == used(blue=0)


def test_usage_of_joined_rooms_and_their_parts(blue):
    blue("add_room", room="red", seats=10)
    blue("add_room", room="tan", seats=20)
    assert blue("join", room="hall", parts=["blue", "red"]) == OK
    book(blue, 0, 60, room="hall")
    book(blue, 60, 90)
    assert usage(blue) == used(blue=90, red=60, hall=60, tan=0)


def test_usage_follows_moves_and_cancellations(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 540, 600)
    book(blue, 600, 630)
    move(blue, 540, 600, room="red")
    blue("cancel", booking=2)
    assert usage(blue) == used(blue=0, red=60)


def test_usage_keeps_past_bookings_and_leaves_out_waiting(blue):
    book(blue, 540, 600)
    wait(blue, person="bob")
    blue("now", time=WEEK)
    assert usage(blue) == used(blue=60)


@pytest.mark.parametrize("week", [-1, 0.0, 1.5, "0", None, True, [0]])
def test_bad_week(blue, week):
    assert usage(blue, week) == refused("bad_value")


def test_week_is_required(blue):
    assert blue("usage") == refused("bad_value")


def rename(send, person="ann", name="anna"):
    return send("rename_person", person=person, name=name)


def persons(send, room="blue"):
    return [b["person"] for b in listed(send, room)]


def test_rename_changes_bookings_and_messages_without_a_new_one(blue):
    book(blue, 540, 600)
    book(blue, 600, 660, person="bob")
    before = messages(blue)
    assert rename(blue) == OK
    assert persons(blue) == ["anna", "bob"]
    assert messages(blue, "anna") == before
    assert messages(blue) == []


def test_rename_changes_waiting_requests(blue):
    book(blue, 540, 600, person="bob")
    wait(blue)
    rename(blue)
    assert blue("waiting", room="blue")["waiting"][0]["person"] == "anna"
    blue("cancel", booking=1)
    assert persons(blue) == ["anna"]
    assert messages(blue, "anna") == [message("booked", 540, 600, booking=2)]


def test_merged_messages_are_in_the_order_sent(blue):
    book(blue, 0, 10, person="anna")
    book(blue, 10, 20)
    book(blue, 20, 30, person="anna")
    book(blue, 30, 40)
    rename(blue)
    assert [m["booking"] for m in messages(blue, "anna")] == [1, 2, 3, 4]


@pytest.mark.parametrize(
    "old_quota, new_quota, kept",
    [(100, None, 100), (None, 100, 100), (50, 100, 100), (100, 0, 0)],
)
def test_quota_after_rename(blue, old_quota, new_quota, kept):
    set_quota(blue, old_quota)
    set_quota(blue, new_quota, person="anna")
    rename(blue)
    if kept:
        assert book(blue, 0, kept + 1, person="anna") == refused("over_quota")
        assert book(blue, 0, kept, person="anna") == booked(1)
    else:
        assert book(blue, 0, 1, person="anna") == refused("over_quota")
    assert book(blue, 200, 500) == booked(2 if kept else 1)


def test_merged_bookings_count_together_for_the_quota(blue):
    book(blue, 0, 60)
    book(blue, 60, 120, person="anna")
    set_quota(blue, 150, person="anna")
    rename(blue)
    assert book(blue, 200, 231, person="anna") == refused("over_quota")


def test_rename_to_the_same_name_changes_nothing(blue):
    set_quota(blue, 60)
    book(blue, 0, 60)
    before = messages(blue)
    assert rename(blue, name="ann") == OK
    assert persons(blue) == ["ann"]
    assert messages(blue) == before
    assert book(blue, 60, 61) == refused("over_quota")


def test_renaming_an_unknown_person_keeps_the_new_names_things(blue):
    set_quota(blue, 60, person="anna")
    book(blue, 0, 60, person="anna")
    assert rename(blue, person="nobody") == OK
    assert persons(blue) == ["anna"]
    assert book(blue, 60, 61, person="anna") == refused("over_quota")


def plan(send, day=0):
    return send("plan", day=day)


def entry(number, start, end, room="blue", confirmed=False):
    return {
        "booking": number,
        "room": room,
        "start": start,
        "end": end,
        "person": "ann",
        "people": 1,
        "confirmed": confirmed,
    }


def planned(*entries):
    return {"ok": True, "bookings": list(entries)}


def test_plan_without_rooms_is_empty(send):
    assert plan(send) == planned()


def test_plan_is_sorted_by_start_then_in_room_list_order(blue):
    blue("add_room", room="zoo", seats=2)
    blue("add_room", room="red", seats=8)
    book(blue, 600, 660)
    book(blue, 600, 660, room="red")
    book(blue, 600, 660, room="zoo")
    book(blue, 540, 570, room="red")
    assert plan(blue) == planned(
        entry(4, 540, 570, room="red"),
        entry(3, 600, 660, room="zoo"),
        entry(1, 600, 660),
        entry(2, 600, 660, room="red"),
    )


def test_plan_has_only_the_bookings_of_that_day(blue):
    book(blue, 1430, 1440)
    book(blue, 1440, 1450)
    book(blue, 2880, 2890)
    assert plan(blue, day=1) == planned(entry(2, 1440, 1450))
    assert plan(blue, day=3) == planned()


def test_plan_lists_a_joined_rooms_booking_once(blue):
    blue("add_room", room="red", seats=4)
    blue("join", room="hall", parts=["blue", "red"])
    book(blue, 540, 600, room="hall")
    assert plan(blue) == planned(entry(1, 540, 600, room="hall"))


def test_plan_tells_what_is_confirmed_and_keeps_started_bookings(blue):
    book(blue, 540, 600)
    book(blue, 600, 660)
    blue("confirm", booking=2)
    blue("now", time=700)
    assert plan(blue) == planned(
        entry(1, 540, 600), entry(2, 600, 660, confirmed=True)
    )


@pytest.mark.parametrize("fields", [{}, {"day": -1}, {"day": True}, {"day": "0"}])
def test_plan_with_a_bad_day(blue, fields):
    assert blue("plan", **fields) == refused("bad_value")
