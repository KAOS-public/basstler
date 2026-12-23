import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from system import Booking, System, answer  # noqa: E402

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def booked(number, minutes):
    return {**OK, "booking": number, "minutes": minutes}


@pytest.fixture
def run():
    system = System()

    def send(do, **fields):
        if do == "add_room":
            fields.setdefault("seats", 8)
        return answer(system, {"do": do, **fields})

    send("add_room", room="blue")
    return send


def book(run, start, end, room="blue", person="ann"):
    return run("book", room=room, start=start, end=end, person=person)


def numbers(run, **fields):
    listed = run("bookings", room="blue", **fields)["bookings"]
    return [entry["booking"] for entry in listed]


def test_program_answers_each_line_before_the_next():
    with subprocess.Popen(
        [sys.executable, "main.py"], cwd=ROOT, text=True,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    ) as process:
        for expected in (OK, refused("exists")):
            process.stdin.write('{"do": "add_room", "room": "blue", "seats": 8}\n')
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == expected
        process.stdin.close()
        assert process.wait(timeout=10) == 0


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_room_names(run, name):
    assert run("add_room", room=name) == refused("bad_value")


def test_room_name_is_stripped_when_made(run):
    name = "a" * 12
    assert run("add_room", room=f"  {name} ") == OK
    assert run("add_room", room=name) == refused("exists")
    assert run("add_room", room=" blue") == refused("exists")
    assert run("add_room", room="Blue") == OK


def test_lookup_takes_the_name_as_given(run):
    assert run("bookings", room=" blue") == refused("unknown_room")
    assert book(run, 0, 1, room="blue ") == refused("unknown_room")


def test_book_and_list_sorted_by_start(run):
    assert book(run, 600, 660, person="bob") == booked(1, 60)
    assert book(run, 540, 600) == booked(2, 60)
    assert run("bookings", room="blue") == {**OK, "bookings": [
        {"booking": 2, "start": 540, "end": 600, "person": "ann", "people": 1},
        {"booking": 1, "start": 600, "end": 660, "person": "bob", "people": 1},
    ]}


@pytest.mark.parametrize("start, end", [
    (599, 601), (500, 541), (550, 560), (500, 700), (540, 600),
])
def test_overlap_is_taken(run, start, end):
    book(run, 540, 600)
    assert book(run, start, end) == refused("taken")


def test_rooms_are_independent_and_share_numbers(run):
    run("add_room", room="red")
    book(run, 0, 60)
    assert book(run, 0, 60, room="red") == booked(2, 120)
    assert numbers(run) == [1]


def test_refusal_uses_no_number(run):
    book(run, 0, 60)
    book(run, 0, 60)
    assert book(run, 60, 120) == booked(2, 120)


@pytest.mark.parametrize("start, end", [
    (-1, 5), (5, 5), (6, 5), (1.5, 5), (0, "5"), (None, 5),
    (0, float("inf")),
])
def test_bad_times(run, start, end):
    assert book(run, start, end) == refused("bad_value")


def test_integral_float_is_a_whole_number(run):
    book(run, 540.0, 600.0)
    listed = run("bookings", room="blue")["bookings"]
    assert json.dumps(listed[0]["start"]) == "540"


def test_cancel(run):
    book(run, 0, 60)
    assert run("cancel", booking=1) == OK
    assert run("cancel", booking=1) == refused("unknown_booking")
    assert numbers(run) == []
    assert book(run, 0, 60) == booked(2, 60)


@pytest.mark.parametrize("number", [7, 0, "1", None, [1], {}, 1.5])
def test_cancel_unknown(run, number):
    book(run, 0, 60)
    assert run("cancel", booking=number) == refused("unknown_booking")
    assert numbers(run) == [1]


def test_first_cuts_the_list(run):
    book(run, 60, 120)
    book(run, 0, 60)
    assert numbers(run, first=1) == [2]
    assert numbers(run, first=9) == [2, 1]


@pytest.mark.parametrize("first", [0, -1, 1.5, "1", None])
def test_bad_first_comes_before_unknown_room(run, first):
    assert run("bookings", room="no", first=first) == refused("bad_value")


def test_first_is_ignored_by_commands_that_change(run):
    assert run("add_room", room="red", first=0) == OK


def test_bad_value_before_unknown_room(run):
    assert book(run, 5, 5, room="no") == refused("bad_value")


@pytest.mark.parametrize("do", ["fly", "", None, ["book"]])
def test_unknown_command(run, do):
    assert run(do, first=0) == refused("unknown_command")


def room_names(run, **fields):
    return [entry["room"] for entry in run("rooms", **fields)["rooms"]]


def test_rooms_sorted_by_most_seats_then_name(run):
    for name, seats in [("red", 2), ("ant", 8), ("Zoo", 8), ("big", 20.0)]:
        run("add_room", room=name, seats=seats)
    assert room_names(run) == ["big", "Zoo", "ant", "blue", "red"]
    assert run("rooms", first=1) == {
        **OK, "rooms": [{"room": "big", "seats": 20}]}
    assert json.dumps(run("rooms")["rooms"][0]["seats"]) == "20"


def test_no_rooms():
    assert answer(System(), {"do": "rooms"}) == {**OK, "rooms": []}


def test_bad_first_for_rooms(run):
    assert run("rooms", first=0) == refused("bad_value")


@pytest.mark.parametrize("seats", [0, -1, 1.5, "8", None])
def test_bad_seats_come_before_exists(run, seats):
    assert run("add_room", room="blue", seats=seats) == refused("bad_value")
    assert run("add_room", room="red", seats=seats) == refused("bad_value")
    assert room_names(run) == ["blue"]


@pytest.mark.parametrize("people", [0, -1, 1.5, "2", None])
def test_bad_people_come_before_unknown_room(run, people):
    assert run("book", room="no", start=0, end=1, person="ann",
               people=people) == refused("bad_value")


def test_people_up_to_the_seats(run):
    wanted = {"room": "blue", "start": 0, "end": 60, "person": "ann"}
    assert run("book", **wanted, people=9) == refused("too_small")
    assert run("book", **wanted, people=8.0) == booked(1, 60)
    listed = run("bookings", room="blue")["bookings"]
    assert json.dumps(listed[0]["people"]) == "8"
    # too_small comes before taken
    assert run("book", **wanted, people=9) == refused("too_small")
    assert run("book", **wanted, people=8) == refused("taken")


def set_hours(run, opening, closing):
    return run("set_hours", open=opening, close=closing)


def before(opening, closing):
    return {**OK, "before": {"open": opening, "close": closing}}


def test_set_hours_answers_the_hours_until_then(run):
    assert set_hours(run, 480.0, 1080) == before(0, 1440)
    answered = set_hours(run, 0, 1440)
    assert answered == before(480, 1080)
    assert json.dumps(answered["before"]["open"]) == "480"


@pytest.mark.parametrize("opening, closing", [
    (-1, 60), (60, 60), (61, 60), (0, 1441), (1.5, 60), (0, "60"),
    (None, 60), (0, None),
])
def test_bad_hours_change_nothing(run, opening, closing):
    assert set_hours(run, opening, closing) == refused("bad_value")
    assert set_hours(run, 0, 1440) == before(0, 1440)


@pytest.mark.parametrize("day", [0, 3])
@pytest.mark.parametrize("start, end, allowed", [
    (480, 1080, True), (479, 600, False), (600, 1081, False),
    (0, 60, False), (1080, 1140, False),
])
def test_booking_within_the_hours_of_each_day(run, day, start, end, allowed):
    set_hours(run, 480, 1080)
    answered = book(run, day * 1440 + start, day * 1440 + end)
    expected = booked(1, end - start) if allowed else refused("outside_hours")
    assert answered == expected


def test_booking_lies_within_one_day(run):
    assert book(run, 1439, 1441) == refused("outside_hours")
    assert book(run, 0, 2880) == refused("outside_hours")
    assert book(run, 1440, 2880) == booked(1, 1440)
    assert book(run, 0, 1440) == booked(2, 2880)


def test_outside_hours_comes_after_too_small_and_before_taken(run):
    book(run, 0, 600)
    set_hours(run, 480, 1080)
    wanted = {"room": "blue", "start": 0, "end": 60, "person": "ann"}
    assert run("book", **wanted, people=9) == refused("too_small")
    assert run("book", **wanted) == refused("outside_hours")


def test_existing_bookings_stay_when_the_hours_change(run):
    book(run, 0, 600)
    set_hours(run, 480, 1080)
    assert numbers(run) == [1]
    assert book(run, 540, 660) == refused("taken")
    assert run("cancel", booking=1) == OK


def moved(minutes):
    return {**OK, "minutes": minutes}


def move(run, start, end, room="blue", booking=1, **fields):
    return run("move", booking=booking, room=room, start=start, end=end,
               **fields)


def listing(run, room="blue"):
    return run("bookings", room=room)["bookings"]


def test_minutes_are_of_the_person_over_all_rooms_and_times(run):
    run("add_room", room="red")
    book(run, 0, 60)
    book(run, 60, 90, person="bob")
    assert book(run, 1440, 1450, room="red") == booked(3, 70)
    run("cancel", booking=1)
    assert run("book", room="red", start=0, end=5, person="ann",
               people=3) == booked(4, 15)
    assert book(run, 200, 201, person="Ann") == booked(5, 1)


def test_move_keeps_number_person_and_people(run):
    run("add_room", room="red")
    run("book", room="blue", start=0, end=60, person="ann", people=3)
    book(run, 100, 110)
    assert move(run, 600.0, 690, room="red", booking=1.0,
                person="bob", people=9) == moved(100)
    assert json.dumps(listing(run, "red")) == json.dumps([
        {"booking": 1, "start": 600, "end": 690, "person": "ann", "people": 3},
    ])
    assert numbers(run) == [2]
    assert book(run, 0, 60) == booked(3, 160)


@pytest.mark.parametrize("start, end", [(0, 60), (30, 90), (0, 120)])
def test_own_old_time_is_no_obstacle(run, start, end):
    book(run, 0, 60)
    assert move(run, start, end) == moved(end - start)


@pytest.mark.parametrize("fields, code", [
    ({"start": 5, "end": 5, "room": "no", "booking": 9}, "bad_value"),
    ({"start": -1, "room": "no"}, "bad_value"),
    ({"room": "no", "booking": 9}, "unknown_room"),
    ({"room": "blue "}, "unknown_room"),
    ({"booking": 9, "room": "tiny"}, "unknown_booking"),
    ({"booking": "1"}, "unknown_booking"),
    ({"booking": [1]}, "unknown_booking"),
    ({"room": "tiny", "start": 0, "end": 60}, "too_small"),
    ({"start": 0, "end": 60}, "outside_hours"),
    ({"start": 1000, "end": 1500}, "outside_hours"),
    ({"start": 650, "end": 700}, "taken"),
])
def test_refused_move_changes_nothing(run, fields, code):
    run("add_room", room="tiny", seats=1)
    run("book", room="blue", start=500, end=600, person="ann", people=2)
    book(run, 660, 720, person="bob")
    set_hours(run, 480, 1080)
    unchanged = listing(run)
    wanted = {"booking": 1, "room": "blue", "start": 800, "end": 860}
    assert run("move", **{**wanted, **fields}) == refused(code)
    assert listing(run) == unchanged
    assert listing(run, "tiny") == []


def test_cancelled_booking_cannot_be_moved(run):
    book(run, 0, 60)
    run("cancel", booking=1)
    assert move(run, 0, 60) == refused("unknown_booking")


def test_booking_outside_hours_can_be_moved_inside(run):
    book(run, 0, 60)
    book(run, 100, 160)
    set_hours(run, 480, 1080)
    assert move(run, 0, 60) == refused("outside_hours")
    assert move(run, 480, 540) == moved(120)


def set_gap(run, minutes, room="blue"):
    return run("set_gap", room=room, minutes=minutes)


def gap_before(minutes):
    return {**OK, "before": minutes}


def test_set_gap_answers_the_gap_until_then_for_each_room(run):
    run("add_room", room="red")
    assert set_gap(run, 15.0) == gap_before(0)
    assert json.dumps(set_gap(run, 0)["before"]) == "15"
    assert set_gap(run, 5000) == gap_before(0)
    assert set_gap(run, 1, room="red") == gap_before(0)


@pytest.mark.parametrize("minutes", [-1, 1.5, "15", None, float("inf")])
def test_bad_gap_comes_before_unknown_room_and_changes_nothing(run, minutes):
    set_gap(run, 15)
    assert set_gap(run, minutes) == refused("bad_value")
    assert set_gap(run, minutes, room="no") == refused("bad_value")
    assert set_gap(run, 0) == gap_before(15)


def test_set_gap_of_unknown_room(run):
    assert set_gap(run, 5, room="blue ") == refused("unknown_room")


@pytest.mark.parametrize("start, end, allowed", [
    (30, 85, True), (30, 86, False), (30, 100, False),
    (175, 200, True), (174, 200, False), (160, 200, False),
])
def test_booking_keeps_the_gap_before_and_after(run, start, end, allowed):
    book(run, 100, 160)
    set_gap(run, 15)
    answered = book(run, start, end)
    assert answered["ok"] == allowed
    assert allowed or answered == refused("taken")


def test_gap_holds_across_days_and_only_in_its_room(run):
    run("add_room", room="red")
    set_gap(run, 15)
    book(run, 1380, 1440)
    assert book(run, 1440, 1500) == refused("taken")
    book(run, 0, 60, room="red")
    assert book(run, 60, 90, room="red")["ok"]


def test_existing_bookings_stay_when_the_gap_changes(run):
    book(run, 0, 60)
    book(run, 60, 120)
    set_gap(run, 15)
    assert numbers(run) == [1, 2]
    assert move(run, 0, 60) == refused("taken")
    assert run("cancel", booking=2) == OK
    assert move(run, 0, 60) == moved(60)


def test_move_keeps_the_gap_of_the_new_room(run):
    run("add_room", room="red")
    set_gap(run, 15, room="red")
    book(run, 0, 60)
    book(run, 100, 160, room="red")
    assert move(run, 40, 86, room="red") == refused("taken")
    assert listing(run, "red")[0]["booking"] == 2
    assert move(run, 40, 85, room="red")["ok"]
    assert move(run, 30, 80, room="red")["ok"]


def free(run, **fields):
    return run("free", **{"room": "blue", **fields})


def stretches(*pairs):
    return {**OK, "free": [{"start": s, "end": e} for s, e in pairs]}


def test_free_lies_between_bookings_within_the_hours(run):
    set_hours(run, 480, 1080)
    assert free(run) == stretches((480, 1080))
    book(run, 600, 660)
    book(run, 540, 600)
    assert free(run, day=0) == stretches((480, 540), (660, 1080))
    assert free(run, day=2.0) == stretches((3360, 3960))
    assert free(run, first=1) == stretches((480, 540))
    run("cancel", booking=1)
    assert free(run) == stretches((480, 540), (600, 1080))


def test_free_keeps_the_gap_also_across_days(run):
    book(run, 100, 160)
    book(run, 1430, 1440)
    book(run, 2885, 2900)
    set_gap(run, 15)
    assert free(run) == stretches((0, 85), (175, 1415))
    assert free(run, day=1) == stretches((1455, 2870))


def test_free_counts_bookings_outside_the_hours(run):
    book(run, 400, 470)
    set_gap(run, 30)
    set_hours(run, 480, 600)
    assert free(run) == stretches((500, 600))
    set_gap(run, 200)
    assert free(run) == stretches()


def test_free_is_per_room_and_ignores_seats(run):
    run("add_room", room="red", seats=1)
    book(run, 0, 1440)
    assert free(run) == stretches()
    assert free(run, room="red") == stretches((0, 1440))


@pytest.mark.parametrize("fields", [
    {"day": -1}, {"day": 1.5}, {"day": "0"}, {"day": None}, {"first": 0},
])
def test_bad_free_values_come_before_unknown_room(run, fields):
    assert free(run, room="no", **fields) == refused("bad_value")


def test_free_of_unknown_room(run):
    assert free(run, room="blue ") == refused("unknown_room")


@pytest.mark.parametrize("gap", [0, 1, 7, 40])
def test_free_agrees_with_book(run, gap):
    for start, end in [(1430, 1440), (1500, 1510), (1511, 1530), (1600, 1620)]:
        book(run, start, end)
    set_hours(run, 5, 200)
    set_gap(run, gap)
    accepted = set()
    for minute in range(1440, 2880):
        answered = book(run, minute, minute + 1)
        if answered["ok"]:
            accepted.add(minute)
            run("cancel", booking=answered["booking"])
    listed = free(run, day=1)["free"]
    assert accepted == {
        m for s in listed for m in range(s["start"], s["end"])}
    for stretch in listed:
        answered = book(run, stretch["start"], stretch["end"])
        assert answered["ok"]
        run("cancel", booking=answered["booking"])


def messages(run, person="ann", **fields):
    return run("messages", person=person, **fields)


def sent(*entries):
    keys = ("kind", "booking", "room", "start", "end")
    return {**OK, "messages": [dict(zip(keys, entry)) for entry in entries]}


def test_messages_tell_of_booking_moving_and_cancelling(run):
    run("add_room", room="red")
    book(run, 540, 600)
    move(run, 600, 660, room="red", person="bob")
    move(run, 600, 660, room="red")
    run("cancel", booking=1.0)
    assert messages(run) == sent(
        ("booked", 1, "blue", 540, 600),
        ("moved", 1, "red", 600, 660),
        ("moved", 1, "red", 600, 660),
        ("cancelled", 1, "red", 600, 660),
    )
    assert messages(run, "bob") == sent()
    assert messages(run, first=1) == sent(("booked", 1, "blue", 540, 600))


@pytest.mark.parametrize("do", ["move", "cancel"])
def test_messages_answer_the_booking_as_a_whole_number(run, do):
    book(run, 0, 60)
    run(do, booking=1.0, room="blue", start=60.0, end=120.0)
    last = messages(run)["messages"][-1]
    numbers_sent = [last["booking"], last["start"], last["end"]]
    assert all(type(value) is int for value in numbers_sent)


def test_messages_go_to_the_person_of_the_booking(run):
    book(run, 0, 60)
    book(run, 60, 120, person="bob")
    assert messages(run, "bob") == sent(("booked", 2, "blue", 60, 120))
    assert messages(run, "Ann") == sent()


def test_refused_and_other_commands_send_nothing(run):
    book(run, 0, 60)
    book(run, 0, 60)
    move(run, 5, 5)
    run("cancel", booking=9)
    set_hours(run, 480, 600)
    set_gap(run, 5)
    assert messages(run) == sent(("booked", 1, "blue", 0, 60))


def test_bad_first_for_messages(run):
    assert messages(run, first=0) == refused("bad_value")


def test_messages_of_one_command_go_by_booking_number():
    system = System()
    later = Booking("blue", 0, 60, "ann", 1)
    system.put_booking(2, later)
    system.put_booking(1, later._replace(start=60, end=120))
    system.send_messages()
    assert [m.booking for _, m in system.messages] == [1, 2]


def series(run, start=540, end=600, every=7, times=3, **fields):
    fields = {"room": "blue", "person": "ann", **fields}
    return run("book_series", start=start, end=end, every=every, times=times,
               **fields)


def series_booked(number, booking_numbers, minutes):
    return {**OK, "series": number, "bookings": booking_numbers,
            "minutes": minutes}


def cancel_series(run, number=1):
    return run("cancel_series", series=number)


def cancelled(count):
    return {**OK, "cancelled": count}


def test_series_books_every_so_many_days(run):
    book(run, 0, 60)
    assert series(run, people=2, first=1) == series_booked(1, [2, 3, 4], 240)
    listed = run("bookings", room="blue")["bookings"][1:]
    assert [(b["start"], b["end"], b["people"]) for b in listed] == [
        (540, 600, 2), (10620, 10680, 2), (20700, 20760, 2)]
    assert series(run, start=600, end=660, times=1.0, every=1.0) == (
        series_booked(2, [5], 300))


@pytest.mark.parametrize("field", ["every", "times", "people"])
@pytest.mark.parametrize("value", [0, -1, 1.5, "2", None])
def test_bad_series_values_come_before_unknown_room(run, field, value):
    assert series(run, room="no", **{field: value}) == refused("bad_value")


def test_bad_series_times_and_unknown_room(run):
    assert series(run, start=5, end=5, room="no") == refused("bad_value")
    assert series(run, room="no") == refused("unknown_room")


@pytest.mark.parametrize("fields, code", [
    ({"people": 9}, "too_small"),
    ({"start": 1400, "end": 1500}, "outside_hours"),
    ({}, "taken"),
])
def test_refused_series_changes_nothing(run, fields, code):
    book(run, 10620, 10680, person="bob")  # in the way of the second one
    assert series(run, **fields) == refused(code)
    assert numbers(run) == [1]
    assert messages(run) == sent()
    assert cancel_series(run) == refused("unknown_series")
    assert series(run, start=0, end=60) == series_booked(1, [2, 3, 4], 180)


def test_series_keeps_the_gap_between_its_own_bookings(run):
    set_gap(run, 1381)
    assert series(run, every=1) == refused("taken")
    assert numbers(run) == []
    set_gap(run, 1380)
    assert series(run, every=1) == series_booked(1, [1, 2, 3], 180)


def test_cancel_series_cancels_what_is_left_also_moved_ones(run):
    run("add_room", room="red")
    series(run)
    book(run, 0, 60)
    run("cancel", booking=1)
    move(run, 0, 60, room="red", booking=2)
    set_hours(run, 0, 1)
    assert cancel_series(run, 1.0) == cancelled(2)
    assert numbers(run) == [4]
    assert listing(run, "red") == []
    assert cancel_series(run) == refused("unknown_series")


def test_series_numbers_are_not_used_again(run):
    series(run, times=1)
    run("cancel", booking=1)
    assert cancel_series(run) == refused("unknown_series")
    assert series(run, times=1) == series_booked(2, [2], 60)


@pytest.mark.parametrize("number", [2, 0, "1", None, [1], {}, 1.5])
def test_cancel_unknown_series(run, number):
    book(run, 0, 60)
    series(run, times=1)
    assert cancel_series(run, number) == refused("unknown_series")
    assert numbers(run) == [1, 2]


def test_series_sends_a_message_for_each_booking(run):
    series(run, times=2)
    cancel_series(run)
    assert messages(run) == sent(
        ("booked", 1, "blue", 540, 600),
        ("booked", 2, "blue", 10620, 10680),
        ("cancelled", 1, "blue", 540, 600),
        ("cancelled", 2, "blue", 10620, 10680),
    )


WEEK = 7 * 1440


def set_quota(run, minutes, person="ann"):
    return run("set_quota", person=person, minutes=minutes)


def quota_before(minutes):
    return {**OK, "before": minutes}


def test_set_quota_answers_the_quota_until_then_for_each_person(run):
    assert set_quota(run, 300) == quota_before(None)
    assert set_quota(run, 0.0) == quota_before(300)
    assert set_quota(run, 60, person="bob") == quota_before(None)
    assert set_quota(run, None) == quota_before(0)
    assert set_quota(run, 10) == quota_before(None)


@pytest.mark.parametrize("minutes", [-1, 1.5, "60", float("inf")])
def test_bad_quota_changes_nothing(run, minutes):
    set_quota(run, 60)
    assert set_quota(run, minutes) == refused("bad_value")
    assert set_quota(run, None) == quota_before(60)


def test_quota_is_per_person_and_week_over_all_rooms(run):
    run("add_room", room="red")
    set_quota(run, 120)
    assert book(run, 0, 60) == booked(1, 60)
    last_day = WEEK - 1440
    assert book(run, last_day, last_day + 60, room="red") == booked(2, 120)
    assert book(run, 100, 101) == refused("over_quota")
    assert book(run, 100, 300, person="bob") == booked(3, 200)
    assert book(run, WEEK, WEEK + 120) == booked(4, 240)
    assert book(run, 2 * WEEK, 2 * WEEK + 121) == refused("over_quota")


def test_cancelled_bookings_do_not_count_for_the_quota(run):
    set_quota(run, 60)
    book(run, 0, 60)
    run("cancel", booking=1)
    assert book(run, 100, 160) == booked(2, 60)


def test_over_quota_comes_after_outside_hours_and_before_taken(run):
    book(run, 540, 600, person="bob")
    set_quota(run, 0)
    assert book(run, 540, 600) == refused("over_quota")
    set_hours(run, 480, 1080)
    assert book(run, 0, 60) == refused("outside_hours")


def test_move_counts_the_new_week_without_the_old_time(run):
    set_quota(run, 60)
    book(run, 0, 60)
    book(run, WEEK, WEEK + 60)
    assert move(run, 30, 90) == moved(120)
    assert move(run, 30, 91) == refused("over_quota")
    assert move(run, WEEK + 100, WEEK + 101) == refused("over_quota")
    assert move(run, 2 * WEEK, 2 * WEEK + 60) == moved(120)


def test_existing_bookings_stay_when_the_quota_is_lowered(run):
    book(run, 0, 60)
    set_quota(run, 30)
    assert numbers(run) == [1]
    assert move(run, 0, 60) == refused("over_quota")
    assert move(run, 0, 31) == refused("over_quota")
    assert move(run, 0, 30) == moved(30)


@pytest.mark.parametrize("every, times", [(1, 3), (7, 3)])
def test_series_keeps_the_quota_of_each_week(run, every, times):
    set_quota(run, 120)
    answered = series(run, every=every, times=times)
    if every == 7:
        assert answered == series_booked(1, [1, 2, 3], 180)
    else:
        assert answered == refused("over_quota")
        assert numbers(run) == []
        assert messages(run) == sent()


def test_free_ignores_quotas(run):
    set_quota(run, 0)
    assert run("free", room="blue") == stretches((0, 1440))


def wait(run, start, end, room="blue", person="bob", **fields):
    return run("book", room=room, start=start, end=end, person=person,
               wait=True, **fields)


def waits(number):
    return {**OK, "waiting": number}


def waiting_numbers(run, room="blue", **fields):
    listed = run("waiting", room=room, **fields)["waiting"]
    return [entry["waiting"] for entry in listed]


def message_kinds(run, person):
    listed = messages(run, person)["messages"]
    return [(entry["kind"], entry["booking"]) for entry in listed]


def test_taken_booking_waits_without_using_a_booking_number(run):
    book(run, 540, 600)
    assert wait(run, 540, 600) == waits(1)
    assert run("waiting", room="blue") == {**OK, "waiting": [
        {"waiting": 1, "start": 540, "end": 600, "person": "bob",
         "people": 1}]}
    assert numbers(run) == [1]
    assert messages(run, "bob") == sent()
    assert book(run, 600, 660) == booked(2, 120)


def test_free_time_is_booked_at_once_despite_wait(run):
    assert wait(run, 0, 60) == booked(1, 60)
    assert waiting_numbers(run) == []


@pytest.mark.parametrize("value", [False, None, 1, "true"])
def test_only_true_waits(run, value):
    book(run, 0, 60)
    assert run("book", room="blue", start=0, end=60, person="bob",
               wait=value) == refused("taken")


def test_other_errors_refuse_a_waiting_booking(run):
    book(run, 0, 60)
    assert wait(run, 0, 0) == refused("bad_value")
    assert wait(run, 0, 60, room="red") == refused("unknown_room")
    assert wait(run, 0, 60, people=9) == refused("too_small")
    set_hours(run, 480, 1080)
    assert wait(run, 0, 60) == refused("outside_hours")
    set_quota(run, 0, person="bob")
    assert wait(run, 500, 560) == refused("over_quota")
    assert waiting_numbers(run) == []


def test_waiting_list_is_highest_first_per_room_and_can_be_cut(run):
    run("add_room", room="red")
    for room in ("blue", "red"):
        book(run, 0, 60, room=room)
    for number, room in enumerate(("blue", "red", "blue"), start=1):
        assert wait(run, 0, 60, room=room) == waits(number)
    assert waiting_numbers(run) == [3, 1]
    assert waiting_numbers(run, "red") == [2]
    assert waiting_numbers(run, first=1) == [3]
    assert run("waiting", room="green") == refused("unknown_room")
    assert run("waiting", room="green", first=0) == refused("bad_value")


def test_cancel_waiting(run):
    book(run, 0, 60)
    wait(run, 0, 60)
    assert run("cancel_waiting", waiting=1.0) == OK
    for gone in (1, 2, None, [1], "1"):
        answered = run("cancel_waiting", waiting=gone)
        assert answered == refused("unknown_waiting")
    assert wait(run, 0, 60) == waits(2)


def test_waiting_requests_are_booked_in_number_order(run):
    book(run, 0, 120)
    wait(run, 0, 60)
    wait(run, 30, 90, person="cat")
    wait(run, 60, 120)
    assert run("cancel", booking=1) == OK
    assert numbers(run) == [2, 3]
    assert waiting_numbers(run) == [2]
    assert run("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert message_kinds(run, "bob") == [("booked", 2), ("booked", 3)]
    assert messages(run, "cat") == sent()


def test_move_frees_time_and_its_minutes_leave_out_later_bookings(run):
    book(run, 0, 60)
    wait(run, 0, 60, person="ann")
    assert move(run, 100, 160) == moved(60)
    assert numbers(run) == [2, 1]
    assert message_kinds(run, "ann") == [
        ("booked", 1), ("moved", 1), ("booked", 2)]


def test_changed_rules_let_waiting_requests_in(run):
    set_gap(run, 30)
    book(run, 0, 60)
    wait(run, 60, 120)
    set_quota(run, 0, person="bob")
    set_gap(run, 0)
    assert waiting_numbers(run) == [1]
    set_hours(run, 480, 1080)
    set_quota(run, None, person="bob")
    assert waiting_numbers(run) == [1]
    set_hours(run, 0, 1440)
    assert numbers(run) == [1, 2]


def test_refused_command_tries_no_waiting_request(run, monkeypatch):
    tried = []
    monkeypatch.setattr(System, "try_waiting", lambda self: tried.append(1))
    assert run("cancel", booking=9) == refused("unknown_booking")
    assert tried == []
    assert run("rooms")["ok"]
    assert len(tried) == 1


def block(run, start, end, room="blue"):
    return run("block", room=room, start=start, end=end)


def block_made(number):
    return {**OK, "block": number}


def block_list(run, room="blue", **fields):
    return run("blocks", room=room, **fields)["blocks"]


def test_block_cancels_only_overlapping_bookings_of_its_room(run):
    run("add_room", room="red")
    for start, end in [(540, 600), (600, 610), (720, 780), (700, 720)]:
        book(run, start, end, person=f"p{start}")
    book(run, 600, 660, room="red")
    run("cancel", booking=2)
    book(run, 610, 620)
    assert block(run, 600, 720) == block_made(1)
    assert numbers(run) == [1, 3]
    assert message_kinds(run, "p700") == [("booked", 4), ("cancelled", 4)]
    assert len(run("bookings", room="red")["bookings"]) == 1


def test_block_spans_days_whatever_the_hours_are(run):
    set_hours(run, 480, 1080)
    book(run, 1440 + 500, 1440 + 560)
    assert block(run, 0, 3 * 1440) == block_made(1)
    assert numbers(run) == []
    assert book(run, 2 * 1440 + 500, 2 * 1440 + 560) == refused("blocked")


@pytest.mark.parametrize("start, end, allowed", [
    (510, 570, True), (750, 810, True), (511, 571, False),
    (749, 809, False), (540, 600, False), (720, 780, False),
    (630, 640, False),
])
def test_booking_keeps_the_gap_to_blocks(run, start, end, allowed):
    set_gap(run, 30)
    block(run, 600, 720)
    assert book(run, start, end)["ok"] is allowed
    assert allowed or book(run, start, end) == refused("blocked")


def test_blocked_stands_between_outside_hours_and_over_quota(run):
    book(run, 500, 540)
    block(run, 600, 720)
    set_quota(run, 0)
    assert book(run, 500, 660) == refused("blocked")
    set_hours(run, 0, 650)
    assert book(run, 600, 660) == refused("outside_hours")


def test_blocked_booking_does_not_wait(run):
    block(run, 600, 720)
    assert wait(run, 600, 660) == refused("blocked")
    assert waiting_numbers(run) == []


def test_move_and_series_are_blocked(run):
    book(run, 0, 60)
    block(run, 7 * 1440, 7 * 1440 + 100)
    assert move(run, 7 * 1440, 7 * 1440 + 60) == refused("blocked")
    assert series(run, start=100, end=160, times=1)["ok"]
    assert series(run, start=70, end=90) == refused("blocked")
    assert numbers(run) == [1, 2]


def test_free_leaves_out_blocks_with_their_gap(run):
    set_gap(run, 30)
    block(run, 600, 720)
    assert free(run) == stretches((0, 570), (750, 1440))


def test_gap_to_a_block_holds_across_days(run):
    set_gap(run, 30)
    block(run, 1440, 1500)
    assert book(run, 1380, 1411) == refused("blocked")
    assert book(run, 1380, 1410)["ok"]


def test_block_keeps_bookings_within_its_gap(run):
    set_gap(run, 30)
    book(run, 540, 600)
    block(run, 600, 720)
    assert numbers(run) == [1]
    assert move(run, 540, 600) == refused("blocked")


def test_raised_gap_keeps_waiting_request_out_of_a_block(run):
    book(run, 540, 600)
    assert wait(run, 540, 600) == waits(1)
    block(run, 600, 720)
    set_gap(run, 1)
    run("cancel", booking=1)
    assert waiting_numbers(run) == [1]
    set_gap(run, 0)
    assert waiting_numbers(run) == []


def test_unblock_opens_the_time_and_lets_waiting_in(run):
    book(run, 600, 660)
    assert wait(run, 600, 660) == waits(1)
    assert block(run, 630, 720) == block_made(1)
    assert waiting_numbers(run) == [1]
    assert run("unblock", block=1.0) == OK
    assert waiting_numbers(run) == []
    assert numbers(run) == [2]
    assert block(run, 0, 1) == block_made(2)


def test_block_frees_time_outside_it_for_waiting(run):
    book(run, 540, 660)
    wait(run, 540, 600)
    block(run, 600, 720)
    assert numbers(run) == [2]


@pytest.mark.parametrize("number", [1, 2, "1", None, [1]])
def test_unknown_or_ended_block(run, number):
    block(run, 0, 1)
    run("unblock", block=1)
    assert run("unblock", block=number) == refused("unknown_block")


def test_blocks_list_is_per_room_highest_first_and_can_be_cut(run):
    run("add_room", room="red")
    block(run, 600, 720)
    block(run, 0, 1, room="red")
    block(run, 0, 60)
    assert block_list(run) == [
        {"block": 3, "start": 0, "end": 60},
        {"block": 1, "start": 600, "end": 720},
    ]
    assert [b["block"] for b in block_list(run, first=1)] == [3]


@pytest.mark.parametrize("do, fields, code", [
    ("block", {"room": "no", "start": 5, "end": 5}, "bad_value"),
    ("block", {"room": "no", "start": 0, "end": 5}, "unknown_room"),
    ("blocks", {"room": "no", "first": 0}, "bad_value"),
    ("blocks", {"room": "no"}, "unknown_room"),
])
def test_block_errors(run, do, fields, code):
    assert run(do, **fields) == refused(code)
    assert block(run, 0, 1) == block_made(1)


def remove_room(run, room="blue"):
    return run("remove_room", room=room)


def test_removed_room_is_unknown_and_others_stay(run):
    run("add_room", room="red")
    book(run, 0, 60, room="red")
    assert remove_room(run) == OK
    assert room_names(run) == ["red"]
    for do in ("bookings", "waiting", "blocks", "free", "remove_room"):
        assert run(do, room="blue") == refused("unknown_room")
    assert listing(run, room="red")[0]["booking"] == 1


@pytest.mark.parametrize("name", ["no", " blue", "Blue"])
def test_remove_unknown_room_changes_nothing(run, name):
    book(run, 0, 60)
    assert remove_room(run, name) == refused("unknown_room")
    assert numbers(run) == [1]


def test_removing_cancels_bookings_with_messages(run):
    run("add_room", room="red")
    book(run, 600, 660)
    book(run, 0, 60)
    book(run, 100, 160, room="red")
    move(run, 200, 260, booking=3)
    move(run, 300, 360, booking=2, room="red")
    before = messages(run)["messages"]
    remove_room(run)
    assert messages(run)["messages"][len(before):] == sent(
        ("cancelled", 1, "blue", 600, 660),
        ("cancelled", 3, "blue", 200, 260))["messages"]
    assert run("cancel", booking=1) == refused("unknown_booking")
    assert listing(run, room="red")[0]["booking"] == 2


def test_new_room_of_the_name_has_nothing_of_the_old(run):
    set_gap(run, 30)
    book(run, 600, 660)
    wait(run, 600, 660)
    block(run, 700, 800)
    remove_room(run)
    assert run("add_room", room=" blue ", seats=2) == OK
    assert numbers(run) == []
    assert waiting_numbers(run) == []
    assert block_list(run) == []
    assert free(run) == stretches((0, 1440))
    assert set_gap(run, 0) == gap_before(0)
    assert run("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert run("unblock", block=1) == refused("unknown_block")
    assert book(run, 600, 660) == booked(2, 60)
    assert wait(run, 600, 660) == waits(2)
    assert block(run, 0, 1) == block_made(2)


def test_series_keeps_only_bookings_of_other_rooms(run):
    run("add_room", room="red")
    series(run, times=2)
    move(run, 0, 60, room="red", booking=2)
    remove_room(run)
    assert cancel_series(run) == cancelled(1)
    run("add_room", room="blue")
    series(run, times=1)
    remove_room(run)
    assert cancel_series(run, 2) == refused("unknown_series")


def test_removing_frees_quota_for_waiting_elsewhere(run):
    run("add_room", room="red")
    book(run, 0, 60, room="red", person="bob")
    wait(run, 0, 60, room="red", person="ann")
    run("set_quota", person="ann", minutes=60)
    book(run, 600, 660)
    run("cancel", booking=1)
    assert listing(run, room="red") == []
    remove_room(run)
    assert [b["booking"] for b in listing(run, room="red")] == [3]


def swap(run, first=1, second=2):
    return run("swap", first=first, second=second)


def swapped(minutes):
    return {**OK, "minutes": minutes}


def two_rooms(run, seats=8):
    """Booking 1 of ann in blue, booking 2 of bob (2 people) in red."""
    run("add_room", room="red", seats=seats)
    book(run, 540, 600)
    run("book", room="red", start=700, end=730, person="bob", people=2)


def test_swap_exchanges_places_and_keeps_the_rest(run):
    two_rooms(run)
    assert swap(run) == swapped(90)
    assert listing(run) == [
        {"booking": 2, "start": 540, "end": 600, "person": "bob", "people": 2}]
    assert listing(run, "red") == [
        {"booking": 1, "start": 700, "end": 730, "person": "ann", "people": 1}]


def test_swap_sends_moved_by_booking_number(run):
    book(run, 0, 10)
    book(run, 20, 40)
    assert swap(run, 2.0, 1) == swapped(30)
    assert messages(run)["messages"][2:] == [
        {"kind": "moved", "booking": 1, "room": "blue", "start": 20, "end": 40},
        {"kind": "moved", "booking": 2, "room": "blue", "start": 0, "end": 10},
    ]


@pytest.mark.parametrize("first, second, code", [
    (1, 1, "bad_value"), (1, 1.0, "bad_value"), (9, 9, "bad_value"),
    (1, 9, "unknown_booking"), (9, 1, "unknown_booking"),
    (None, None, "unknown_booking"), ([1], [1], "unknown_booking"),
    ("1", 1, "unknown_booking"),
])
def test_swap_needs_two_bookings(run, first, second, code):
    book(run, 0, 10)
    assert swap(run, first, second) == refused(code)


def refused_and_unchanged(run, code):
    state = listing(run), listing(run, "red"), messages(run)
    assert swap(run) == refused(code)
    assert swap(run, 2, 1) == refused(code)
    assert (listing(run), listing(run, "red"), messages(run)) == state


def test_swap_needs_seats(run):
    two_rooms(run, seats=8)
    run("remove_room", room="red")
    run("add_room", room="red", seats=1)
    book(run, 700, 730, room="red", person="bob")
    run("add_room", room="big")
    run("book", room="big", start=0, end=10, person="cy", people=5)
    assert swap(run, 3, 4) == refused("too_small")


def test_swap_keeps_the_opening_hours(run):
    two_rooms(run)
    run("set_hours", open=600, close=1440)
    refused_and_unchanged(run, "outside_hours")


@pytest.mark.parametrize("gap, code", [(1, None), (2, "taken")])
def test_swap_keeps_the_gap_to_others(run, gap, code):
    two_rooms(run)
    book(run, 731, 760, room="red", person="cy")
    run("set_gap", room="red", minutes=gap)
    assert swap(run) == (refused(code) if code else swapped(90))


def test_swap_keeps_the_gap_between_the_two(run):
    book(run, 0, 10)
    book(run, 10, 20)
    run("set_gap", room="blue", minutes=5)
    assert swap(run) == refused("taken")


def test_swap_counts_both_new_times_for_a_quota(run):
    book(run, 0, 60)
    book(run, 10080, 10140)
    run("set_quota", person="ann", minutes=60)
    assert swap(run) == swapped(120)
    run("set_quota", person="ann", minutes=59)
    assert swap(run) == refused("over_quota")


def test_swap_error_order_is_over_both_places(run):
    two_rooms(run)
    book(run, 730, 760, room="red", person="cy")  # in the way of booking 1
    run("set_quota", person="bob", minutes=0)
    refused_and_unchanged(run, "over_quota")


def test_swap_keeps_the_series(run):
    series(run, start=0, end=60, times=1)
    book(run, 100, 130, person="bob")
    assert swap(run) == swapped(90)
    assert run("cancel_series", series=1) == cancelled(1)
    assert numbers(run) == [2]


def test_swap_can_give_a_waiting_request_room_in_its_quota(run):
    two_rooms(run)
    book(run, 0, 10, person="cy")
    run("set_quota", person="ann", minutes=70)
    assert wait(run, 0, 10, person="ann") == waits(1)
    run("set_quota", person="ann", minutes=60)
    run("cancel", booking=3)
    assert numbers(run) == [1]
    assert swap(run) == swapped(90)
    assert numbers(run) == [4, 2]


def find(run, people=1, minutes=60, **fields):
    return run("find", people=people, minutes=minutes, **fields)


def found(room, start):
    return {**OK, "room": room, "start": start}


def test_find_takes_the_earliest_time_of_any_room(run):
    run("add_room", room="red", seats=20)
    book(run, 0, 100)
    book(run, 0, 40, room="red")
    assert find(run) == found("red", 40)


@pytest.mark.parametrize("name, seats, first", [
    ("red", 4, "blue"), ("red", 20, "red"), ("Red", 8, "Red"),
])
def test_find_takes_the_first_room_in_rooms_order(run, name, seats, first):
    run("add_room", room=name, seats=seats)
    assert find(run) == found(first, 0)


def test_find_needs_enough_seats(run):
    run("add_room", room="red", seats=20)
    assert find(run, people=8) == found("red", 0)
    assert find(run, people=9) == found("red", 0)
    assert find(run, people=21) == refused("nothing_free")


def test_find_without_rooms(run):
    run("remove_room", room="blue")
    assert find(run) == refused("nothing_free")


def test_find_needs_the_whole_length_within_the_hours(run):
    run("set_hours", open=480, close=600)
    assert find(run, minutes=120) == found("blue", 480)
    assert find(run, minutes=121) == refused("nothing_free")


def test_find_on_a_later_day(run):
    book(run, 1440, 1500)
    assert find(run, day=1) == found("blue", 1500)
    assert find(run) == found("blue", 0)


def test_find_keeps_gaps_and_blocks(run):
    run("set_gap", room="blue", minutes=10)
    book(run, 60, 120)
    run("block", room="blue", start=210, end=300)
    assert find(run, minutes=50) == found("blue", 0)
    assert find(run, minutes=70) == found("blue", 130)
    assert find(run, minutes=71) == found("blue", 310)


def test_find_ignores_quotas_and_books_nothing(run):
    run("set_quota", person="ann", minutes=0)
    assert find(run, person="ann") == found("blue", 0)
    assert find(run, first="x") == found("blue", 0)
    assert numbers(run) == []


@pytest.mark.parametrize("fields", [
    {"people": 0}, {"people": 1.5}, {"people": None}, {"minutes": 0},
    {"minutes": "60"}, {"day": -1}, {"day": None},
])
def test_find_bad_values_come_before_nothing_free(run, fields):
    run("remove_room", room="blue")
    assert find(run, **fields) == refused("bad_value")


@pytest.fixture
def hall(run):
    """blue (8) and red (4), and hall joined of both."""
    run("add_room", room="red", seats=4)
    assert run("join", room="hall", parts=["blue", "red"]) == OK
    return run


def test_joined_room_has_the_seats_of_its_parts(hall):
    assert hall("rooms")["rooms"][0] == {"room": "hall", "seats": 12}
    assert hall("set_gap", room="hall", minutes=0) == {**OK, "before": 0}


@pytest.mark.parametrize("parts", [
    [], ["blue"], ["blue", "blue"], "blue", ["blue", "hall"],
    ["hall", "nowhere"]])
def test_bad_parts(hall, parts):
    assert hall("join", room="new", parts=parts) == refused("bad_value")


def test_join_name_rules_and_error_order(hall):
    parts = ["blue", "red"]
    assert hall("join", room=" ", parts=parts) == refused("bad_value")
    assert hall("join", room="red", parts=parts) == refused("exists")
    assert hall("join", room="red", parts=["blue", "x"]) == refused(
        "unknown_room")
    assert hall("join", room=" two ", parts=[*parts, "red"]) == OK
    assert hall("rooms")["rooms"][1] == {"room": "two", "seats": 12}


@pytest.mark.parametrize("first, second", [
    ("blue", "hall"), ("hall", "red"), ("hall", "other")])
def test_rooms_in_the_way_take_each_others_time(hall, first, second):
    hall("add_room", room="green")
    hall("join", room="other", parts=["red", "green"])
    book(hall, 100, 200, room=first)
    assert book(hall, 150, 250, room=second) == refused("taken")
    assert book(hall, 200, 250, room=second)["ok"]


def test_parts_are_not_in_each_others_way(hall):
    book(hall, 100, 200)
    assert book(hall, 100, 200, room="red")["ok"]


@pytest.mark.parametrize("wide", ["blue", "hall"])
def test_the_larger_gap_is_kept_between_rooms(hall, wide):
    hall("set_gap", room=wide, minutes=10)
    book(hall, 100, 200)
    assert book(hall, 209, 250, room="hall") == refused("taken")
    assert hall("free", room="hall")["free"][-1]["start"] == 210
    assert book(hall, 210, 250, room="hall")["ok"]


@pytest.mark.parametrize("closed, wanted", [
    ("blue", "hall"), ("hall", "red")])
def test_block_counts_for_rooms_in_the_way(hall, closed, wanted):
    book(hall, 100, 200, room=wanted)
    hall("block", room=closed, start=150, end=300)
    assert hall("bookings", room=wanted)["bookings"] == []
    assert hall("messages", person="ann")["messages"][-1]["kind"] == (
        "cancelled")
    assert book(hall, 250, 260, room=wanted) == refused("blocked")
    assert hall("blocks", room=wanted)["blocks"] == []


def test_lists_hold_only_the_rooms_own(hall):
    book(hall, 100, 200)
    assert hall("book", room="hall", start=100, end=200, person="bob",
                wait=True) == {**OK, "waiting": 1}
    assert hall("bookings", room="hall")["bookings"] == []
    assert hall("waiting", room="blue")["waiting"] == []
    hall("cancel", booking=1)
    assert len(hall("bookings", room="hall")["bookings"]) == 1


def test_move_and_swap_look_at_rooms_in_the_way(hall):
    book(hall, 100, 200)
    book(hall, 300, 400, room="red")
    assert hall("move", booking=2, room="hall", start=150,
                end=250) == refused("taken")
    assert hall("move", booking=1, room="hall", start=150, end=250)["ok"]
    assert hall("swap", first=1, second=2)["ok"]


def test_find_takes_a_joined_room(hall):
    wanted = {"people": 10, "minutes": 60}
    book(hall, 0, 100, room="red")
    assert hall("find", **wanted) == {**OK, "room": "hall", "start": 100}


def test_removing_a_part_removes_the_joined_room(hall):
    book(hall, 100, 200, room="hall")
    hall("block", room="hall", start=500, end=600)
    hall("book", room="red", start=100, end=200, person="bob", wait=True)
    assert hall("remove_room", room="blue") == OK
    assert hall("rooms")["rooms"] == [{"room": "red", "seats": 4}]
    assert hall("messages", person="ann")["messages"][-1]["room"] == "hall"
    assert hall("unblock", block=1) == refused("unknown_block")
    assert len(hall("bookings", room="red")["bookings"]) == 1


def test_removing_a_joined_room_keeps_its_parts(hall):
    assert hall("remove_room", room="hall") == OK
    assert [r["room"] for r in hall("rooms")["rooms"]] == ["blue", "red"]


def clock(run, time):
    assert run("now", time=time) == OK


def told(run, person="ann"):
    sent = run("messages", person=person)["messages"]
    return [(m["kind"], m["booking"]) for m in sent]


def daily_series(run, start=100, times=3):
    return run("book_series", room="blue", start=start, end=start + 60,
               person="ann", every=1, times=times)


@pytest.mark.parametrize("time", [599, -1, 1.5, "700", None])
def test_time_must_be_whole_and_not_go_back(run, time):
    clock(run, 600)
    assert run("now", time=time) == refused("bad_value")
    assert book(run, 599, 700) == refused("past")


def test_same_time_again_is_accepted(run):
    clock(run, 0)
    clock(run, 600.0)
    clock(run, 600)


def test_nothing_can_be_put_before_now(run):
    book(run, 700, 800)
    clock(run, 600)
    assert book(run, 599, 650) == refused("past")
    assert run("move", booking=1, room="blue",
               start=599, end=650) == refused("past")
    assert run("block", room="blue", start=599, end=650) == refused("past")
    assert daily_series(run, start=599) == refused("past")
    assert book(run, 600, 650) == booked(2, 150)
    assert run("block", room="blue", start=650, end=660) == {**OK, "block": 1}


def test_past_stands_before_too_small_and_after_unknown(run):
    clock(run, 600)
    assert run("book", room="blue", start=0, end=60, person="ann",
               people=99) == refused("past")
    assert book(run, 0, 60, room="no") == refused("unknown_room")
    assert run("block", room="no", start=0, end=1) == refused("unknown_room")
    assert run("cancel", booking=9) == refused("unknown_booking")


def test_past_time_does_not_wait(run):
    book(run, 100, 200)
    clock(run, 150)
    assert run("book", room="blue", start=120, end=200, person="bob",
               wait=True) == refused("past")


def test_started_booking_is_fixed(run):
    book(run, 100, 200)
    book(run, 300, 400)
    clock(run, 101)
    assert run("cancel", booking=1) == refused("past")
    assert run("move", booking=1, room="blue",
               start=500, end=600) == refused("past")
    for first, second in ((1, 2), (2, 1)):
        assert run("swap", first=first, second=second) == refused("past")
    assert numbers(run) == [1, 2]
    assert told(run) == [("booked", 1), ("booked", 2)]


def test_booking_starting_now_is_not_fixed(run):
    book(run, 100, 200)
    clock(run, 100)
    assert run("cancel", booking=1) == OK


def test_cancel_series_leaves_started_bookings(run):
    daily_series(run)
    clock(run, 101)
    assert run("cancel_series", series=1) == {**OK, "cancelled": 2}
    assert numbers(run) == [1]
    assert run("cancel_series", series=1) == refused("unknown_series")


def test_block_leaves_started_bookings(run):
    book(run, 100, 200)
    book(run, 200, 300)
    clock(run, 150)
    assert run("block", room="blue", start=150, end=300) == {**OK, "block": 1}
    assert numbers(run) == [1]
    assert told(run)[-1] == ("cancelled", 2)


def test_remove_room_is_silent_about_started_bookings(run):
    book(run, 100, 200)
    book(run, 200, 300)
    clock(run, 150)
    assert run("remove_room", room="blue") == OK
    assert told(run) == [("booked", 1), ("booked", 2), ("cancelled", 2)]
    assert run("cancel", booking=1) == refused("unknown_booking")


def test_passed_waiting_request_ends_without_message(run):
    book(run, 100, 200)
    for start in (120, 150):
        run("book", room="blue", start=start, end=200, person="bob",
            wait=True)
    clock(run, 150)
    listed = run("waiting", room="blue")["waiting"]
    assert [entry["waiting"] for entry in listed] == [2]
    assert run("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert told(run, "bob") == []


def test_free_and_find_start_at_now_on_the_present_day(run):
    clock(run, 1440 + 600)
    rest_of_day = [{"start": 2040, "end": 2880}]
    assert run("free", room="blue") == {**OK, "free": rest_of_day}
    assert run("free", room="blue", day=0) == {**OK, "free": []}
    assert run("find", people=1, minutes=60) == {
        **OK, "room": "blue", "start": 2040}
    assert run("find", people=1, minutes=60, day=0) == refused("nothing_free")


def confirming(run, minutes=120):
    assert run("set_confirm", minutes=minutes) == {**OK, "before": None}


def kinds(run, person="ann"):
    sent = run("messages", person=person)["messages"]
    return [(m["kind"], m["booking"]) for m in sent]


@pytest.mark.parametrize("start, kept", [
    (99, [1]), (100, []), (219, []), (220, [1]),
])
def test_now_cancels_unconfirmed_bookings_that_are_due(run, start, kept):
    confirming(run)
    book(run, start, start + 10)
    assert run("now", time=100) == OK
    assert numbers(run) == kept
    assert (("cancelled", 1) in kinds(run)) == (not kept)


def test_confirmed_booking_stays(run):
    confirming(run)
    book(run, 60, 70)
    for _ in range(2):
        assert run("confirm", booking=1.0) == OK
    run("now", time=0)
    assert numbers(run) == [1]
    assert kinds(run) == [("booked", 1)]


def test_without_set_confirm_nothing_is_cancelled(run):
    book(run, 60, 70)
    confirming(run)
    assert run("set_confirm", minutes=None) == {**OK, "before": 120}
    run("now", time=0)
    assert numbers(run) == [1]


def test_only_now_cancels(run):
    book(run, 60, 70)
    confirming(run)
    book(run, 80, 90)
    assert numbers(run) == [1, 2]
    run("now", time=0)
    assert numbers(run) == []


@pytest.mark.parametrize("minutes", [0, -1, 1.5, "5"])
def test_bad_confirm_minutes(run, minutes):
    confirming(run)
    assert run("set_confirm", minutes=minutes) == refused("bad_value")
    assert run("set_confirm", minutes=None) == {**OK, "before": 120}


def test_confirm_refusals(run):
    book(run, 60, 70)
    assert run("confirm", booking=2) == refused("unknown_booking")
    assert run("confirm", booking=[1]) == refused("unknown_booking")
    run("now", time=61)
    assert run("confirm", booking=1) == refused("past")


@pytest.mark.parametrize("start, end, kept", [
    (60, 70, [1]), (60, 80, []), (80, 90, []),
])
def test_new_time_must_be_confirmed_again(run, start, end, kept):
    confirming(run)
    book(run, 60, 70)
    run("confirm", booking=1)
    run("move", booking=1, room="blue", start=start, end=end)
    run("now", time=0)
    assert numbers(run) == kept


def test_new_room_must_be_confirmed_again(run):
    confirming(run)
    run("add_room", room="red")
    book(run, 60, 70)
    run("confirm", booking=1)
    run("move", booking=1, room="red", start=60, end=70)
    run("now", time=0)
    assert run("bookings", room="red")["bookings"] == []


def confirmed_pair_in_two_rooms(run, people_in_blue):
    confirming(run)
    run("add_room", room="red", seats=4)
    run("book", room="blue", start=60, end=70, person="ann",
        people=people_in_blue)
    book(run, 80, 90, room="red")
    for number in (1, 2):
        run("confirm", booking=number)


def left_in_both_rooms(run):
    listed = run("bookings", room="red")["bookings"]
    return numbers(run) + [b["booking"] for b in listed]


@pytest.mark.parametrize("people, accepted, left", [
    (1, True, []), (8, False, [1, 2]),
])
def test_only_an_accepted_swap_takes_the_confirmation(
        run, people, accepted, left):
    confirmed_pair_in_two_rooms(run, people)
    assert run("swap", first=1, second=2)["ok"] is accepted
    run("now", time=0)
    assert left_in_both_rooms(run) == left


def test_series_bookings_are_confirmed_one_by_one(run):
    confirming(run, minutes=3000)
    run("book_series", room="blue", start=60, end=70, person="ann",
        every=1, times=2)
    run("confirm", booking=2)
    run("now", time=0)
    assert numbers(run) == [2]


def test_waiting_request_takes_the_time_until_the_next_now(run):
    confirming(run)
    book(run, 60, 70)
    run("book", room="blue", start=60, end=70, person="bob", wait=True)
    run("now", time=0)
    assert numbers(run) == [2]
    assert kinds(run, "bob") == [("booked", 2)]
    run("now", time=0)
    assert numbers(run) == []


@pytest.mark.parametrize("wide", ["blue", "hall"])
def test_the_larger_gap_is_kept_to_blocks_between_rooms(hall, wide):
    hall("set_gap", room=wide, minutes=10)
    hall("block", room="blue", start=100, end=200)
    assert book(hall, 209, 250, room="hall") == refused("blocked")
    assert book(hall, 210, 250, room="hall")["ok"]


def used(run, **fields):
    listed = run("usage", **fields)["rooms"]
    return [(entry["room"], entry["minutes"]) for entry in listed]


def joined(run):
    run("add_room", room="red")
    run("add_room", room="green", seats=2)
    run("join", room="hall", parts=["blue", "red"])
    run("join", room="wide", parts=["red", "green"])


def test_usage_lists_every_room_in_rooms_order(run):
    run("add_room", room="red", seats=9)
    book(run, 0, 60)
    book(run, 60, 90)
    assert run("usage", week=0) == {**OK, "rooms": [
        {"room": "red", "minutes": 0}, {"room": "blue", "minutes": 90}]}


def test_usage_counts_a_joined_booking_for_its_parts_only(run):
    joined(run)
    book(run, 0, 120, room="hall")
    book(run, 200, 230, room="green")
    assert used(run, week=0) == [
        ("hall", 120), ("wide", 0), ("blue", 120), ("red", 120),
        ("green", 30)]


def test_usage_takes_one_week_the_present_one_by_default(run):
    week = 7 * 1440
    book(run, week - 10, week)
    book(run, week, week + 20)
    book(run, 2 * week, 2 * week + 30)
    assert used(run, week=0) == [("blue", 10)]
    assert used(run, week=1.0) == [("blue", 20)]
    assert used(run) == [("blue", 10)]
    run("now", time=week)
    assert used(run) == [("blue", 20)]
    assert used(run, week=0) == [("blue", 10)]


def test_usage_counts_only_existing_bookings(run):
    joined(run)
    book(run, 0, 60, room="hall")
    book(run, 100, 130)
    run("block", room="blue", start=500, end=600)
    run("book", room="blue", start=100, end=130, person="bob", wait=True)
    run("cancel", booking=2)
    # Blue: the hall's 60 and the waiting request, booked after the cancel.
    # Blocks do not count.
    assert used(run, week=0)[2] == ("blue", 90)
    run("remove_room", room="hall")
    assert dict(used(run, week=0))["red"] == 0


def test_usage_can_be_cut_and_is_empty_without_rooms(run):
    run("add_room", room="red")
    assert used(run, first=1) == [("blue", 0)]
    run("remove_room", room="red")
    run("remove_room", room="blue")
    assert run("usage") == {**OK, "rooms": []}


@pytest.mark.parametrize("fields", [
    {"week": -1}, {"week": 1.5}, {"week": None}, {"week": "0"},
    {"first": 0}])
def test_usage_bad_values(run, fields):
    assert run("usage", **fields) == refused("bad_value")


def rename(run, person="ann", name="anna"):
    return run("rename_person", person=person, name=name)


def persons(run, kind="bookings"):
    return [e["person"] for e in run(kind, room="blue")[kind]]


def quota_of(run, person):
    return run("set_quota", person=person, minutes=None)["before"]


def test_rename_person_everywhere_without_message(run):
    run("set_quota", person="ann", minutes=300)
    book(run, 540, 600)
    run("book", room="blue", start=540, end=600, person="ann", wait=True)
    sent = told(run)
    assert rename(run) == OK
    assert persons(run) == ["anna"]
    assert persons(run, "waiting") == ["anna"]
    assert told(run, "anna") == sent
    assert told(run) == []
    assert quota_of(run, "ann") is None
    assert quota_of(run, "anna") == 300


def test_merged_messages_are_in_the_order_sent(run):
    book(run, 0, 10, person="ann")
    book(run, 10, 20, person="anna")
    book(run, 20, 30, person="ann")
    run("cancel", booking=2)
    assert rename(run) == OK
    assert told(run, "anna") == [
        ("booked", 1), ("booked", 2), ("booked", 3), ("cancelled", 2)]
    assert book(run, 30, 40, person="anna") == booked(4, 30)


@pytest.mark.parametrize("old, new, kept", [
    (100, 200, 200), (200, 100, 100), (100, None, 100), (None, 200, 200),
])
def test_quota_of_the_new_name_stays(run, old, new, kept):
    run("set_quota", person="ann", minutes=old)
    run("set_quota", person="anna", minutes=new)
    assert rename(run) == OK
    assert quota_of(run, "anna") == kept


@pytest.mark.parametrize("person, name", [("ann", "ann"), ("nobody", "ann")])
def test_rename_that_changes_nothing(run, person, name):
    run("set_quota", person="ann", minutes=300)
    book(run, 540, 600)
    sent = told(run)
    assert rename(run, person, name) == OK
    assert persons(run) == ["ann"]
    assert told(run) == sent
    assert quota_of(run, "ann") == 300


def test_rename_keeps_confirmation_and_renames_started_bookings(run):
    confirming(run)
    book(run, 100, 160)
    book(run, 200, 260)
    run("confirm", booking=2)
    clock(run, 101)
    rename(run)
    clock(run, 101)
    assert numbers(run) == [1, 2]
    assert persons(run) == ["anna", "anna"]


def test_waiting_request_is_tried_after_rename(run):
    run("set_quota", person="bob", minutes=0)
    book(run, 540, 600)
    run("book", room="blue", start=540, end=600, person="ann", wait=True)
    run("set_quota", person="ann", minutes=0)
    run("cancel", booking=1)
    assert persons(run, "waiting") == ["ann"]
    run("set_quota", person="carl", minutes=60)
    rename(run, "ann", "carl")
    assert persons(run) == ["carl"]
    assert told(run, "carl")[-1] == ("booked", 2)


def plan(run, **fields):
    return run("plan", **fields)["bookings"]


def planned(run, **fields):
    return [entry["booking"] for entry in plan(run, **fields)]


def test_plan_shows_every_field(run):
    book(run, 540, 600)
    assert run("plan", day=0) == {**OK, "bookings": [{
        "booking": 1, "room": "blue", "start": 540, "end": 600,
        "person": "ann", "people": 1, "confirmed": False}]}
    run("confirm", booking=1)
    assert plan(run, day=0)[0]["confirmed"] is True


def test_plan_sorts_by_start_then_rooms_order(run):
    run("add_room", room="big", seats=20)
    run("add_room", room="azure")
    book(run, 600, 660)
    book(run, 600, 660, room="azure")
    book(run, 600, 660, room="big")
    book(run, 540, 600)
    assert planned(run, day=0) == [4, 3, 2, 1]
    assert planned(run, day=0, first=2) == [4, 3]


def test_plan_lists_joined_rooms_bookings_once(run):
    run("add_room", room="red")
    run("join", room="hall", parts=["blue", "red"])
    book(run, 0, 60, room="hall")
    assert [e["room"] for e in plan(run, day=0)] == ["hall"]


def test_plan_takes_one_day_the_present_one_by_default(run):
    book(run, 1439, 1440)
    book(run, 1440, 1441)
    book(run, 2880, 2881)
    assert planned(run, day=0) == [1]
    assert planned(run, day=1) == [2]
    run("now", time=2880)
    assert planned(run) == [3]
    assert planned(run, day=0) == [1]


def test_plan_leaves_out_cancelled_and_waiting(run):
    book(run, 540, 600)
    run("book", room="blue", start=540, end=600, person="bob", wait=True)
    assert planned(run, day=0) == [1]
    # the waiting request is booked by the cancel
    run("cancel", booking=1)
    assert planned(run, day=0) == [2]


@pytest.mark.parametrize("fields", [
    {"day": -1}, {"day": 1.5}, {"day": None}, {"first": 0},
])
def test_plan_bad_values(run, fields):
    assert run("plan", **fields) == refused("bad_value")


def test_plan_without_bookings_is_empty(run):
    assert run("plan", day=7) == {**OK, "bookings": []}
