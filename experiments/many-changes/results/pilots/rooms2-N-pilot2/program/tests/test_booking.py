import json
import subprocess
import sys
from pathlib import Path

import pytest

from commands import answer, booked_minutes
from errors import Refused
from state import State
from values import day_of, week_of

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def run():
    state = State()

    def send(do, **fields):
        return answer(state, {"do": do, **fields})

    send("add_room", room="blue", seats=8)
    return send


def book(run, start, end, room="blue", person="ann", **more):
    return run("book", room=room, start=start, end=end, person=person, **more)


def listed(run, **fields):
    return [b["booking"] for b in run("bookings", room="blue", **fields)["bookings"]]


def test_add_room_and_name_in_use(run):
    assert run("add_room", room="red", seats=8) == OK
    assert run("add_room", room="red", seats=8) == refused("exists")


def test_room_name_is_stripped(run):
    assert run("add_room", room="  blue ", seats=8) == refused("exists")
    assert run("add_room", room=" red ", seats=8) == OK
    assert book(run, 0, 1, room="red")["ok"]


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_room_name(run, name):
    assert run("add_room", room=name, seats=8) == refused("bad_value")


def test_longest_room_name_after_stripping(run):
    assert run("add_room", room=" " + "a" * 12 + " ", seats=8) == OK


def test_booking_numbers_skip_refused_ones(run):
    assert book(run, 540, 600) == {"ok": True, "booking": 1, "minutes": 60}
    assert book(run, 540, 600) == refused("taken")
    assert book(run, 600, 660) == {"ok": True, "booking": 2, "minutes": 120}


@pytest.mark.parametrize("start,end", [(50, 150), (150, 250), (120, 180), (50, 250), (100, 200)])
def test_overlap_is_taken(run, start, end):
    book(run, 100, 200)
    assert book(run, start, end) == refused("taken")


def test_touching_and_other_room_are_free(run):
    book(run, 100, 200)
    run("add_room", room="red", seats=8)
    assert book(run, 0, 100)["ok"]
    assert book(run, 200, 300)["ok"]
    assert book(run, 100, 200, room="red")["ok"]


@pytest.mark.parametrize("start,end", [(-1, 5), (5, 5), (6, 5), (1.5, 5), (1, 5.5), ("1", 5), (1, None)])
def test_bad_times(run, start, end):
    assert book(run, start, end) == refused("bad_value")


def test_cancel_frees_the_time(run):
    book(run, 0, 10)
    assert run("cancel", booking=1) == OK
    assert run("cancel", booking=1) == refused("unknown_booking")
    assert book(run, 0, 10) == {"ok": True, "booking": 2, "minutes": 10}


@pytest.mark.parametrize("number", [0, 99, "1", [1]])
def test_cancel_unknown(run, number):
    book(run, 0, 10)
    assert run("cancel", booking=number) == refused("unknown_booking")


def test_bookings_sorted_by_start(run):
    book(run, 600, 660, person="bob")
    book(run, 540, 600)
    assert run("bookings", room="blue") == {"ok": True, "bookings": [
        {"booking": 2, "start": 540, "end": 600, "person": "ann", "people": 1},
        {"booking": 1, "start": 600, "end": 660, "person": "bob", "people": 1},
    ]}


@pytest.mark.parametrize("first,numbers", [(1, [2]), (2, [2, 1]), (9, [2, 1])])
def test_first_shortens_the_list(run, first, numbers):
    book(run, 600, 660)
    book(run, 540, 600)
    assert listed(run, first=first) == numbers


@pytest.mark.parametrize("first", [0, -1, 1.5, "1", None])
def test_bad_first_comes_before_unknown_room(run, first):
    assert run("bookings", room="nowhere", first=first) == refused("bad_value")


def test_unknown_room(run):
    assert run("bookings", room="red") == refused("unknown_room")
    assert book(run, 0, 1, room="red") == refused("unknown_room")


def test_bad_value_comes_before_unknown_room(run):
    assert book(run, 5, 5, room="red") == refused("bad_value")


@pytest.mark.parametrize("do", ["fly", "", None, ["book"]])
def test_unknown_command(run, do):
    assert run(do, first=0) == refused("unknown_command")


@pytest.mark.parametrize("seats", [0, -1, 1.5, "8", None])
def test_bad_seats_come_before_exists(run, seats):
    assert run("add_room", room="blue", seats=seats) == refused("bad_value")


@pytest.mark.parametrize("people", [0, -1, 1.5, "2", None])
def test_bad_people_come_before_unknown_room(run, people):
    assert book(run, 0, 1, room="nowhere", people=people) == refused("bad_value")


def test_as_many_people_as_seats_fit(run):
    assert book(run, 0, 1, people=9) == refused("too_small")
    assert book(run, 0, 1, people=8) == {"ok": True, "booking": 1, "minutes": 1}
    assert run("bookings", room="blue")["bookings"][0]["people"] == 8


def test_too_small_comes_before_taken(run):
    book(run, 0, 10)
    assert book(run, 0, 10, people=9) == refused("too_small")


def test_one_person_fits_the_smallest_room(run):
    run("add_room", room="nook", seats=1)
    assert book(run, 0, 1, room="nook")["ok"]


def test_rooms_sorted_by_most_seats_then_name(run):
    run("add_room", room="red", seats=10)
    run("add_room", room="teal", seats=2)
    run("add_room", room="amber", seats=8)
    expected = [
        {"room": "red", "seats": 10},
        {"room": "amber", "seats": 8},
        {"room": "blue", "seats": 8},
        {"room": "teal", "seats": 2},
    ]
    assert run("rooms") == {"ok": True, "rooms": expected}
    assert run("rooms", first=2) == {"ok": True, "rooms": expected[:2]}
    assert run("rooms", first=0) == refused("bad_value")


def test_no_rooms():
    assert answer(State(), {"do": "rooms"}) == {"ok": True, "rooms": []}


def test_program_answers_each_line_before_the_next():
    main = Path(__file__).parent.parent / "main.py"
    with subprocess.Popen([sys.executable, str(main)], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as program:
        for expected in (OK, refused("exists")):
            program.stdin.write('{"do": "add_room", "room": "blue", "seats": 8}\n')
            program.stdin.flush()
            assert json.loads(program.stdout.readline()) == expected
        program.stdin.close()
    assert program.returncode == 0


def set_hours(run, opens, closes):
    return run("set_hours", open=opens, close=closes)


def before(opens, closes):
    return {"ok": True, "before": {"open": opens, "close": closes}}


def test_set_hours_answers_with_the_hours_before(run):
    assert set_hours(run, 480, 1080) == before(0, 1440)
    assert set_hours(run, 0, 1) == before(480, 1080)


@pytest.mark.parametrize("opens,closes", [
    (-1, 5), (5, 5), (6, 5), (0, 1441), (1.5, 5), (0, 5.5), ("0", 5), (0, None)])
def test_bad_hours_change_nothing(run, opens, closes):
    assert set_hours(run, opens, closes) == refused("bad_value")
    assert set_hours(run, 0, 1440) == before(0, 1440)


@pytest.mark.parametrize("day", [0, 3])
@pytest.mark.parametrize("start,end,fits", [
    (480, 1080, True), (479, 500, False), (1000, 1081, False),
    (0, 60, False), (1100, 1200, False)])
def test_booking_within_opening_hours(run, day, start, end, fits):
    set_hours(run, 480, 1080)
    answered = book(run, day * 1440 + start, day * 1440 + end)
    assert answered == ({"ok": True, "booking": 1, "minutes": end - start}
                        if fits else refused("outside_hours"))


@pytest.mark.parametrize("start,end", [(1439, 1441), (0, 1441), (1000, 3000)])
def test_booking_lies_within_one_day(run, start, end):
    assert book(run, start, end) == refused("outside_hours")


@pytest.mark.parametrize("start,end", [(0, 1440), (1440, 2880), (2879, 2880)])
def test_booking_may_end_at_the_end_of_its_day(run, start, end):
    assert book(run, start, end)["ok"]


def test_outside_hours_comes_after_too_small_and_before_taken(run):
    book(run, 0, 100)
    set_hours(run, 480, 1080)
    assert book(run, 0, 100, people=9) == refused("too_small")
    assert book(run, 0, 100) == refused("outside_hours")
    assert book(run, 0, 100, room="red") == refused("unknown_room")


def test_existing_bookings_stay_when_hours_change(run):
    book(run, 0, 100)
    set_hours(run, 480, 1080)
    assert listed(run) == [1]
    assert run("cancel", booking=1) == OK


@pytest.mark.parametrize("read,field", [(day_of, "day"), (week_of, "week")])
def test_day_and_week(read, field):
    assert read({}, 0) == 0
    assert read({field: 0}, 0) == 0
    assert read({field: 5}, 0) == 5
    for bad in (-1, 1.5, "1", None):
        with pytest.raises(Refused) as refusal:
            read({field: bad}, 0)
        assert refusal.value.code == "bad_value"


def move(run, start, end, booking=1, room="blue"):
    return run("move", booking=booking, room=room, start=start, end=end)


def moved(minutes):
    return {"ok": True, "minutes": minutes}


def everything(run):
    return [run("bookings", room=room) for room in ("blue", "red")]


def test_move_keeps_number_person_and_people(run):
    run("add_room", room="red", seats=8)
    book(run, 0, 100, people=3)
    assert move(run, 600, 660, room="red") == moved(60)
    assert listed(run) == []
    assert run("bookings", room="red")["bookings"] == [
        {"booking": 1, "start": 600, "end": 660, "person": "ann", "people": 3}]
    assert book(run, 0, 100)["booking"] == 2


@pytest.mark.parametrize("start,end", [(100, 200), (150, 250), (50, 150)])
def test_own_old_time_is_no_obstacle(run, start, end):
    book(run, 100, 200)
    assert move(run, start, end) == moved(100)


@pytest.mark.parametrize("fields,code", [
    ({"start": 5, "end": 5, "room": "nowhere", "booking": 9}, "bad_value"),
    ({"room": "nowhere", "booking": 9}, "unknown_room"),
    ({"room": "nook", "booking": 9}, "unknown_booking"),
    ({"room": "nook", "start": 0, "end": 60}, "too_small"),
    ({"start": 0, "end": 60}, "outside_hours"),
    ({"room": "red"}, "taken"),
])
def test_refused_move_changes_nothing(run, fields, code):
    run("add_room", room="red", seats=8)
    run("add_room", room="nook", seats=1)
    book(run, 500, 600, people=2)
    book(run, 600, 700, room="red")
    set_hours(run, 480, 1080)
    before_move = everything(run)
    wanted = {"booking": 1, "room": "blue", "start": 600, "end": 700, **fields}
    assert run("move", **wanted) == refused(code)
    assert everything(run) == before_move


def test_cancelled_booking_cannot_be_moved(run):
    book(run, 0, 10)
    run("cancel", booking=1)
    assert move(run, 0, 10) == refused("unknown_booking")


def test_minutes_are_those_of_the_person_over_all_rooms_and_days(run):
    run("add_room", room="red", seats=8)
    assert book(run, 0, 30)["minutes"] == 30
    assert book(run, 30, 100, person="bob")["minutes"] == 70
    assert book(run, 1440, 1450, room="red")["minutes"] == 40
    assert move(run, 200, 205) == moved(15)
    run("cancel", booking=1)
    assert book(run, 0, 1)["minutes"] == 11


def test_each_person_is_counted_once():
    state = State()
    state.add_room("blue", 8)
    placed = [state.book("blue", start, start + 10, person, 1)
              for start, person in ((0, "ann"), (10, "ann"), (20, "bob"))]
    assert booked_minutes(state, placed) == {"minutes": 30}


def set_gap(run, minutes, room="blue"):
    return run("set_gap", room=room, minutes=minutes)


def test_set_gap_answers_with_the_gap_before_of_that_room(run):
    run("add_room", room="red", seats=8)
    assert set_gap(run, 15) == {"ok": True, "before": 0}
    assert set_gap(run, 30, room="red") == {"ok": True, "before": 0}
    assert set_gap(run, 0) == {"ok": True, "before": 15}


@pytest.mark.parametrize("minutes", [-1, 1.5, "1", None])
def test_bad_gap_comes_before_unknown_room_and_changes_nothing(run, minutes):
    assert set_gap(run, minutes, room="nowhere") == refused("bad_value")
    assert set_gap(run, minutes) == refused("bad_value")
    assert set_gap(run, 0) == {"ok": True, "before": 0}


def test_gap_of_unknown_room(run):
    assert set_gap(run, 15, room="red") == refused("unknown_room")


@pytest.mark.parametrize("start,end,fits", [
    (0, 85, True), (0, 86, False), (0, 100, False),
    (200, 300, False), (214, 300, False), (215, 300, True)])
def test_gap_before_and_after_a_booking(run, start, end, fits):
    book(run, 100, 200)
    set_gap(run, 15)
    answered = book(run, start, end)
    assert answered["ok"] if fits else answered == refused("taken")


def test_gap_holds_only_in_its_room(run):
    run("add_room", room="red", seats=8)
    set_gap(run, 15)
    book(run, 0, 10, room="red")
    assert book(run, 10, 20, room="red")["ok"]


def test_gap_holds_across_midnight(run):
    book(run, 1400, 1440)
    set_gap(run, 15)
    assert book(run, 1440, 1500) == refused("taken")


def test_existing_bookings_stay_when_gap_changes(run):
    book(run, 0, 10)
    book(run, 10, 20)
    set_gap(run, 15)
    assert listed(run) == [1, 2]


def test_move_keeps_the_gap_but_not_to_its_old_time(run):
    book(run, 100, 200)
    book(run, 300, 400)
    set_gap(run, 15)
    assert move(run, 210, 290) == refused("taken")
    assert move(run, 205, 285) == moved(180)


def free(run, **fields):
    answered = run("free", **{"room": "blue", **fields})
    assert answered["ok"]
    return [(span["start"], span["end"]) for span in answered["free"]]


def test_free_answer_of_an_empty_day(run):
    assert run("free", room="blue", day=0) == {
        "ok": True, "free": [{"start": 0, "end": 1440}]}


def test_free_is_within_the_hours_of_the_day_asked_for(run):
    set_hours(run, 480, 1080)
    assert free(run) == [(480, 1080)]
    assert free(run, day=2) == [(3360, 3960)]


def test_free_lies_between_the_bookings_of_the_room_and_day(run):
    run("add_room", room="red", seats=8)
    book(run, 600, 660)
    book(run, 540, 600)
    book(run, 800, 900)
    book(run, 100, 200, room="red")
    book(run, 1500, 1600)
    assert free(run) == [(0, 540), (660, 800), (900, 1440)]


def test_free_keeps_the_gap_also_across_midnight(run):
    book(run, 100, 200)
    book(run, 1430, 1440)
    book(run, 2885, 2900)
    set_gap(run, 15)
    assert free(run) == [(0, 85), (215, 1415)]
    assert free(run, day=1) == [(1455, 2870)]


def test_free_of_a_full_day_is_empty(run):
    book(run, 0, 1440)
    assert free(run) == []


def test_free_with_bookings_outside_new_hours_or_within_new_gap(run):
    book(run, 0, 100)
    book(run, 500, 510)
    book(run, 510, 520)
    book(run, 1200, 1300)
    set_hours(run, 480, 1080)
    set_gap(run, 30)
    assert free(run) == [(550, 1080)]


def test_free_takes_first(run):
    book(run, 100, 200)
    assert free(run, first=1) == [(0, 100)]


@pytest.mark.parametrize("fields", [{"day": -1}, {"day": 1.5}, {"day": None}, {"first": 0}])
def test_free_bad_value_comes_before_unknown_room(run, fields):
    assert run("free", room="nowhere", **fields) == refused("bad_value")


def test_free_of_unknown_room(run):
    assert run("free", room="red") == refused("unknown_room")


def test_free_agrees_with_what_book_accepts(run):
    set_hours(run, 10, 80)
    book(run, 20, 25)
    book(run, 40, 50)
    set_gap(run, 3)
    stretches = free(run)
    for start in range(90):
        for end in range(start + 1, 91):
            answered = book(run, start, end)
            assert answered["ok"] == any(a <= start and end <= b for a, b in stretches)
            if answered["ok"]:
                run("cancel", booking=answered["booking"])


def messages(run, person="ann", **fields):
    answered = run("messages", person=person, **fields)
    assert answered["ok"]
    return answered["messages"]


def message(kind, booking, start, end, room="blue"):
    return {"kind": kind, "booking": booking, "room": room,
            "start": start, "end": end}


def test_messages_tell_of_booking_moving_and_cancelling(run):
    run("add_room", room="red", seats=8)
    book(run, 540, 600)
    move(run, 600, 700, room="red")
    run("cancel", booking=1)
    assert messages(run) == [
        message("booked", 1, 540, 600),
        message("moved", 1, 600, 700, room="red"),
        message("cancelled", 1, 600, 700, room="red"),
    ]


def test_messages_go_to_the_person_of_the_booking(run):
    book(run, 0, 10)
    book(run, 10, 20, person="bob")
    assert messages(run) == [message("booked", 1, 0, 10)]
    assert messages(run, "bob") == [message("booked", 2, 10, 20)]
    assert messages(run, "eve") == []


def test_move_to_the_same_place_is_told_too(run):
    book(run, 0, 10)
    move(run, 0, 10)
    assert messages(run)[1:] == [message("moved", 1, 0, 10)]


def test_refused_commands_send_nothing(run):
    book(run, 0, 10)
    book(run, 0, 10)
    move(run, 0, 10, room="nowhere")
    run("cancel", booking=9)
    assert messages(run) == [message("booked", 1, 0, 10)]


def test_messages_are_oldest_first_and_take_first(run):
    book(run, 0, 10)
    book(run, 10, 20)
    run("cancel", booking=1)
    assert messages(run, first=2) == [
        message("booked", 1, 0, 10), message("booked", 2, 10, 20)]
    assert run("messages", person="ann", first=0) == refused("bad_value")


def test_messages_of_one_command_are_sent_by_booking_number():
    state = State()
    state.add_room("blue", 8)
    for start in (0, 10):
        state.book("blue", start, start + 10, "ann", 1)
    state.send_messages()
    state.cancel(2)
    state.move(1, "blue", 20, 30)
    state.send_messages()
    sent = state.messages_to("ann")[2:]
    assert [(m.booking.number, m.kind) for m in sent] == [
        (1, "moved"), (2, "cancelled")]


def series(run, start=540, end=600, every=7, times=3, room="blue", **more):
    return run("book_series", room=room, start=start, end=end, person="ann",
               every=every, times=times, **more)


def cancel_series(run, number=1):
    return run("cancel_series", series=number)


def test_series_books_the_same_time_every_so_many_days(run):
    assert series(run, people=2) == {
        "ok": True, "series": 1, "bookings": [3, 2, 1], "minutes": 180}
    assert run("bookings", room="blue")["bookings"] == [
        {"booking": n + 1, "start": 540 + n * 10080, "end": 600 + n * 10080,
         "person": "ann", "people": 2} for n in range(3)]
    assert messages(run) == [
        message("booked", n + 1, 540 + n * 10080, 600 + n * 10080)
        for n in range(3)]


def test_series_and_booking_numbers_count_on(run):
    book(run, 0, 10)
    assert series(run, times=1) == {
        "ok": True, "series": 1, "bookings": [2], "minutes": 70}
    assert series(run, start=600, end=660, times=2)["series"] == 2
    assert book(run, 20, 30)["booking"] == 5


@pytest.mark.parametrize("field", ["every", "times", "people"])
@pytest.mark.parametrize("value", [0, -1, 1.5, "2", None])
def test_bad_series_values_come_before_unknown_room(run, field, value):
    assert series(run, room="nowhere", **{field: value}) == refused("bad_value")


@pytest.mark.parametrize("fields,code", [
    ({"start": 5, "end": 5}, "bad_value"),
    ({"room": "nowhere"}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"start": 0}, "outside_hours"),
    ({}, "taken"),
])
def test_refused_series_changes_nothing(run, fields, code):
    book(run, 1440 + 540, 1440 + 600)
    set_hours(run, 480, 1080)
    assert series(run, every=1, **fields) == refused(code)
    assert listed(run) == [1]
    assert len(messages(run)) == 1
    assert cancel_series(run) == refused("unknown_series")
    assert series(run, start=700, end=800)["series"] == 1
    assert listed(run) == [2, 1, 3, 4]


def test_series_keeps_the_gap_between_its_own_bookings(run):
    set_gap(run, 1)
    assert series(run, start=0, end=1440, every=1) == refused("taken")
    assert listed(run) == []
    assert series(run, start=0, end=1440, every=2)["ok"]


def test_cancel_series_cancels_what_is_left(run):
    run("add_room", room="red", seats=8)
    book(run, 0, 10)
    series(run)
    run("cancel", booking=3)
    move(run, 700, 800, booking=4, room="red")
    assert cancel_series(run) == {"ok": True, "cancelled": 2}
    assert listed(run) == [1]
    assert run("bookings", room="red")["bookings"] == []
    assert messages(run)[-2:] == [
        message("cancelled", 2, 540, 600),
        message("cancelled", 4, 700, 800, room="red")]
    assert cancel_series(run) == refused("unknown_series")


@pytest.mark.parametrize("number", [0, 2, "1", [1], None, 1.0])
def test_cancel_unknown_series(run, number):
    book(run, 0, 10)
    series(run)
    assert cancel_series(run, number) == refused("unknown_series")
    assert len(listed(run)) == 4


WEEK = 7 * 1440


def set_quota(run, minutes, person="ann"):
    return run("set_quota", person=person, minutes=minutes)


def test_set_quota_answers_with_the_quota_before_of_that_person(run):
    assert set_quota(run, 300) == {"ok": True, "before": None}
    assert set_quota(run, 60, person="bob") == {"ok": True, "before": None}
    assert set_quota(run, None) == {"ok": True, "before": 300}
    assert set_quota(run, 0) == {"ok": True, "before": None}


@pytest.mark.parametrize("minutes", [-1, 1.5, "1", [1]])
def test_bad_quota_changes_nothing(run, minutes):
    set_quota(run, 10)
    assert set_quota(run, minutes) == refused("bad_value")
    assert set_quota(run, None) == {"ok": True, "before": 10}


def test_quota_counts_all_rooms_of_one_week_and_person(run):
    run("add_room", room="red", seats=8)
    set_quota(run, 100)
    assert book(run, 0, 60)["ok"]
    assert book(run, WEEK - 40, WEEK, room="red")["ok"]
    assert book(run, 100, 101) == refused("over_quota")
    assert book(run, 100, 200, person="bob")["ok"]
    assert book(run, WEEK, WEEK + 100)["ok"]
    assert book(run, WEEK + 200, WEEK + 201) == refused("over_quota")


def test_lifted_quota_limits_no_more(run):
    set_quota(run, 0)
    assert book(run, 0, 1) == refused("over_quota")
    set_quota(run, None)
    assert book(run, 0, 1)["ok"]


def test_over_quota_comes_after_outside_hours_and_before_taken(run):
    book(run, 500, 600, person="bob")
    set_quota(run, 10)
    set_hours(run, 480, 1080)
    assert book(run, 0, 100) == refused("outside_hours")
    assert book(run, 500, 600) == refused("over_quota")
    assert book(run, 500, 510) == refused("taken")


def test_existing_bookings_stay_when_quota_changes(run):
    book(run, 0, 100)
    set_quota(run, 10)
    assert listed(run) == [1]
    assert run("cancel", booking=1) == OK


def test_move_counts_the_new_time_instead_of_the_old(run):
    book(run, 0, 60)
    book(run, WEEK, WEEK + 60)
    set_quota(run, 100)
    assert move(run, 100, 200) == moved(160)
    assert move(run, 100, 201) == refused("over_quota")
    assert move(run, WEEK + 100, WEEK + 141) == refused("over_quota")
    assert move(run, WEEK + 100, WEEK + 140) == moved(100)


def test_move_may_not_leave_a_person_over_a_lowered_quota(run):
    book(run, 0, 60)
    book(run, 100, 160)
    set_quota(run, 60)
    before_move = everything(run)[0]
    assert move(run, 200, 230) == refused("over_quota")
    assert run("bookings", room="blue") == before_move


def test_series_counts_its_own_bookings_per_week(run):
    set_quota(run, 120)
    assert series(run, every=1, times=3) == refused("over_quota")
    assert listed(run) == []
    assert len(messages(run)) == 0
    assert series(run, every=7, times=3)["ok"]


def test_quota_does_not_shape_free(run):
    set_quota(run, 0)
    assert free(run) == [(0, 1440)]


def wait(run, start=0, end=100, **more):
    return book(run, start, end, wait=True, **more)


def waiting(run, room="blue", **fields):
    answered = run("waiting", room=room, **fields)
    assert answered["ok"]
    return answered["waiting"]


def waiting_numbers(run, **fields):
    return [r["waiting"] for r in waiting(run, **fields)]


def test_wait_books_at_once_when_free(run):
    assert wait(run) == {"ok": True, "booking": 1, "minutes": 100}
    assert waiting(run) == []


def test_taken_booking_waits_and_is_listed(run):
    book(run, 0, 100)
    assert wait(run, person="bob", people=2) == {"ok": True, "waiting": 1}
    assert wait(run, 50, 60) == {"ok": True, "waiting": 2}
    expected = [
        {"waiting": 2, "start": 50, "end": 60, "person": "ann", "people": 1},
        {"waiting": 1, "start": 0, "end": 100, "person": "bob", "people": 2},
    ]
    assert waiting(run) == expected
    assert waiting(run, first=1) == expected[:1]
    assert listed(run) == [1]
    assert messages(run, "bob") == []


@pytest.mark.parametrize("flag", [False, None])
def test_without_wait_it_is_taken(run, flag):
    book(run, 0, 100)
    assert book(run, 0, 100, wait=flag) == refused("taken")
    assert waiting(run) == []


@pytest.mark.parametrize("fields,code", [
    ({"start": 100}, "bad_value"),
    ({"room": "nowhere"}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"end": 1500}, "outside_hours"),
    ({"person": "bob"}, "over_quota"),
])
def test_wait_does_not_help_against_other_errors(run, fields, code):
    book(run, 0, 100)
    set_quota(run, 0, person="bob")
    assert wait(run, **fields) == refused(code)
    assert waiting(run) == []


def test_cancel_books_the_waiting_request_without_saying_so(run):
    book(run, 0, 100)
    wait(run, person="bob")
    assert run("cancel", booking=1) == OK
    assert waiting(run) == []
    assert listed(run) == [2]
    assert messages(run, "bob") == [message("booked", 2, 0, 100)]
    assert run("cancel_waiting", waiting=1) == refused("unknown_waiting")


def test_waiting_requests_are_tried_in_the_order_of_their_numbers(run):
    book(run, 0, 100)
    wait(run, 0, 60, person="bob")
    wait(run, 30, 90, person="cat")
    wait(run, 60, 100, person="dan")
    run("cancel", booking=1)
    assert [(b["booking"], b["person"])
            for b in run("bookings", room="blue")["bookings"]] == [
        (2, "bob"), (3, "dan")]
    assert waiting_numbers(run) == [2]


@pytest.mark.parametrize("change", [
    ("move", {"booking": 1, "room": "blue", "start": 200, "end": 300}),
    ("set_gap", {"room": "blue", "minutes": 0}),
])
def test_other_commands_let_waiting_requests_in(run, change):
    book(run, 0, 100)
    set_gap(run, 10)
    wait(run, 100, 150)
    do, fields = change
    assert run(do, **fields)["ok"]
    assert waiting(run) == []


def test_waiting_request_keeps_waiting_until_all_rules_allow_it(run):
    book(run, 500, 600)
    wait(run, 500, 600, person="bob")
    set_hours(run, 700, 800)
    run("cancel", booking=1)
    set_quota(run, 0, person="bob")
    set_hours(run, 0, 1440)
    assert waiting_numbers(run) == [1]
    set_quota(run, None, person="bob")
    assert waiting(run) == []
    assert listed(run) == [2]


def test_answer_is_from_before_the_waiting_requests_are_tried():
    state = State()
    state.add_room("blue", 8)
    state.add_waiting("blue", 0, 10, "ann", 1)

    def send(do, **fields):
        return answer(state, {"do": do, **fields})

    assert send("fly") == refused("unknown_command")
    assert send("cancel", booking=9) == refused("unknown_booking")
    assert len(waiting(send)) == 1
    # That accepted reading command booked it, after its answer was made.
    assert listed(send) == [1]
    assert messages(send) == [message("booked", 1, 0, 10)]


def test_cancel_waiting_ends_a_request(run):
    book(run, 0, 100)
    wait(run)
    wait(run)
    assert run("cancel_waiting", waiting=1) == OK
    assert run("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert waiting_numbers(run) == [2]
    assert wait(run) == {"ok": True, "waiting": 3}


@pytest.mark.parametrize("number", [0, 2, "1", [1], None, 1.0])
def test_cancel_unknown_waiting(run, number):
    book(run, 0, 100)
    wait(run)
    assert run("cancel_waiting", waiting=number) == refused("unknown_waiting")
    assert waiting_numbers(run) == [1]


def test_waiting_of_each_room_and_of_unknown_room(run):
    run("add_room", room="red", seats=8)
    book(run, 0, 100)
    wait(run)
    assert waiting(run, room="red") == []
    assert run("waiting", room="nowhere") == refused("unknown_room")
    assert run("waiting", room="nowhere", first=0) == refused("bad_value")


def block(run, start=600, end=720, room="blue"):
    return run("block", room=room, start=start, end=end)


def blocks(run, room="blue", **fields):
    return run("blocks", room=room, **fields)


def test_blocks_are_numbered_and_listed_highest_first(run):
    run("add_room", room="red", seats=8)
    assert block(run) == {"ok": True, "block": 1}
    assert block(run, room="red") == {"ok": True, "block": 2}
    assert block(run, 0, 5000) == {"ok": True, "block": 3}
    assert blocks(run) == {"ok": True, "blocks": [
        {"block": 3, "start": 0, "end": 5000},
        {"block": 1, "start": 600, "end": 720},
    ]}
    assert [b["block"] for b in blocks(run, first=1)["blocks"]] == [3]


@pytest.mark.parametrize("start,end", [(-1, 5), (5, 5), (1.5, 5), (1, "5")])
def test_bad_block_times_come_before_unknown_room(run, start, end):
    assert block(run, start, end, room="red") == refused("bad_value")


def test_block_and_blocks_of_unknown_room(run):
    assert block(run, room="red") == refused("unknown_room")
    assert blocks(run, room="red") == refused("unknown_room")
    assert block(run)["block"] == 1


def test_block_cancels_overlapping_bookings_only(run):
    run("add_room", room="red", seats=8)
    run("set_gap", room="blue", minutes=30)
    book(run, 690, 750)
    book(run, 540, 600)
    book(run, 750 + 30, 900)
    book(run, 600, 660, room="red")
    book(run, 630, 660 - 1, person="bob")
    assert block(run) == {"ok": True, "block": 1}
    assert listed(run) == [2, 3]
    assert len(run("bookings", room="red")["bookings"]) == 1
    cancelled = [m for m in run("messages", person="ann")["messages"]
                 if m["kind"] == "cancelled"]
    assert [m["booking"] for m in cancelled] == [1]


def test_block_messages_are_sent_by_booking_number(run):
    book(run, 660, 700)
    book(run, 600, 660)
    block(run)
    sent = run("messages", person="ann")["messages"][2:]
    assert [(m["kind"], m["booking"]) for m in sent] == [
        ("cancelled", 1), ("cancelled", 2)]


def test_block_over_several_days_ends_a_series(run):
    series(run, every=1)
    block(run, 0, 3 * 1440)
    assert listed(run) == []
    assert cancel_series(run) == refused("unknown_series")


@pytest.mark.parametrize("start,end,fits", [
    (500, 570, True), (500, 571, False), (750, 800, True), (749, 800, False)])
def test_gap_is_kept_from_blocks(run, start, end, fits):
    set_gap(run, 30)
    block(run)
    assert book(run, start, end).get("error") == (None if fits else "blocked")


def test_bookings_within_the_gap_of_a_block_stay(run):
    set_gap(run, 30)
    book(run, 540, 600)
    book(run, 720, 780)
    block(run)
    assert listed(run) == [1, 2]


def test_gap_set_after_a_block_counts_but_cancels_nothing(run):
    book(run, 540, 600)
    block(run)
    set_gap(run, 30)
    assert listed(run) == [1]
    assert book(run, 720, 780) == refused("blocked")


def test_move_series_and_swap_keep_the_gap_from_blocks(run):
    set_gap(run, 30)
    run("add_room", room="red", seats=8)
    book(run, 720, 780)
    book(run, 0, 60, room="red")
    block(run)
    assert run("move", booking=2, room="blue", start=500, end=571) == refused("blocked")
    assert series(run, 500, 571) == refused("blocked")
    assert swap(run) == refused("blocked")
    assert listed(run) == [1]


def test_blocked_comes_after_outside_hours_and_before_over_quota(run):
    book(run, 720, 780)
    block(run)
    set_quota(run, 0)
    run("set_hours", open=480, close=1080)
    assert book(run, 0, 720) == refused("outside_hours")
    assert book(run, 600, 780) == refused("blocked")
    assert book(run, 600, 780, wait=True) == refused("blocked")


def test_move_and_series_respect_blocks(run):
    book(run, 0, 60)
    block(run, 1440 + 600, 1440 + 720)
    assert run("move", booking=1, room="blue", start=2040, end=2100) == refused("blocked")
    assert series(run, 600, 660, every=1) == refused("blocked")
    assert listed(run) == [1]


def test_free_keeps_the_gap_from_blocks(run):
    run("set_gap", room="blue", minutes=30)
    block(run)
    assert run("free", room="blue")["free"] == [
        {"start": 0, "end": 570}, {"start": 750, "end": 1440}]


def test_unblock_ends_a_block(run):
    block(run)
    assert run("unblock", block=1) == OK
    assert blocks(run) == {"ok": True, "blocks": []}
    assert run("unblock", block=1) == refused("unknown_block")
    assert book(run, 600, 720)["ok"]
    assert block(run)["block"] == 2


@pytest.mark.parametrize("number", [0, 99, "1", [1]])
def test_unblock_unknown_block(run, number):
    block(run)
    assert run("unblock", block=number) == refused("unknown_block")


def test_waiting_request_waits_until_unblocked(run):
    book(run, 600, 660)
    wait(run, 600, 660)
    block(run)
    assert waiting_numbers(run) == [1]
    assert listed(run) == []
    run("unblock", block=1)
    assert waiting_numbers(run) == []
    assert listed(run) == [2]


def test_block_lets_waiting_requests_outside_it_in(run):
    book(run, 540, 660)
    wait(run, 540, 600)
    block(run)
    assert listed(run) == [2]


def remove(run, room="blue"):
    return run("remove_room", room=room)


def test_remove_room(run):
    assert remove(run) == OK
    assert run("rooms") == {"ok": True, "rooms": []}
    assert run("bookings", room="blue") == refused("unknown_room")
    assert book(run, 0, 60) == refused("unknown_room")
    assert remove(run) == refused("unknown_room")


def test_remove_room_cancels_its_bookings_by_number(run):
    run("add_room", room="red", seats=8)
    book(run, 600, 660)
    book(run, 0, 60, room="red")
    book(run, 0, 60)
    remove(run)
    sent = run("messages", person="ann")["messages"][3:]
    assert [(m["kind"], m["booking"], m["room"]) for m in sent] == [
        ("cancelled", 1, "blue"), ("cancelled", 3, "blue")]
    assert len(run("bookings", room="red")["bookings"]) == 1


def test_remove_room_ends_its_waiting_requests_only(run):
    run("add_room", room="red", seats=8)
    book(run, 600, 660)
    wait(run, 600, 660)
    book(run, 600, 660, room="red")
    wait(run, 600, 660, room="red")
    remove(run)
    run("add_room", room="blue", seats=8)
    assert run("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert listed(run) == []
    assert run("waiting", room="blue")["waiting"] == []
    assert [w["waiting"] for w in run("waiting", room="red")["waiting"]] == [2]


def test_new_room_of_the_same_name_has_nothing_of_the_old_one(run):
    run("set_gap", room="blue", minutes=30)
    book(run, 0, 60)
    block(run)
    remove(run)
    assert run("add_room", room="blue", seats=2) == OK
    assert listed(run) == []
    assert blocks(run)["blocks"] == []
    assert run("unblock", block=1) == refused("unknown_block")
    assert run("free", room="blue")["free"] == [{"start": 0, "end": 1440}]
    assert run("set_gap", room="blue", minutes=0)["before"] == 0
    assert book(run, 600, 720)["booking"] == 2
    assert block(run, 0, 60)["block"] == 2


def test_remove_room_frees_quota_for_waiting_requests_elsewhere(run):
    run("add_room", room="red", seats=8)
    set_quota(run, 60)
    book(run, 600, 660, person="bob", room="red")
    wait(run, 600, 660, room="red")
    book(run, 0, 60)
    run("cancel", booking=1)
    assert run("bookings", room="red")["bookings"] == []
    remove(run)
    assert [b["person"] for b in run("bookings", room="red")["bookings"]] == ["ann"]


def test_remove_room_ends_a_series(run):
    series(run, every=1)
    remove(run)
    assert cancel_series(run) == refused("unknown_series")


def swap(run, first=1, second=2):
    return run("swap", first=first, second=second)


def swapped(minutes):
    return {"ok": True, "minutes": minutes}


def two_bookings(run):
    """Booking 1 of ann in blue, booking 2 of bob (2 people) in red."""
    run("add_room", room="red", seats=4)
    book(run, 100, 200)
    book(run, 300, 330, room="red", person="bob", people=2)


def test_swap_exchanges_rooms_and_times(run):
    two_bookings(run)
    assert swap(run) == swapped(130)
    assert run("bookings", room="blue")["bookings"] == [
        {"booking": 2, "start": 100, "end": 200, "person": "bob", "people": 2}]
    assert run("bookings", room="red")["bookings"] == [
        {"booking": 1, "start": 300, "end": 330, "person": "ann", "people": 1}]


def test_swap_tells_both_persons_in_the_order_of_numbers(run):
    two_bookings(run)
    swap(run, 2, 1)
    assert messages(run)[1:] == [message("moved", 1, 300, 330, room="red")]
    assert messages(run, "bob")[1:] == [message("moved", 2, 100, 200)]


def test_swap_minutes_count_a_person_once(run):
    book(run, 0, 10)
    book(run, 20, 50)
    assert swap(run) == swapped(40)
    assert listed(run) == [2, 1]


def test_old_places_are_no_obstacle_to_each_other_despite_gap(run):
    book(run, 100, 200)
    book(run, 210, 250, person="bob")
    set_gap(run, 10)
    assert swap(run) == swapped(140)


@pytest.mark.parametrize("first,second", [(1, 1), (9, 9)])
def test_swap_of_the_same_booking_twice_is_bad_value(run, first, second):
    book(run, 0, 10)
    assert swap(run, first, second) == refused("bad_value")


@pytest.mark.parametrize("first,second", [(1, 9), (9, 1), ("1", 1), ([1], 1)])
def test_swap_of_unknown_booking(run, first, second):
    book(run, 0, 10)
    assert swap(run, first, second) == refused("unknown_booking")


def assert_refused_swap_changes_nothing(run, code):
    def state_now():
        return [run("bookings", room=room) for room in ("blue", "red")], \
            messages(run), messages(run, "bob")

    before_swap = state_now()
    assert swap(run) == refused(code)
    assert swap(run, 2, 1) == refused(code)
    assert state_now() == before_swap


def test_swap_needs_seats_in_both_places(run):
    run("add_room", room="red", seats=1)
    book(run, 100, 200, people=2)
    book(run, 100, 200, room="red", person="bob")
    assert_refused_swap_changes_nothing(run, "too_small")


def test_swap_respects_opening_hours(run):
    two_bookings(run)
    set_hours(run, 0, 250)
    assert_refused_swap_changes_nothing(run, "outside_hours")


def test_swap_respects_quota_of_the_new_time(run):
    two_bookings(run)
    set_quota(run, 99, person="bob")
    assert_refused_swap_changes_nothing(run, "over_quota")


def test_swap_counts_both_new_times_towards_one_quota(run):
    book(run, 0, 60)
    book(run, WEEK, WEEK + 30)
    set_quota(run, 60)
    assert swap(run) == swapped(90)


def test_swap_new_places_keep_the_gap_between_each_other(run):
    book(run, 100, 200)
    book(run, 205, 250, person="bob")
    set_gap(run, 10)
    assert_refused_swap_changes_nothing(run, "taken")


def test_swap_keeps_the_gap_to_other_bookings(run):
    run("add_room", room="red", seats=8)
    book(run, 100, 200)
    book(run, 100, 200, room="red", person="bob")
    book(run, 205, 250, person="cem")
    set_gap(run, 10)
    assert_refused_swap_changes_nothing(run, "taken")


@pytest.mark.parametrize("big_first", [True, False])
def test_swap_answers_the_earliest_error_of_both_places(run, big_first):
    run("add_room", room="red", seats=1)
    book(run, 100, 200, people=2 if big_first else 1)
    book(run, 300, 400, room="red", person="bob")
    set_hours(run, 0, 350)
    if not big_first:
        set_quota(run, 0)
    expected = "too_small" if big_first else "outside_hours"
    assert swap(run) == refused(expected)
    assert swap(run, 2, 1) == refused(expected)


def test_swapped_booking_stays_in_its_series(run):
    series(run, times=1)
    book(run, 700, 800)
    swap(run)
    assert cancel_series(run) == {"ok": True, "cancelled": 1}
    assert listed(run) == [2]


def test_swap_lets_waiting_requests_in(run):
    run("add_room", room="red", seats=8)
    set_quota(run, 200)
    book(run, 0, 100)
    book(run, 0, 50, room="red", person="bob")
    book(run, 200, 300, person="bob")
    wait(run, 200, 250)
    book(run, 300, 400)
    run("cancel", booking=3)
    assert waiting_numbers(run) == [1]  # ann's quota is full
    assert swap(run)["ok"]
    assert waiting_numbers(run) == []


def find(run, people=1, minutes=60, **more):
    return run("find", people=people, minutes=minutes, **more)


def found(start, room="blue"):
    return {"ok": True, "room": room, "start": start}


def test_find_in_an_empty_room_on_today_and_another_day(run):
    assert find(run) == found(0)
    assert find(run, day=2) == found(2 * 1440)


def test_find_takes_the_earliest_time_before_the_room_order(run):
    run("add_room", room="red", seats=4)
    book(run, 0, 100)
    assert find(run) == found(0, "red")


def test_find_prefers_more_seats_then_name_at_the_same_time(run):
    run("add_room", room="red", seats=4)
    run("add_room", room="ash", seats=8)
    assert find(run, people=4) == found(0, "ash")
    run("add_room", room="red2", seats=20)
    assert find(run, people=4) == found(0, "red2")


def test_find_needs_enough_seats(run):
    assert find(run, people=8) == found(0)
    assert find(run, people=9) == refused("nothing_free")


def test_find_without_any_room(run):
    remove(run)
    assert find(run) == refused("nothing_free")


def test_find_needs_a_stretch_that_is_long_enough(run):
    set_hours(run, 480, 720)
    book(run, 540, 600)
    assert find(run, minutes=60) == found(480)
    assert find(run, minutes=61) == found(600)
    assert find(run, minutes=120) == found(600)
    assert find(run, minutes=121) == refused("nothing_free")


def test_find_respects_gap_and_blocks(run):
    set_gap(run, 10)
    book(run, 0, 100)
    run("block", room="blue", start=150, end=200)
    assert find(run, minutes=30) == found(110)
    assert find(run, minutes=31) == found(210)


def test_find_ignores_quotas(run):
    set_quota(run, 0)
    assert find(run) == found(0)


def test_find_books_nothing(run):
    find(run)
    assert listed(run) == []


@pytest.mark.parametrize("fields", [
    {"people": 0}, {"people": 1.5}, {"people": None},
    {"minutes": 0}, {"minutes": "60"}, {"day": -1}, {"day": None},
])
def test_find_bad_values_come_before_nothing_free(run, fields):
    remove(run)
    assert find(run, **fields) == refused("bad_value")
