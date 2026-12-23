import json
import subprocess
import sys
from pathlib import Path

import pytest

from booker import Booker

MAIN = str(Path(__file__).resolve().parent.parent / "main.py")
OK = {"ok": True}


def run(*commands):
    text = "".join(json.dumps(command) + "\n" for command in commands)
    done = subprocess.run(
        [sys.executable, MAIN],
        input=text, capture_output=True, text=True, check=True, timeout=10,
    )
    return [json.loads(line) for line in done.stdout.splitlines()]


def refused(code):
    return {"ok": False, "error": code}


def add(room="blue", seats=8):
    return {"do": "add_room", "room": room, "seats": seats}


def book(start=540, end=600, room="blue", person="ann", **extra):
    return {"do": "book", "room": room, "start": start, "end": end,
            "person": person, **extra}


def booked(booking, minutes):
    return {"ok": True, "booking": booking, "minutes": minutes}


def move(booking=1, room="blue", start=600, end=660):
    return {"do": "move", "booking": booking, "room": room, "start": start,
            "end": end}


def moved(minutes):
    return {"ok": True, "minutes": minutes}


def cancel(booking):
    return {"do": "cancel", "booking": booking}


def bookings(room="blue", **extra):
    return {"do": "bookings", "room": room, **extra}


def entry(booking, start, end, person="ann", people=1):
    return {"booking": booking, "start": start, "end": end, "person": person,
            "people": people}


def rooms(**extra):
    return {"do": "rooms", **extra}


def room_entry(room, seats):
    return {"room": room, "seats": seats}


def set_hours(opening=480, closing=1080):
    return {"do": "set_hours", "open": opening, "close": closing}


def hours_before(opening, closing):
    return {"ok": True, "before": {"open": opening, "close": closing}}


def last_answer(*commands):
    return run(add(), book(), *commands)[-1]


def test_each_line_is_answered_before_the_next_is_read():
    with subprocess.Popen(
        [sys.executable, MAIN],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    ) as process:
        for expected in (OK, refused("exists")):
            process.stdin.write(json.dumps(add()) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == expected
        process.stdin.close()


def test_bookings_are_numbered_and_sorted_by_start():
    answers = run(add(), book(700, 800, person="bob"), book(0, 100),
                  bookings())
    assert answers[1:] == [
        booked(1, 100),
        booked(2, 100),
        {"ok": True, "bookings": [entry(2, 0, 100),
                                  entry(1, 700, 800, "bob")]},
    ]


def test_bookings_of_other_rooms_are_apart():
    answers = run(add(), add("red"), book(), book(room="red"), bookings("red"))
    assert answers[-1] == {"ok": True, "bookings": [entry(2, 540, 600)]}


@pytest.mark.parametrize("start, end", [(480, 540), (600, 660)])
def test_bookings_may_touch(start, end):
    assert last_answer(book(start, end)) == booked(2, 120)


@pytest.mark.parametrize("start, end", [
    (540, 600), (500, 541), (599, 700), (550, 560), (500, 700),
])
def test_bookings_may_not_overlap(start, end):
    assert last_answer(book(start, end)) == refused("taken")


def test_cancel_frees_the_time_and_numbers_are_not_reused():
    answers = run(add(), book(), cancel(1), bookings(), book(), cancel(1))
    assert answers[2:] == [
        OK,
        {"ok": True, "bookings": []},
        booked(2, 60),
        refused("unknown_booking"),
    ]


@pytest.mark.parametrize("number", [2, 0, -1, 1.5, "1", [1], None])
def test_cancel_of_unknown_booking(number):
    assert last_answer(cancel(number)) == refused("unknown_booking")


@pytest.mark.parametrize("start, end", [
    (-1, 10), (10, 10), (10, 9), (1.5, 10), (0, 10.5), ("0", 10), (0, None),
])
def test_bad_times(start, end):
    assert last_answer(book(start, end)) == refused("bad_value")


def test_room_names_are_trimmed_when_made():
    answers = run(add("  blue \t"), add("blue"), bookings(), bookings(" blue"))
    assert answers == [OK, refused("exists"), {"ok": True, "bookings": []},
                       refused("unknown_room")]


@pytest.mark.parametrize("name, expected", [
    ("", refused("bad_value")),
    ("   ", refused("bad_value")),
    ("a" * 13, refused("bad_value")),
    ("a" * 12, OK),
    ("  " + "a" * 12 + "  ", OK),
])
def test_room_name_length(name, expected):
    assert run(add(name)) == [expected]


@pytest.mark.parametrize("first, numbers", [(1, [2]), (2, [2, 1]), (9, [2, 1])])
def test_first_shortens_the_list(first, numbers):
    answer = run(add(), book(), book(0, 10), bookings(first=first))[-1]
    assert answer["ok"] is True
    assert [e["booking"] for e in answer["bookings"]] == numbers


@pytest.mark.parametrize("first", [0, -1, 1.5, "1", None])
def test_bad_first(first):
    assert last_answer(bookings(first=first)) == refused("bad_value")


@pytest.mark.parametrize("command, code", [
    ({"do": "dance", "first": 0}, "unknown_command"),
    ({"do": ["book"]}, "unknown_command"),
    (bookings("red", first=0), "bad_value"),
    (book(5, 5, room="red"), "bad_value"),
    (book(room="red"), "unknown_room"),
    (bookings("red"), "unknown_room"),
])
def test_errors_and_their_order(command, code):
    assert last_answer(command) == refused(code)


@pytest.mark.parametrize("seats", [0, -1, 1.5, "8", None, True])
def test_bad_seats(seats):
    assert run(add(seats=seats), rooms()) == [
        refused("bad_value"), {"ok": True, "rooms": []},
    ]


def test_seats_are_required():
    assert run({"do": "add_room", "room": "blue"}) == [refused("bad_value")]


def test_bad_seats_come_before_exists():
    assert last_answer(add(seats=0)) == refused("bad_value")


@pytest.mark.parametrize("people", [0, -1, 1.5, "2", None, True])
def test_bad_people(people):
    command = book(room="red", people=people)
    assert last_answer(command) == refused("bad_value")


@pytest.mark.parametrize("people, expected", [
    (1, booked(1, 60)),
    (8, booked(1, 60)),
    (9, refused("too_small")),
])
def test_people_must_fit_the_seats(people, expected):
    assert run(add(), book(people=people))[-1] == expected


def test_unknown_room_comes_before_too_small():
    assert last_answer(book(room="red", people=99)) == refused("unknown_room")


def test_too_small_comes_before_taken_and_uses_no_number():
    answers = run(add(), book(), book(people=9), book(600, 660))
    assert answers[2:] == [refused("too_small"), booked(2, 120)]


def test_bookings_list_people():
    answer = run(add(), book(people=3), bookings())[-1]
    assert answer == {"ok": True,
                      "bookings": [entry(1, 540, 600, people=3)]}


def test_rooms_are_sorted_by_most_seats_then_name():
    answer = run(add("red", 8), add("tan", 2), add("blue", 8),
                 add("ash", 10), rooms())[-1]
    assert answer == {"ok": True, "rooms": [
        room_entry("ash", 10), room_entry("blue", 8),
        room_entry("red", 8), room_entry("tan", 2),
    ]}


def test_first_shortens_the_rooms():
    answer = run(add("tan", 2), add("red", 8), rooms(first=1))[-1]
    assert answer == {"ok": True, "rooms": [room_entry("red", 8)]}


def test_bad_first_for_rooms():
    assert run(rooms(first=0)) == [refused("bad_value")]


@pytest.mark.parametrize("command, expected", [
    (book(False, 10), refused("bad_value")),
    (bookings(first=True), refused("bad_value")),
    (cancel(True), refused("unknown_booking")),
])
def test_true_and_false_are_not_numbers(command, expected):
    assert last_answer(command) == expected


DAY = 1440


@pytest.mark.parametrize("start, end", [
    (0, DAY), (DAY - 1, DAY), (DAY, DAY + 1), (3 * DAY, 4 * DAY),
])
def test_at_the_start_a_whole_day_can_be_booked(start, end):
    assert run(add(), book(start, end))[-1] == booked(1, end - start)


@pytest.mark.parametrize("start, end", [
    (DAY - 1, DAY + 1), (0, DAY + 1), (100, 2 * DAY),
])
def test_a_booking_lies_within_one_day(start, end):
    assert run(add(), book(start, end))[-1] == refused("outside_hours")


@pytest.mark.parametrize("day", [0, 2])
@pytest.mark.parametrize("start, end, inside", [
    (480, 1080, True), (480, 481, True), (1079, 1080, True),
    (479, 540, False), (1020, 1081, False), (0, 60, False),
    (1080, 1140, False),
])
def test_a_booking_lies_within_the_hours_of_its_day(day, start, end, inside):
    command = book(day * DAY + start, day * DAY + end)
    expected = booked(1, end - start) if inside else refused(
        "outside_hours")
    assert run(add(), set_hours(), command)[-1] == expected


def test_set_hours_answers_with_the_hours_before():
    answers = run(set_hours(), set_hours(0, 1), set_hours(1439, DAY),
                  set_hours())
    assert answers == [
        hours_before(0, DAY), hours_before(480, 1080),
        hours_before(0, 1), hours_before(1439, DAY),
    ]


@pytest.mark.parametrize("command", [
    set_hours(-1, 100), set_hours(100, 100), set_hours(101, 100),
    set_hours(0, DAY + 1), set_hours(1.5, 100), set_hours(0, 100.0),
    set_hours("0", 100), set_hours(False, 100), set_hours(0, True),
    set_hours(None, 100), {"do": "set_hours", "open": 0},
    {"do": "set_hours", "close": 100},
])
def test_bad_hours_change_nothing(command):
    answers = run(set_hours(), command, set_hours())
    assert answers[1:] == [refused("bad_value"), hours_before(480, 1080)]


def test_bookings_stay_when_the_hours_change():
    answers = run(add(), book(0, 60), set_hours(), bookings(), book(0, 60),
                  cancel(1))
    assert answers[3:] == [
        {"ok": True, "bookings": [entry(1, 0, 60)]},
        refused("outside_hours"),
        OK,
    ]


@pytest.mark.parametrize("command, code", [
    (book(0, 60, people=9), "too_small"),
    (book(0, 60), "outside_hours"),
])
def test_order_of_outside_hours(command, code):
    answers = run(add(), book(0, 60), set_hours(), command)
    assert answers[-1] == refused(code)


def test_a_refused_time_uses_no_number():
    answers = run(add(), set_hours(), book(0, 60), book())
    assert answers[-1] == booked(1, 60)


def test_move_gives_a_new_place_and_time_and_keeps_the_rest():
    answers = run(add(), add("red"), book(people=3), move(1, "red", 700, 800),
                  bookings(), bookings("red"))
    assert answers[3:] == [
        moved(100),
        {"ok": True, "bookings": []},
        {"ok": True, "bookings": [entry(1, 700, 800, people=3)]},
    ]


@pytest.mark.parametrize("start, end", [(540, 600), (570, 630), (500, 700)])
def test_the_own_old_time_is_no_obstacle(start, end):
    assert last_answer(move(start=start, end=end)) == moved(end - start)


def test_move_frees_the_old_time_and_uses_no_number():
    answers = run(add(), book(), move(), book())
    assert answers[2:] == [moved(60), booked(2, 120)]


@pytest.mark.parametrize("command, code", [
    (move(9, "red", 5, 5), "bad_value"),
    (move(start=1.5), "bad_value"),
    (move(start=True), "bad_value"),
    (move(9, "green"), "unknown_room"),
    (move(9, "tiny"), "unknown_booking"),
    (move(True), "unknown_booking"),
    (move("1"), "unknown_booking"),
    (move(room="tiny", start=0, end=60), "too_small"),
    (move(room="red", start=0, end=60), "outside_hours"),
    (move(start=DAY - 1, end=DAY + 1), "outside_hours"),
    (move(room="red"), "taken"),
])
def test_a_refused_move_changes_nothing(command, code):
    answers = run(
        add(), add("red"), add("tiny", 1), set_hours(),
        book(people=2), book(room="red", start=600, end=660, person="bob"),
        command, bookings(), bookings("red"), bookings("tiny"),
    )
    assert answers[-4:] == [
        refused(code),
        {"ok": True, "bookings": [entry(1, 540, 600, people=2)]},
        {"ok": True, "bookings": [entry(2, 600, 660, "bob")]},
        {"ok": True, "bookings": []},
    ]


def test_move_of_a_cancelled_booking():
    assert last_answer(cancel(1), move()) == refused("unknown_booking")


def test_minutes_count_all_bookings_of_the_person_only():
    answers = run(
        add(), add("red"), book(0, 10), book(0, 500, "red", "bob"),
        book(DAY, DAY + 20, "red"), move(1, start=100, end=130),
        cancel(3), book(200, 205),
    )
    assert answers[2:] == [
        booked(1, 10), booked(2, 500), booked(3, 30), moved(50), OK,
        booked(4, 35),
    ]


def set_gap(minutes=15, room="blue"):
    return {"do": "set_gap", "room": room, "minutes": minutes}


def gap_before(minutes):
    return {"ok": True, "before": minutes}


def test_set_gap_answers_with_the_gap_before_of_that_room():
    answers = run(add(), add("red"), set_gap(15), set_gap(30, "red"),
                  set_gap(0), set_gap(5), set_gap(5, "red"))
    assert answers[2:] == [
        gap_before(0), gap_before(0), gap_before(15), gap_before(0),
        gap_before(30),
    ]


@pytest.mark.parametrize("minutes", [-1, 1.5, 15.0, "15", None, True, False])
def test_bad_gap_changes_nothing(minutes):
    answers = run(add(), set_gap(10), set_gap(minutes), set_gap(0))
    assert answers[2:] == [refused("bad_value"), gap_before(10)]


def test_gap_minutes_are_required():
    command = {"do": "set_gap", "room": "blue"}
    assert last_answer(command) == refused("bad_value")


@pytest.mark.parametrize("command, code", [
    (set_gap(-1, "red"), "bad_value"),
    (set_gap(15, "red"), "unknown_room"),
])
def test_errors_of_set_gap_and_their_order(command, code):
    assert last_answer(command) == refused(code)


@pytest.mark.parametrize("start, end, free", [
    (400, 525, True), (400, 526, False), (480, 540, False),
    (600, 660, False), (614, 660, False), (615, 660, True),
])
def test_a_booking_keeps_the_gap_before_and_after(start, end, free):
    expected = booked(2, 60 + end - start) if free else refused("taken")
    assert last_answer(set_gap(), book(start, end)) == expected


def test_the_gap_reaches_over_midnight():
    answers = run(add(), set_gap(), book(DAY - 60, DAY),
                  book(DAY, DAY + 60), book(DAY + 15, DAY + 60))
    assert answers[3:] == [refused("taken"), booked(2, 105)]


def test_the_gap_holds_for_its_room_only():
    answers = run(add(), add("red"), set_gap(), book(room="red"),
                  book(600, 660, room="red"))
    assert answers[-1] == booked(2, 120)


def test_a_gap_of_zero_lets_bookings_touch_again():
    answer = last_answer(set_gap(), set_gap(0), book(600, 660))
    assert answer == booked(2, 120)


def test_existing_bookings_stay_when_the_gap_is_set():
    answers = run(add(), book(), book(600, 660), set_gap(), bookings())
    assert answers[-2:] == [
        gap_before(0),
        {"ok": True, "bookings": [entry(1, 540, 600), entry(2, 600, 660)]},
    ]


@pytest.mark.parametrize("room, start, expected", [
    ("blue", 674, refused("taken")),
    ("blue", 675, moved(60)),
    ("red", 674, refused("taken")),
    ("red", 675, moved(60)),
])
def test_move_keeps_the_gap_of_the_new_room(room, start, expected):
    answers = run(
        add(), add("red"), book(600, 660, person="bob"),
        book(600, 660, "red", "cat"), book(0, 60),
        set_gap(), set_gap(15, "red"), move(3, room, start, start + 60),
    )
    assert answers[-1] == expected


def test_the_own_old_time_needs_no_gap():
    answer = last_answer(set_gap(), move(start=605, end=665))
    assert answer == moved(60)


def free(room="blue", **extra):
    return {"do": "free", "room": room, **extra}


def free_times(*stretches):
    return {"ok": True,
            "free": [{"start": start, "end": end} for start, end in stretches]}


def test_a_day_without_bookings_is_free_during_the_hours():
    answers = run(add(), free(day=0), set_hours(), free(day=0), free(day=2))
    assert answers[1] == free_times((0, DAY))
    assert answers[3:] == [
        free_times((480, 1080)),
        free_times((2 * DAY + 480, 2 * DAY + 1080)),
    ]


def test_free_times_lie_between_the_bookings_earliest_first():
    answers = run(add(), add("red"), set_hours(), book(700, 800), book(),
                  book(480, 1080, "red"), free(), free("red"))
    assert answers[-2:] == [
        free_times((480, 540), (600, 700), (800, 1080)),
        free_times(),
    ]


def test_touching_bookings_leave_no_empty_stretch():
    answers = run(add(), set_hours(), book(480, 540), book(), book(1020, 1080),
                  free())
    assert answers[-1] == free_times((600, 1020))


@pytest.mark.parametrize("gap, expected", [
    (15, free_times((480, 525), (615, 645), (735, 1080))),
    (30, free_times((480, 510), (750, 1080))),
    (40, free_times((480, 500), (760, 1080))),
])
def test_free_times_keep_the_gap(gap, expected):
    answers = run(add(), set_hours(), book(), book(660, 720), set_gap(gap),
                  free())
    assert answers[-1] == expected


def test_the_gap_reaches_into_the_free_times_of_other_days():
    answers = run(add(), book(DAY - 60, DAY), set_gap(), free(day=1),
                  set_gap(2 * DAY), free(day=1), free(day=4))
    assert answers[3] == free_times((DAY + 15, 2 * DAY))
    assert answers[5:] == [free_times(), free_times((4 * DAY, 5 * DAY))]


def test_bookings_outside_new_hours_still_block_with_their_gap():
    answers = run(add(), book(400, 470), book(1100, 1200), set_hours(),
                  set_gap(30), free())
    assert answers[-1] == free_times((500, 1070))


def test_cancel_and_move_change_the_free_times():
    answers = run(add(), set_hours(), book(), move(), free(), cancel(1),
                  free())
    assert answers[4] == free_times((480, 600), (660, 1080))
    assert answers[6] == free_times((480, 1080))


def test_exactly_the_free_stretches_can_be_booked():
    setup = [add(), book(), book(700, 800), set_hours(), set_gap()]
    stretches = run(*setup, free())[-1]["free"]
    for stretch in stretches:
        start, end = stretch["start"], stretch["end"]
        tries = [book(start - 1, end), book(start, end + 1), book(start, end)]
        answers = run(*setup, *tries)[len(setup):]
        assert [answer["ok"] for answer in answers] == [False, False, True]


def test_day_of_free_can_be_left_out():
    assert run(add(), set_hours(), free())[-1] == free_times((480, 1080))


def test_first_shortens_the_free_times():
    assert last_answer(free(first=1)) == free_times((0, 540))


@pytest.mark.parametrize("command, code", [
    (free(day=-1), "bad_value"),
    (free(day=1.5), "bad_value"),
    (free(day="0"), "bad_value"),
    (free(day=True), "bad_value"),
    (free(day=None), "bad_value"),
    (free(first=0), "bad_value"),
    (free("red", day=-1), "bad_value"),
    (free("red"), "unknown_room"),
])
def test_errors_of_free_and_their_order(command, code):
    assert last_answer(command) == refused(code)


def messages(person="ann", **extra):
    return {"do": "messages", "person": person, **extra}


def message(kind, booking=1, room="blue", start=540, end=600):
    return {"kind": kind, "booking": booking, "room": room, "start": start,
            "end": end}


def sent(*expected):
    return {"ok": True, "messages": list(expected)}


def test_a_person_nobody_heard_of_has_no_messages():
    assert last_answer(messages("zed")) == sent()


def test_booking_moving_and_cancelling_send_messages_oldest_first():
    answer = run(add(), add("red"), book(), move(1, "red", 700, 800),
                 cancel(1), messages())[-1]
    assert answer == sent(
        message("booked"),
        message("moved", room="red", start=700, end=800),
        message("cancelled", room="red", start=700, end=800),
    )


def test_each_person_gets_only_their_own_messages():
    answers = run(add(), book(), book(600, 660, person="bob"), cancel(1),
                  messages("bob"))
    assert answers[-1] == sent(message("booked", 2, start=600, end=660))


def test_a_move_to_the_same_place_and_time_sends_a_message():
    answer = last_answer(move(start=540, end=600), messages())
    assert answer == sent(message("booked"), message("moved"))


@pytest.mark.parametrize("command", [
    book(), book(people=9), move(9), move(room="red"), cancel(9),
])
def test_refused_commands_send_no_message(command):
    assert last_answer(command, messages()) == sent(message("booked"))


@pytest.mark.parametrize("person", [7, None, ["ann"], {"name": "ann"}])
def test_a_person_may_be_any_json_value(person):
    answer = run(add(), book(person=person), messages(person))[-1]
    assert answer == sent(message("booked"))


def test_first_shortens_the_messages():
    assert last_answer(cancel(1), messages(first=1)) == sent(
        message("booked"))


def test_bad_first_for_messages():
    assert run(messages(first=0)) == [refused("bad_value")]


def test_messages_of_one_command_follow_the_booking_numbers():
    booker = Booker()
    for command in (add(), book(), book(600, 660)):
        booker.answer(command)

    def cancel_latest_first(command):
        booker.end_booking(2)
        booker.end_booking(1)
        return {}

    booker.writers["cancel_all"] = cancel_latest_first
    booker.answer({"do": "cancel_all"})
    assert booker.answer(messages())["messages"][2:] == [
        message("cancelled"),
        message("cancelled", 2, start=600, end=660),
    ]


def book_series(every=7, times=3, start=540, end=600, **extra):
    return {**book(start, end, **extra), "do": "book_series",
            "every": every, "times": times}


def cancel_series(series=1):
    return {"do": "cancel_series", "series": series}


def series_booked(series, numbers, minutes):
    return {"ok": True, "series": series, "bookings": numbers,
            "minutes": minutes}


def cancelled(count):
    return {"ok": True, "cancelled": count}


def weekly(number, week, **extra):
    shift = week * 7 * DAY
    return entry(number, 540 + shift, 600 + shift, **extra)


def test_a_series_books_the_same_time_every_so_many_days():
    answers = run(add(), book(0, 10), book_series(people=2), bookings())
    assert answers[2:] == [
        series_booked(1, [2, 3, 4], 190),
        {"ok": True, "bookings": [
            entry(1, 0, 10), weekly(2, 0, people=2),
            weekly(3, 1, people=2), weekly(4, 2, people=2),
        ]},
    ]


def test_people_of_a_series_can_be_left_out():
    answer = run(add(), book_series(times=1), bookings())[-1]
    assert answer == {"ok": True, "bookings": [entry(1, 540, 600)]}


@pytest.mark.parametrize("field", ["every", "times", "people"])
@pytest.mark.parametrize("value", [0, -1, 1.5, "2", None, True])
def test_bad_numbers_of_a_series(field, value):
    command = {**book_series(room="red"), field: value}
    assert last_answer(command) == refused("bad_value")


@pytest.mark.parametrize("field", ["every", "times"])
def test_every_and_times_are_required(field):
    command = book_series()
    del command[field]
    assert last_answer(command) == refused("bad_value")


@pytest.mark.parametrize("setup, command, code", [
    ([], book_series(room="red", people=99), "unknown_room"),
    ([], book_series(people=9), "too_small"),
    ([set_hours()], book_series(start=0, end=60), "outside_hours"),
    ([book(7 * DAY + 540, 7 * DAY + 600)], book_series(), "taken"),
    ([set_gap(DAY)], book_series(every=1), "taken"),
])
def test_a_refused_series_books_nothing(setup, command, code):
    before = [add(), *setup]
    answers = run(*before, bookings(), messages(), command, bookings(),
                  messages())
    listed, told, answer, listed_after, told_after = answers[-5:]
    assert answer == refused(code)
    assert (listed_after, told_after) == (listed, told)


def test_a_refused_series_uses_no_numbers():
    answers = run(add(), book(7 * DAY + 540, 7 * DAY + 600), book_series(),
                  book_series(times=1))
    assert answers[-1] == series_booked(1, [2], 120)


@pytest.mark.parametrize("gap, expected", [
    (DAY - 60, series_booked(1, [1, 2], 120)),
    (DAY - 59, refused("taken")),
])
def test_the_bookings_of_a_series_keep_the_gap(gap, expected):
    answers = run(add(), set_gap(gap), book_series(every=1, times=2))
    assert answers[-1] == expected


def test_the_first_refused_booking_gives_the_error():
    blocker = book(DAY + 540, DAY + 600)
    answers = run(add(), blocker, set_hours(), book_series(every=1))
    assert answers[-1] == refused("taken")


def test_cancel_series_cancels_what_still_exists():
    answers = run(add(), book_series(), book_series(start=700, end=800),
                  cancel(2), move(3, start=900, end=960), cancel_series(),
                  bookings(), cancel_series(), cancel_series(2))
    assert answers[5] == cancelled(2)
    assert [e["booking"] for e in answers[6]["bookings"]] == [4, 5, 6]
    assert answers[7:] == [refused("unknown_series"), cancelled(3)]


def test_a_series_with_no_booking_left_is_unknown():
    answers = run(add(), book_series(times=1), cancel(1), cancel_series())
    assert answers[-1] == refused("unknown_series")


@pytest.mark.parametrize("series", [2, 0, -1, 1.0, True, "1", [1], None])
def test_cancel_of_unknown_series(series):
    answers = run(add(), book(), book_series(start=700, end=800),
                  cancel_series(series))
    assert answers[-1] == refused("unknown_series")


def test_a_series_sends_a_message_for_each_booking():
    answer = run(add(), book_series(every=1, times=2), cancel_series(),
                 messages())[-1]
    later = {"start": DAY + 540, "end": DAY + 600}
    assert answer == sent(
        message("booked"), message("booked", 2, **later),
        message("cancelled"), message("cancelled", 2, **later),
    )


WEEK = 7 * DAY


def set_quota(minutes=120, person="ann"):
    return {"do": "set_quota", "person": person, "minutes": minutes}


def quota_before(minutes):
    return {"ok": True, "before": minutes}


def test_set_quota_answers_with_the_quota_before_of_that_person():
    answers = run(set_quota(300), set_quota(60, "bob"), set_quota(0),
                  set_quota(None), set_quota(5), set_quota(None, "bob"))
    assert answers == [
        quota_before(None), quota_before(None), quota_before(300),
        quota_before(0), quota_before(None), quota_before(60),
    ]


@pytest.mark.parametrize("minutes", [-1, 1.5, 60.0, "60", True, False, []])
def test_bad_quota_changes_nothing(minutes):
    answers = run(set_quota(10), set_quota(minutes), set_quota(0))
    assert answers[1:] == [refused("bad_value"), quota_before(10)]


def test_quota_minutes_are_required():
    command = {"do": "set_quota", "person": "ann"}
    answers = run(set_quota(10), command, set_quota(0))
    assert answers[1:] == [refused("bad_value"), quota_before(10)]


@pytest.mark.parametrize("end, expected", [
    (660, booked(2, 120)),
    (661, refused("over_quota")),
])
def test_a_quota_can_be_filled_but_not_passed(end, expected):
    assert last_answer(set_quota(), book(600, end)) == expected


def test_the_quota_counts_all_rooms_of_that_person_only():
    answers = run(add(), add("red"), set_quota(), book(), book(room="red"),
                  book(700, 701), book(700, 800, person="bob"))
    assert answers[-3:] == [
        booked(2, 120), refused("over_quota"), booked(3, 100),
    ]


@pytest.mark.parametrize("start, expected", [
    (WEEK - 60, refused("over_quota")),
    (WEEK, booked(2, 120)),
])
def test_the_quota_holds_for_each_week(start, expected):
    command = book(start, start + 60)
    assert last_answer(set_quota(60), command) == expected


def test_no_quota_again_lifts_the_limit():
    answer = last_answer(set_quota(0), set_quota(None), book(600, 660))
    assert answer == booked(2, 120)


def test_existing_bookings_stay_when_the_quota_changes():
    answers = run(add(), book(), set_quota(0), bookings())
    assert answers[-1] == {"ok": True, "bookings": [entry(1, 540, 600)]}


@pytest.mark.parametrize("command, expected", [
    (move(start=700, end=760), moved(60)),
    (move(start=700, end=761), refused("over_quota")),
    (move(start=WEEK, end=WEEK + 60), moved(60)),
])
def test_a_moved_booking_counts_only_in_its_new_time(command, expected):
    assert last_answer(set_quota(60), command) == expected


def test_a_move_into_a_full_week_is_refused():
    answers = run(add(), book(), book(WEEK, WEEK + 60), set_quota(60),
                  move(2), bookings())
    assert answers[-2] == refused("over_quota")
    assert answers[-1]["bookings"][1] == entry(2, WEEK, WEEK + 60)


@pytest.mark.parametrize("every, expected", [
    (1, refused("over_quota")),
    (7, series_booked(1, [1, 2, 3], 180)),
])
def test_the_bookings_of_a_series_count_together(every, expected):
    answers = run(add(), set_quota(), book_series(every=every))
    assert answers[-1] == expected


@pytest.mark.parametrize("command, code", [
    (book(people=9), "too_small"),
    (book(0, 60), "outside_hours"),
    (book(), "over_quota"),
])
def test_order_of_over_quota(command, code):
    answer = last_answer(set_hours(), set_quota(0), command)
    assert answer == refused(code)


def test_a_person_with_a_quota_may_be_any_json_value():
    person = {"name": ["ann"]}
    answers = run(add(), set_quota(0, person), book(person=person), book())
    assert answers[-2:] == [refused("over_quota"), booked(1, 60)]


def test_over_quota_comes_before_taken():
    assert last_answer(set_quota(60), book()) == refused("over_quota")


def wait(start=540, end=600, room="blue", person="bob", **extra):
    return book(start, end, room, person, wait=True, **extra)


def queued(number):
    return {"ok": True, "waiting": number}


def waiting(room="blue", **extra):
    return {"do": "waiting", "room": room, **extra}


def cancel_waiting(number=1):
    return {"do": "cancel_waiting", "waiting": number}


def waiting_entry(number, start=540, end=600, person="bob", people=1):
    return {"waiting": number, "start": start, "end": end, "person": person,
            "people": people}


def waiting_list(*entries):
    return {"ok": True, "waiting": list(entries)}


def listed(*entries):
    return {"ok": True, "bookings": list(entries)}


def test_a_taken_booking_can_wait():
    answers = run(add(), book(), wait(people=2), wait(550, 560), waiting(),
                  bookings())
    assert answers[2:] == [
        queued(1),
        queued(2),
        waiting_list(waiting_entry(2, 550, 560),
                     waiting_entry(1, people=2)),
        listed(entry(1, 540, 600)),
    ]


def test_a_free_time_is_booked_at_once_despite_wait():
    assert run(add(), wait())[-1] == booked(1, 60)


@pytest.mark.parametrize("value", [False, None, 1, "true"])
def test_only_true_makes_a_booking_wait(value):
    assert last_answer(book(wait=value)) == refused("taken")


@pytest.mark.parametrize("command, code", [
    (wait(5, 5), "bad_value"),
    (wait(room="red"), "unknown_room"),
    (wait(people=9), "too_small"),
    (wait(0, 60), "outside_hours"),
    (wait(), "over_quota"),
])
def test_other_errors_refuse_a_waiting_booking(command, code):
    answers = run(add(), book(), set_hours(), set_quota(0, "bob"), command,
                  waiting())
    assert answers[-2:] == [refused(code), waiting_list()]


@pytest.mark.parametrize("command", [cancel(1), move()])
def test_a_freed_time_books_the_waiting_request(command):
    answers = run(add(), book(), wait(), command, waiting(), messages("bob"))
    assert "waiting" not in answers[3]
    assert answers[4:] == [waiting_list(), sent(message("booked", 2))]


def test_waiting_requests_are_tried_in_the_order_of_their_numbers():
    answers = run(add(), book(), wait(), wait(person="cat"), cancel(1),
                  bookings(), waiting())
    assert answers[-2:] == [
        listed(entry(2, 540, 600, "bob")),
        waiting_list(waiting_entry(2, person="cat")),
    ]


def test_cancel_series_books_every_request_that_now_fits():
    answers = run(add(), book_series(every=1, times=2), wait(),
                  wait(DAY + 540, DAY + 600), cancel_series(), bookings())
    assert answers[-1] == listed(
        entry(3, 540, 600, "bob"), entry(4, DAY + 540, DAY + 600, "bob"))


@pytest.mark.parametrize("block, unblock", [
    (set_hours(600, 700), set_hours(0, DAY)),
    (set_quota(0, "bob"), set_quota(None, "bob")),
])
def test_a_request_waits_until_all_rules_allow_it(block, unblock):
    answers = run(add(), book(), wait(), block, cancel(1), waiting(), unblock,
                  bookings())
    assert answers[-3] == waiting_list(waiting_entry(1))
    assert answers[-1] == listed(entry(2, 540, 600, "bob"))


def test_a_smaller_gap_books_the_waiting_request():
    answers = run(add(), set_gap(60), book(), wait(600, 660), set_gap(0),
                  bookings())
    assert answers[-1] == listed(
        entry(1, 540, 600), entry(2, 600, 660, "bob"))


@pytest.mark.parametrize("command, tried", [
    (rooms(), True), (rooms(first=0), False),
])
def test_requests_are_tried_after_every_accepted_command_only(command, tried):
    booker = Booker()
    for setup in (add(), book(), wait()):
        booker.answer(setup)
    # Frees the time without a command.
    del booker.bookings[1]
    booker.answer(command)
    assert (not booker.waiting) is tried
    assert len(booker.messages) == (2 if tried else 1)


def test_cancelled_requests_end_and_numbers_are_not_reused():
    answers = run(add(), book(), wait(), cancel_waiting(), cancel_waiting(),
                  wait(), cancel(1), cancel_waiting(2), waiting())
    assert answers[3:] == [
        OK,
        refused("unknown_waiting"),
        queued(2),
        OK,
        refused("unknown_waiting"),
        waiting_list(),
    ]


@pytest.mark.parametrize("number", [2, 0, 1.0, True, "1", [1], None])
def test_cancel_of_unknown_waiting(number):
    answers = run(add(), book(), wait(), cancel_waiting(number))
    assert answers[-1] == refused("unknown_waiting")


def test_waiting_lists_one_room_and_takes_first():
    answers = run(add(), add("red"), book(), book(room="red"), wait(),
                  wait(room="red"), wait(), waiting(first=1), waiting("tan"),
                  waiting(first=0))
    assert answers[-3:] == [
        waiting_list(waiting_entry(3)),
        refused("unknown_room"),
        refused("bad_value"),
    ]


def block(start=540, end=600, room="blue"):
    return {"do": "block", "room": room, "start": start, "end": end}


def unblock(number=1):
    return {"do": "unblock", "block": number}


def blocks(room="blue", **extra):
    return {"do": "blocks", "room": room, **extra}


def made_block(number):
    return {"ok": True, "block": number}


def block_list(*entries):
    return {"ok": True, "blocks": [
        {"block": number, "start": start, "end": end}
        for number, start, end in entries
    ]}


def test_blocks_are_numbered_and_listed_highest_first_by_room():
    answers = run(add(), add("red"), block(600, 720), block(room="red"),
                  block(0, 3 * DAY), blocks(), blocks(first=1))
    assert answers[2:] == [
        made_block(1), made_block(2), made_block(3),
        block_list((3, 0, 3 * DAY), (1, 600, 720)),
        block_list((3, 0, 3 * DAY)),
    ]


def test_unblock_ends_a_block_and_numbers_are_not_reused():
    answers = run(add(), block(), unblock(), unblock(), blocks(), book(),
                  block(700, 800))
    assert answers[2:] == [
        OK, refused("unknown_block"), block_list(), booked(1, 60),
        made_block(2),
    ]


@pytest.mark.parametrize("number", [2, 0, 1.0, True, "1", [1], None])
def test_unblock_of_unknown_block(number):
    assert run(add(), block(), unblock(number))[-1] == refused(
        "unknown_block")


@pytest.mark.parametrize("command, code", [
    (block(5, 5, room="red"), "bad_value"),
    (block(1.5, 10), "bad_value"),
    (block(-1, 10), "bad_value"),
    (block(room="red"), "unknown_room"),
    (blocks("red", first=0), "bad_value"),
    (blocks("red"), "unknown_room"),
])
def test_errors_of_blocks_and_their_order(command, code):
    assert last_answer(command) == refused(code)


def test_a_block_cancels_exactly_the_overlapping_bookings_of_its_room():
    answers = run(
        add(), add("red"), set_gap(30), book(400, 500), book(550, 560),
        book(700, 800), book(room="red"), block(500, 700), bookings(),
        bookings("red"), messages(),
    )
    assert answers[-3] == listed(entry(1, 400, 500), entry(3, 700, 800))
    assert answers[-2] == listed(entry(4, 540, 600))
    assert answers[-1]["messages"][-1] == message(
        "cancelled", 2, start=550, end=560)


@pytest.mark.parametrize("start, end, expected", [
    (480, 540, booked(1, 60)),
    (600, 660, booked(1, 60)),
    (480, 541, refused("blocked")),
    (599, 660, refused("blocked")),
])
def test_bookings_may_touch_but_not_overlap_a_block(start, end, expected):
    answers = run(add(), block(), book(start, end))
    assert answers[-1] == expected


@pytest.mark.parametrize("command", [
    book(wait=True), book_series(every=1), move(start=540, end=600),
])
def test_no_command_books_into_a_block(command):
    answers = run(add(), book(700, 760), block(), command, waiting(),
                  bookings())
    assert answers[-3:] == [
        refused("blocked"), waiting_list(), listed(entry(1, 700, 760)),
    ]


@pytest.mark.parametrize("setup, command, code", [
    ([set_hours()], book(0, 60), "outside_hours"),
    ([set_quota(0)], book(), "blocked"),
])
def test_order_of_blocked(setup, command, code):
    answers = run(add(), block(0, DAY), *setup, command)
    assert answers[-1] == refused(code)


@pytest.mark.parametrize("start, end, expected", [
    (450, 510, booked(1, 60)),
    (630, 690, booked(1, 60)),
    (451, 511, refused("blocked")),
    (629, 689, refused("blocked")),
])
def test_a_booking_keeps_the_gap_before_and_after_a_block(start, end,
                                                          expected):
    answers = run(add(), set_gap(30), block(), book(start, end))
    assert answers[-1] == expected


def test_the_gap_to_a_block_reaches_over_midnight():
    answers = run(add(), set_gap(30), block(DAY, DAY + 60),
                  book(DAY - 60, DAY - 29), book(DAY - 60, DAY - 30))
    assert answers[-2:] == [refused("blocked"), booked(1, 30)]


def test_bookings_in_the_gap_of_a_block_stay():
    answers = run(add(), set_gap(30), book(480, 540), book(600, 660),
                  block(), bookings(), set_gap(60), bookings())
    kept = listed(entry(1, 480, 540), entry(2, 600, 660))
    assert [answers[-3], answers[-1]] == [kept, kept]


@pytest.mark.parametrize("command", [
    book(600, 660, wait=True),
    book_series(every=1, start=600, end=660),
    move(start=600, end=660),
    move(start=480, end=540),
])
def test_no_command_books_into_the_gap_of_a_block(command):
    answers = run(add(), book(700, 760), block(), set_gap(30), command,
                  waiting(), bookings())
    assert answers[-3:] == [
        refused("blocked"), waiting_list(), listed(entry(1, 700, 760)),
    ]


def test_a_swap_keeps_the_gap_to_blocks():
    answers = run(add(), add("red"), block(), book(600, 660),
                  book(700, 760, "red"), set_gap(30), swap(1, 2))
    assert answers[-1] == refused("blocked")


def test_a_waiting_request_waits_while_it_is_in_the_gap_of_a_block():
    answers = run(add(), book(), wait(), block(600, 700), set_gap(30),
                  cancel(1), waiting(), set_gap(0), waiting(), bookings())
    assert answers[-4] == waiting_list(waiting_entry(1))
    assert answers[-2:] == [
        waiting_list(), listed(entry(2, 540, 600, "bob")),
    ]


@pytest.mark.parametrize("hall_gap, blue_gap", [(30, 10), (10, 30)])
@pytest.mark.parametrize("blocked, other", [
    ("hall", "blue"), ("blue", "hall"),
])
def test_the_larger_gap_to_a_block_is_kept(hall_gap, blue_gap, blocked,
                                           other):
    answers = join_answers(
        set_gap(hall_gap, "hall"), set_gap(blue_gap), block(room=blocked),
        book(629, 700, other), book(630, 700, other))
    assert answers[-2:] == [refused("blocked"), booked(1, 70)]


def test_blocked_comes_before_taken_in_the_gap_of_a_block():
    answers = run(add(), set_gap(30), book(620, 680), block(), book(610, 640))
    assert answers[-1] == refused("blocked")


def test_free_times_keep_the_gap_to_blocks():
    answers = run(add(), set_gap(30), block(600, 720), block(DAY - 10, DAY + 5),
                  free(), free(day=1))
    assert answers[-2:] == [
        free_times((0, 570), (750, DAY - 40)),
        free_times((DAY + 35, 2 * DAY)),
    ]


def test_a_waiting_request_waits_for_the_block_to_end():
    answers = run(add(), book(), wait(), block(), waiting(), unblock(),
                  bookings())
    assert answers[-3] == waiting_list(waiting_entry(1))
    assert answers[-1] == listed(entry(2, 540, 600, "bob"))


def test_bookings_cancelled_by_a_block_let_waiting_requests_in():
    answers = run(add(), book(500, 600), wait(500, 540), block(560, 700),
                  bookings())
    assert answers[-1] == listed(entry(2, 500, 540, "bob"))


def remove_room(room="blue"):
    return {"do": "remove_room", "room": room}


def test_a_removed_room_is_unknown_and_not_listed():
    answers = run(add(), add("red"), remove_room(), rooms(), bookings(),
                  book(), remove_room())
    assert answers[2:] == [
        OK,
        {"ok": True, "rooms": [room_entry("red", 8)]},
        refused("unknown_room"),
        refused("unknown_room"),
        refused("unknown_room"),
    ]


@pytest.mark.parametrize("room", ["red", " blue"])
def test_remove_of_unknown_room_changes_nothing(room):
    answers = run(add(), book(), remove_room(room), bookings())
    assert answers[-2:] == [
        refused("unknown_room"), listed(entry(1, 540, 600)),
    ]


def test_removing_a_room_cancels_its_bookings_only():
    answers = run(
        add(), add("red"), book(700, 800), book(), book(room="red"),
        remove_room(), bookings("red"), messages(), cancel(1), cancel(2),
    )
    assert answers[-5] == OK
    assert answers[-4] == listed(entry(3, 540, 600))
    assert answers[-3]["messages"][3:] == [
        message("cancelled", 1, start=700, end=800),
        message("cancelled", 2),
    ]
    assert answers[-2:] == [refused("unknown_booking")] * 2


def test_removing_a_room_cancels_only_its_part_of_a_series():
    answers = run(add(), add("red"), book_series(every=1, times=2),
                  move(2, "red"), remove_room(), cancel_series())
    assert answers[-1] == cancelled(1)


def test_removing_a_room_ends_its_waiting_requests_and_blocks_only():
    answers = run(
        add(), add("red"), book(), book(room="red"), wait(), wait(room="red"),
        block(700, 800), block(700, 800, "red"), remove_room(),
        cancel_waiting(1), unblock(1), waiting("red"), blocks("red"),
    )
    assert answers[-4:] == [
        refused("unknown_waiting"),
        refused("unknown_block"),
        waiting_list(waiting_entry(2)),
        block_list((2, 700, 800)),
    ]


def test_a_new_room_of_the_same_name_has_nothing_of_the_old_one():
    answers = run(
        add(), set_gap(30), book(), wait(), block(700, 800), remove_room(),
        add(seats=2), bookings(), waiting(), blocks(), free(), set_gap(0),
        messages("bob"),
    )
    assert answers[-7:] == [
        OK,
        listed(),
        waiting_list(),
        block_list(),
        free_times((0, DAY)),
        gap_before(0),
        sent(),
    ]


def test_the_quota_freed_by_removing_a_room_lets_a_request_in():
    answers = run(
        add(), add("red"), book(person="cat", room="red"),
        book(700, 760, person="bob"), set_quota(60, "bob"),
        set_quota(None, "bob"), wait(room="red"), set_quota(60, "bob"),
        cancel(1), bookings("red"), remove_room(), bookings("red"),
    )
    assert answers[-3] == listed()
    assert answers[-1] == listed(entry(3, 540, 600, "bob"))


def swap(first=1, second=2):
    return {"do": "swap", "first": first, "second": second}


def test_swap_exchanges_rooms_and_times_and_keeps_the_rest():
    answers = run(
        add(), add("red"), book(people=3),
        book(700, 800, "red", "bob", people=2), swap(), bookings(),
        bookings("red"), messages(), messages("bob"),
    )
    assert answers[4:] == [
        moved(160),
        listed(entry(2, 540, 600, "bob", people=2)),
        listed(entry(1, 700, 800, people=3)),
        sent(message("booked"),
             message("moved", room="red", start=700, end=800)),
        sent(message("booked", 2, room="red", start=700, end=800),
             message("moved", 2)),
    ]


def test_swap_counts_the_minutes_of_one_person_once():
    assert last_answer(book(700, 800), swap()) == moved(160)


def test_the_old_places_are_no_obstacle_for_a_swap():
    answers = run(add(), book(540, 600), book(600, 720, person="bob"), swap(),
                  bookings())
    assert answers[-2:] == [
        moved(180),
        listed(entry(2, 540, 600, "bob"), entry(1, 600, 720)),
    ]


@pytest.mark.parametrize("command, code", [
    (swap(1, 1), "bad_value"),
    (swap(9, 9), "bad_value"),
    (swap(1, 9), "unknown_booking"),
    (swap(9, 1), "unknown_booking"),
    (swap(1, True), "unknown_booking"),
    (swap(1, 1.0), "unknown_booking"),
    (swap("1", 2), "unknown_booking"),
])
def test_errors_of_swap_and_their_order(command, code):
    assert last_answer(command) == refused(code)


@pytest.mark.parametrize("setup, code", [
    ([set_hours(600, 1080)], "outside_hours"),
    ([set_quota(0, "bob")], "over_quota"),
    ([set_gap(101)], "taken"),
])
@pytest.mark.parametrize("command", [swap(1, 2), swap(2, 1)])
def test_a_refused_swap_changes_nothing(setup, code, command):
    before = [add(), book(), book(700, 800, person="bob"), *setup,
              bookings(), messages(), messages("bob")]
    answers = run(*before, command, bookings(), messages(), messages("bob"))
    assert answers[-4] == refused(code)
    assert answers[-3:] == answers[-7:-4]


@pytest.mark.parametrize("command", [swap(1, 2), swap(2, 1)])
def test_a_swap_needs_seats_for_both(command):
    answer = run(add(), add("tiny", 1), book(), book(room="tiny"),
                 book(700, 800, people=2), swap(2, 3))[-1]
    assert answer == refused("too_small")


@pytest.mark.parametrize("command", [swap(1, 2), swap(2, 1)])
def test_the_error_order_holds_over_both_places(command):
    # One new place is taken, the other too small.
    answer = run(
        add(), add("tiny", 1), book(people=2), book(700, 800, "tiny"),
        book(710, 720), set_gap(200), command,
    )[-1]
    assert answer == refused("too_small")


def test_other_bookings_and_their_gap_are_obstacles_for_a_swap():
    answers = run(add(), book(0, 60), book(200, 320), book(90, 100),
                  set_gap(40), swap(1, 2))
    assert answers[-1] == refused("taken")


def test_a_block_refuses_a_swap():
    booker = Booker()
    for command in (add(), book(), book(700, 800)):
        booker.answer(command)
    # A block ends the bookings it overlaps, so it is put in directly.
    booker.blocks[1] = {"room": "blue", "start": 750, "end": 760}
    assert booker.answer(swap()) == refused("blocked")


def test_the_new_place_in_another_room_is_no_obstacle():
    answers = run(add(), add("red"), set_gap(60), set_gap(60, "red"), book(),
                  book(room="red", person="bob"), swap())
    assert answers[-1] == moved(120)


@pytest.mark.parametrize("quota, expected", [
    (120, moved(120)),
    (119, refused("over_quota")),
])
def test_both_swapped_bookings_count_for_the_quota(quota, expected):
    assert last_answer(book(700, 760), set_quota(quota), swap()) == expected


def test_a_swap_books_the_waiting_request():
    # The places stay occupied, but bob gets a shorter booking.
    answers = run(
        add(), book(), book(700, 820, person="bob"),
        book(0, 60, person="cat"), wait(0, 60), set_quota(120, "bob"),
        cancel(3), swap(), bookings(),
    )
    assert answers[-1] == listed(
        entry(4, 0, 60, "bob"), entry(2, 540, 600, "bob"),
        entry(1, 700, 820))


def test_swapped_bookings_stay_in_their_series():
    answers = run(add(), book_series(times=1), book(700, 800), swap(),
                  cancel_series(), bookings())
    assert answers[-2:] == [cancelled(1), listed(entry(2, 540, 600))]


def find(people=4, minutes=60, **extra):
    return {"do": "find", "people": people, "minutes": minutes, **extra}


def found(room, start):
    return {"ok": True, "room": room, "start": start}


DAY = 24 * 60


@pytest.mark.parametrize("minutes, start", [(60, 0), (540, 0), (541, 600)])
def test_find_takes_the_earliest_long_enough_time(minutes, start):
    assert last_answer(find(minutes=minutes)) == found("blue", start)


def test_find_looks_at_the_asked_day_within_the_hours():
    answers = run(add(), set_hours(), book(DAY + 480, DAY + 540),
                  find(day=1), find(), find(day=2))
    assert answers[-3:] == [found("blue", DAY + 540), found("blue", 480),
                            found("blue", 2 * DAY + 480)]


def test_find_prefers_the_earlier_time_over_the_smaller_room():
    answers = run(add("small", 4), add("big", 9), book(0, 60, "small"), find())
    assert answers[-1] == found("big", 0)


def test_find_takes_the_first_room_of_the_list_order():
    answers = run(add("a", 5), add("c", 9), add("b", 9), add("tiny", 3),
                  find())
    assert answers[-1] == found("b", 0)


def test_find_keeps_the_gap_and_the_blocks():
    answers = run(
        add(), {"do": "set_gap", "room": "blue", "minutes": 10},
        book(60, 120),
        {"do": "block", "room": "blue", "start": 200, "end": 300},
        find(minutes=50), find(minutes=60), find(minutes=61),
    )
    assert answers[-3:] == [found("blue", 0), found("blue", 130),
                            found("blue", 310)]


def test_find_does_not_mind_quotas():
    quota = {"do": "set_quota", "person": "ann", "minutes": 0}
    assert run(add(), quota, find(person="ann"))[-1] == found("blue", 0)


@pytest.mark.parametrize("command", [
    find(people=9), find(minutes=DAY + 1),
])
def test_find_with_nothing_free(command):
    assert run(add(), command)[-1] == refused("nothing_free")


def test_find_without_rooms():
    assert run(find()) == [refused("nothing_free")]


@pytest.mark.parametrize("command", [
    find(people=0), find(people=1.5), find(people=True), find(people=None),
    find(minutes=0), find(minutes="60"), find(day=-1), find(day=None),
    find(first=0), {"do": "find", "minutes": 60}, {"do": "find", "people": 4},
])
def test_find_with_bad_values(command):
    assert run(command) == [refused("bad_value")]


def join(room="hall", parts=("blue", "red")):
    return {"do": "join", "room": room, "parts": list(parts)}


def join_answers(*commands):
    """The answers to commands run after hall was joined from blue and red."""
    return run(add(), add("red", 4), join(), *commands)[3:]


def test_a_joined_room_has_the_seats_of_its_parts():
    answers = join_answers(rooms(), book(room="hall", people=13),
                           book(room="hall", people=12))
    assert answers == [
        {"ok": True, "rooms": [room_entry("hall", 12), room_entry("blue", 8),
                               room_entry("red", 4)]},
        refused("too_small"),
        booked(1, 60),
    ]


def test_a_part_named_twice_counts_once():
    answers = run(add(), add("red", 4), join(parts=["blue", "red", "blue"]),
                  rooms())
    assert answers[-1]["rooms"][0] == room_entry("hall", 12)


@pytest.mark.parametrize("command, code", [
    (join(parts=[]), "bad_value"),
    (join(parts=["blue"]), "bad_value"),
    (join(parts=["blue", "blue"]), "bad_value"),
    (join(parts=["blue", 1]), "bad_value"),
    (join(parts=["blue", ["red"]]), "bad_value"),
    ({"do": "join", "room": "new", "parts": "blue"}, "bad_value"),
    ({"do": "join", "room": "new"}, "bad_value"),
    (join("  ", ["blue", "red"]), "bad_value"),
    (join("new", ["hall", "green"]), "bad_value"),
    (join("new", ["blue", "nope"]), "unknown_room"),
    (join("blue", ["red", "nope"]), "unknown_room"),
    (join(), "exists"),
    (join(" red "), "exists"),
    (add("hall"), "exists"),
])
def test_errors_of_join_and_their_order(command, code):
    answers = run(add(), add("red"), add("green"), join(), command, rooms())
    assert answers[4] == refused(code)
    assert len(answers[5]["rooms"]) == 4


@pytest.mark.parametrize("first, second", [
    ("hall", "hall"), ("hall", "blue"), ("blue", "hall"), ("hall", "duo"),
])
def test_rooms_in_each_others_way_cannot_be_booked_at_once(first, second):
    answers = join_answers(add("green"), join("duo", ["red", "green"]),
                           book(room=first), book(room=second))
    assert answers[-1] == refused("taken")


@pytest.mark.parametrize("first, second", [
    ("blue", "red"), ("hall", "green"), ("duo", "blue"),
])
def test_other_rooms_are_not_in_the_way(first, second):
    answers = join_answers(add("green"), join("duo", ["red", "green"]),
                           book(room=first), book(room=second))
    assert answers[-1] == booked(2, 120)


@pytest.mark.parametrize("hall_gap, blue_gap", [(30, 10), (10, 30)])
@pytest.mark.parametrize("first, second", [("hall", "blue"), ("blue", "hall")])
def test_the_larger_gap_is_kept(hall_gap, blue_gap, first, second):
    answers = join_answers(
        set_gap(hall_gap, "hall"), set_gap(blue_gap), book(room=first),
        book(629, 660, second), book(480, 511, second),
        book(630, 660, second), book(480, 510, second))
    assert answers[3:5] == [refused("taken")] * 2
    assert [answer["ok"] for answer in answers[5:]] == [True, True]


@pytest.mark.parametrize("blocked, other", [
    ("hall", "blue"), ("blue", "hall"),
])
def test_a_block_counts_for_the_rooms_in_its_way(blocked, other):
    answers = join_answers(
        book(room=other), block(500, 700, blocked), book(600, 660, other),
        free(other), blocks(other), bookings(other))
    assert answers[1:] == [
        {"ok": True, "block": 1},
        refused("blocked"),
        {"ok": True, "free": [{"start": 0, "end": 500},
                              {"start": 700, "end": 1440}]},
        {"ok": True, "blocks": []},
        {"ok": True, "bookings": []},
    ]


def test_lists_show_only_what_was_booked_for_that_room():
    answers = join_answers(
        book(room="hall"), book(room="blue", wait=True),
        bookings("blue"), bookings("hall"), waiting("hall"), waiting("blue"))
    assert answers[2:5] == [
        {"ok": True, "bookings": []},
        {"ok": True, "bookings": [entry(1, 540, 600)]},
        {"ok": True, "waiting": []},
    ]
    assert len(answers[5]["waiting"]) == 1


def test_a_waiting_request_is_booked_when_a_room_in_its_way_is_free():
    answers = join_answers(book(room="hall"), book(wait=True), cancel(1),
                           bookings())
    assert answers[-1]["bookings"] == [entry(2, 540, 600)]


def test_a_move_and_a_swap_respect_rooms_in_the_way():
    answers = join_answers(
        book(room="hall"), book(600, 660, "blue"),
        move(2, "red", 540, 600), add("green"), book(room="green"),
        set_gap(30, "hall"), {"do": "swap", "first": 2, "second": 3})
    assert answers[2] == refused("taken")
    assert answers[-1] == refused("taken")


def test_removing_a_part_removes_its_joined_rooms():
    answers = join_answers(
        add("green"), join("duo", ["red", "green"]),
        book(room="hall"), book(700, 800, "red"), book(900, 960, "green"),
        set_gap(30, "hall"), block(1000, 1100, "hall"),
        book(1000, 1100, "hall", wait=True), remove_room("blue"), rooms(),
        messages(), join(parts=["red", "green"]), bookings("hall"),
        blocks("hall"), waiting("hall"), book(540, 600, "hall"))
    assert [e["room"] for e in answers[-7]["rooms"]] == ["duo", "green", "red"]
    assert [(m["kind"], m["booking"])
            for m in answers[-6]["messages"][-1:]] == [("cancelled", 1)]
    assert answers[-4:-1] == [
        {"ok": True, "bookings": []},
        {"ok": True, "blocks": []},
        {"ok": True, "waiting": []},
    ]
    assert answers[-1]["ok"]


def test_removing_a_joined_room_keeps_its_parts():
    answers = join_answers(book(), remove_room("hall"), rooms(), bookings())
    assert len(answers[-2]["rooms"]) == 2
    assert answers[-1]["bookings"] == [entry(1, 540, 600)]


def now(time):
    return {"do": "now", "time": time}


def kinds(answer):
    return [(m["kind"], m["booking"]) for m in answer["messages"]]


def test_time_may_stay_or_advance():
    assert run(now(0), now(600), now(600)) == [OK, OK, OK]


@pytest.mark.parametrize("time", [599, -1, 600.0, "700", True, None])
def test_time_is_a_whole_number_that_never_goes_back(time):
    answers = run(add(), now(600), now(time), book(599, 700))
    assert answers[2:] == [refused("bad_value"), refused("past")]


def test_time_left_out_is_a_bad_value():
    assert run({"do": "now"}) == [refused("bad_value")]


@pytest.mark.parametrize("command", [
    book(599, 700), book(599, 700, wait=True),
    book_series(1, start=599, end=700),
    block(599, 700), move(1, start=599, end=700),
])
def test_nothing_gets_a_time_before_now(command):
    assert run(add(), book(800, 900), now(600), command)[-1] == refused("past")


@pytest.mark.parametrize("command", [
    book(600, 700), book_series(1, start=600, end=700), block(600, 700),
    move(1, start=600, end=700),
])
def test_a_time_starting_now_is_allowed(command):
    assert run(add(), book(800, 900), now(600), command)[-1]["ok"]


@pytest.mark.parametrize("command, code", [
    (book(500, 600, people=9), "past"),
    (book(500, 600, room="red"), "unknown_room"),
    (move(7, start=500), "unknown_booking"),
    (move(1, start=700, end=800), "past"),
    (cancel(1), "past"),
    (swap(1, 2), "past"),
    (swap(2, 1), "past"),
    (swap(1, 7), "unknown_booking"),
    (swap(7, 1), "unknown_booking"),
])
def test_errors_about_the_past_and_their_order(command, code):
    answers = run(add(), book(), book(700, 800), now(541), command)
    assert answers[-1] == refused(code)


def test_a_booking_starting_now_can_be_changed():
    answers = run(add(), book(), book(700, 800), now(540), swap(1, 2),
                  cancel(2))
    assert [a["ok"] for a in answers[-2:]] == [True, True]


def test_cancel_series_leaves_started_bookings_and_does_not_count_them():
    answers = run(add(), book_series(1), now(541), cancel_series(), bookings(),
                  cancel_series())
    assert answers[3:] == [
        {"ok": True, "cancelled": 2},
        {"ok": True, "bookings": [entry(1, 540, 600)]},
        refused("unknown_series"),
    ]


def test_block_leaves_started_bookings():
    answers = run(add(), book(), book(600, 700), now(550), block(560, 650),
                  bookings(), messages())
    assert answers[-2] == {"ok": True, "bookings": [entry(1, 540, 600)]}
    assert kinds(answers[-1])[-1] == ("cancelled", 2)


def test_remove_room_ends_started_bookings_without_a_message():
    answers = run(add(), book(), book(600, 700), now(541),
                  {"do": "remove_room", "room": "blue"}, messages(), add(),
                  bookings())
    assert kinds(answers[-3]) == [
        ("booked", 1), ("booked", 2), ("cancelled", 2)]
    assert answers[-1] == {"ok": True, "bookings": []}


@pytest.mark.parametrize("time, left", [(540, 1), (541, 0)])
def test_waiting_requests_end_when_their_start_has_passed(time, left):
    answers = run(add(), book(), book(wait=True, person="bob"), now(time),
                  {"do": "waiting", "room": "blue"}, messages("bob"))
    assert len(answers[-2]["waiting"]) == left
    assert answers[-1] == {"ok": True, "messages": []}


def test_free_and_find_begin_now_and_on_the_present_day():
    answers = run(
        add(), set_hours(), now(DAY + 600), {"do": "free", "room": "blue"},
        {"do": "free", "room": "blue", "day": 0},
        {"do": "find", "people": 1, "minutes": 60})
    assert answers[-3:] == [
        {"ok": True, "free": [{"start": DAY + 600, "end": DAY + 1080}]},
        {"ok": True, "free": []},
        {"ok": True, "room": "blue", "start": DAY + 600},
    ]


def test_started_bookings_still_count_for_the_quota():
    answers = run(add(), {"do": "set_quota", "person": "ann", "minutes": 90},
                  book(), now(700), book(700, 760))
    assert answers[-1] == refused("over_quota")


def confirm(booking=1):
    return {"do": "confirm", "booking": booking}


def set_confirm(minutes=120):
    return {"do": "set_confirm", "minutes": minutes}


def numbers_left(*commands, room="blue"):
    answer = run(add(), add("red"), *commands, bookings(room))[-1]
    return [booking["booking"] for booking in answer["bookings"]]


def test_set_confirm_answers_with_the_value_before():
    answers = run(set_confirm(1), set_confirm(None), set_confirm(5))
    assert [a["before"] for a in answers] == [None, 1, None]


@pytest.mark.parametrize("command", [
    set_confirm(0), set_confirm(-1), set_confirm(1.5), set_confirm(True),
    set_confirm("5"), {"do": "set_confirm"},
])
def test_set_confirm_with_bad_values(command):
    answers = run(set_confirm(7), command, set_confirm(None))
    assert answers[1:] == [refused("bad_value"), {"ok": True, "before": 7}]


def test_a_booking_can_be_confirmed_again_and_sends_no_message():
    answers = run(add(), book(), confirm(), confirm(), messages())
    assert answers[2:4] == [OK, OK]
    assert kinds(answers[-1]) == [("booked", 1)]


@pytest.mark.parametrize("command, code", [
    (confirm(7), "unknown_booking"),
    (confirm(True), "unknown_booking"),
    (confirm(), "past"),
])
def test_errors_of_confirm(command, code):
    assert run(add(), book(), now(541), command)[-1] == refused(code)


def test_a_booking_starting_now_can_be_confirmed():
    assert run(add(), book(), now(540), confirm())[-1] == OK


@pytest.mark.parametrize("time, left", [
    (420, [1]), (421, []), (540, []), (541, [1]),
])
def test_now_cancels_unconfirmed_bookings_that_start_soon(time, left):
    assert numbers_left(book(), set_confirm(120), now(time)) == left


def test_a_cancelled_unconfirmed_booking_sends_a_message():
    answers = run(add(), book(), set_confirm(), now(500), messages())
    assert kinds(answers[-1]) == [("booked", 1), ("cancelled", 1)]


def test_confirmed_bookings_stay():
    commands = (book(), book(600, 660), confirm(2), set_confirm(), now(500))
    assert numbers_left(*commands) == [2]


@pytest.mark.parametrize("command", [set_confirm(), now(500)])
def test_nothing_is_cancelled_without_both_setting_and_now(command):
    assert numbers_left(book(), command) == [1]


def test_nothing_is_cancelled_after_the_setting_is_taken_back():
    commands = (book(), set_confirm(), set_confirm(None), now(500))
    assert numbers_left(*commands) == [1]


@pytest.mark.parametrize("command, room", [
    (move(1, start=600, end=660), "blue"),
    (move(1, room="red", start=540, end=600), "red"),
    (move(1, start=540, end=590), "blue"),
])
def test_a_moved_booking_must_be_confirmed_again(command, room):
    commands = (book(), confirm(), command, set_confirm(), now(500))
    assert numbers_left(*commands, room=room) == []


def test_swapped_bookings_must_be_confirmed_again():
    commands = (book(), book(600, 660), confirm(1), confirm(2), swap(1, 2),
                set_confirm(), now(500))
    assert numbers_left(*commands) == []


@pytest.mark.parametrize("command", [
    move(1, start=540, end=600), move(1, room="nowhere"),
])
def test_a_booking_keeps_its_confirmation_without_a_new_place(command):
    commands = (book(), confirm(), command, set_confirm(), now(500))
    assert numbers_left(*commands) == [1]


def test_a_waiting_request_takes_the_place_of_a_cancelled_booking():
    commands = (book(), book(wait=True, person="bob"), set_confirm(),
                now(500))
    assert numbers_left(*commands) == [2]
    assert numbers_left(*commands, now(500)) == []


WEEK = 7 * 24 * 60


def usage(**extra):
    return {"do": "usage", **extra}


def used(*minutes_by_room):
    return {"ok": True, "rooms": [{"room": room, "minutes": minutes}
                                  for room, minutes in minutes_by_room]}


def test_usage_lists_every_room_in_the_order_of_room_lists():
    answers = run(add(), add("red", 4), add("big", 20), add("ash", 4), book(),
                  book(700, 760), usage(week=0))
    assert answers[-1] == used(("big", 0), ("blue", 120), ("ash", 0),
                               ("red", 0))


def test_usage_without_rooms():
    assert run(usage()) == [used()]


def test_usage_counts_a_joined_booking_for_its_parts_but_not_the_reverse():
    answers = run(add(), add("red", 4), join(), book(room="hall"),
                  book(600, 630), book(600, 615, room="red"), usage())
    assert answers[-1] == used(("hall", 60), ("blue", 90), ("red", 75))


def test_usage_does_not_count_between_joined_rooms_sharing_a_part():
    answers = run(add(), add("red", 4), add("green", 2), join(),
                  join("den", ("blue", "green")), book(room="hall"), usage())
    assert answers[-1] == used(("hall", 60), ("den", 0), ("blue", 60),
                               ("red", 60), ("green", 0))


@pytest.mark.parametrize("week, minutes", [(0, 60), (1, 30), (2, 0)])
def test_usage_counts_the_asked_week_only(week, minutes):
    answers = run(add(), book(), book(WEEK, WEEK + 30), usage(week=week))
    assert answers[-1] == used(("blue", minutes))


def test_usage_without_week_is_of_the_present_one_with_started_bookings():
    answers = run(add(), book(), book(WEEK, WEEK + 30),
                  {"do": "now", "time": WEEK + 10}, usage())
    assert answers[-1] == used(("blue", 30))


def test_usage_counts_neither_cancelled_nor_waiting_bookings():
    answers = run(add(), book(), book(wait=True), book(700, 800), cancel(2),
                  usage())
    assert answers[-1] == used(("blue", 60))


def test_usage_can_be_shortened():
    answers = run(add(), add("red", 4), usage(first=1))
    assert answers[-1] == used(("blue", 0))


@pytest.mark.parametrize("extra", [
    {"week": -1}, {"week": 1.5}, {"week": "0"}, {"week": True},
    {"week": None}, {"first": 0},
])
def test_usage_with_bad_values(extra):
    assert run(usage(**extra)) == [refused("bad_value")]


def rename(person="ann", name="anna"):
    return {"do": "rename_person", "person": person, "name": name}


def quota(person, minutes):
    return {"do": "set_quota", "person": person, "minutes": minutes}


def quota_after_all(person, *commands):
    return run(*commands, quota(person, None))[-1]["before"]


def test_rename_gives_bookings_the_new_name_and_sends_no_message():
    answers = run(add(), book(), book(600, 660, person="bob"), rename(),
                  bookings(), messages("anna"), messages("ann"))
    assert answers[3] == OK
    assert answers[4]["bookings"] == [
        entry(1, 540, 600, person="anna"), entry(2, 600, 660, person="bob")]
    assert kinds(answers[5]) == [("booked", 1)]
    assert kinds(answers[6]) == []


def test_rename_renames_waiting_requests_and_who_hears_of_them():
    answers = run(add(), book(person="bob"), book(wait=True), rename(),
                  {"do": "waiting", "room": "blue"}, cancel(1),
                  messages("anna"))
    assert answers[4]["waiting"][0]["person"] == "anna"
    assert kinds(answers[-1]) == [("booked", 2)]


def test_rename_merges_messages_in_the_order_they_were_sent():
    answers = run(add(), book(), book(600, 660, person="anna"),
                  book(660, 720), cancel(2), rename(), messages("anna"))
    assert kinds(answers[-1]) == [
        ("booked", 1), ("booked", 2), ("booked", 3), ("cancelled", 2)]


@pytest.mark.parametrize("old, new, left", [
    (100, 200, 200), (100, None, 100), (None, 200, 200), (100, 0, 0),
    (None, None, None),
])
def test_rename_keeps_the_quota_of_the_new_name_first(old, new, left):
    commands = (quota("ann", old), quota("anna", new), rename())
    assert quota_after_all("anna", *commands) == left
    assert quota_after_all("ann", *commands) is None


def test_rename_counts_the_bookings_of_both_for_the_quota():
    answers = run(add(), quota("ann", 120), book(),
                  book(600, 660, person="anna"), rename(),
                  book(700, 730, person="anna"), bookings())
    assert answers[-2] == refused("over_quota")
    assert len(answers[-1]["bookings"]) == 2


def test_rename_books_a_request_that_the_quota_now_allows():
    answers = run(add(), add("red"), book(person="bob"), book(wait=True),
                  quota("ann", 0), quota("anna", 60), cancel(1),
                  rename(), messages("anna"))
    assert kinds(answers[-1]) == [("booked", 2)]


@pytest.mark.parametrize("person, name", [
    ("ann", "ann"), ("nobody", "ann"), ("nobody", "else"),
])
def test_rename_that_changes_nothing(person, name):
    answers = run(add(), quota("ann", 90), book(), rename(person, name),
                  bookings(), messages(), quota("ann", None))
    assert answers[3] == OK
    assert answers[4]["bookings"] == [entry(1, 540, 600)]
    assert kinds(answers[5]) == [("booked", 1)]
    assert answers[6] == {"ok": True, "before": 90}


def plan(**extra):
    return {"do": "plan", **extra}


def plan_entry(booking, start, end, room="blue", confirmed=False):
    return {**entry(booking, start, end), "room": room,
            "confirmed": confirmed}


def planned_numbers(answer):
    return [each["booking"] for each in answer["bookings"]]


def test_plan_lists_the_bookings_of_the_day_in_all_rooms_by_start():
    answers = run(add(), add("red"), book(600, 660), book(540, 600, "red"),
                  book(1980, 2040), {"do": "confirm", "booking": 2},
                  plan(day=0), plan(day=1), plan(day=2))
    assert answers[-3] == {"ok": True, "bookings": [
        plan_entry(2, 540, 600, "red", confirmed=True),
        plan_entry(1, 600, 660)]}
    assert answers[-2]["bookings"] == [plan_entry(3, 1980, 2040)]
    assert answers[-1] == {"ok": True, "bookings": []}


def test_plan_orders_equal_starts_like_lists_of_rooms():
    answers = run(add("c", 2), add("b", 4), add("a", 2), book(room="c"),
                  book(room="a"), book(room="b"), plan())
    assert planned_numbers(answers[-1]) == [3, 2, 1]


def test_plan_without_day_is_of_today():
    answers = run(add(), book(), book(1980, 2040),
                  {"do": "now", "time": 1500}, plan())
    assert planned_numbers(answers[-1]) == [2]


def test_plan_keeps_started_bookings_and_drops_cancelled_ones():
    answers = run(add(), book(), book(600, 660), cancel(2),
                  {"do": "now", "time": 570}, plan())
    assert planned_numbers(answers[-1]) == [1]


def test_plan_shows_a_moved_booking_as_unconfirmed():
    answers = run(add(), book(), {"do": "confirm", "booking": 1}, move(),
                  plan())
    assert answers[-1]["bookings"] == [plan_entry(1, 600, 660)]


def test_plan_gives_only_the_first():
    answers = run(add(), book(600, 660), book(), plan(first=1))
    assert planned_numbers(answers[-1]) == [2]


@pytest.mark.parametrize("extra", [
    {"day": -1}, {"day": 1.5}, {"day": "0"}, {"day": True}, {"day": None},
    {"first": 0},
])
def test_plan_with_bad_values(extra):
    assert run(plan(**extra)) == [refused("bad_value")]
