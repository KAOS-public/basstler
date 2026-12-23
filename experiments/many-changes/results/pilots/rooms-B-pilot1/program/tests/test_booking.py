import pytest

from booking.commands import answer
from booking.rooms import Building
from helpers import OK, book, refused


def listed(run, room="blue"):
    return run("bookings", room=room)["bookings"]


def test_add_room(run):
    assert run("add_room", room="red", seats=4) == OK
    assert run("add_room", room="red", seats=4) == refused("exists")
    assert listed(run, "red") == []


def test_book_numbers_across_rooms(run):
    run("add_room", room="red", seats=4)
    assert book(run, 0, 10) == {"ok": True, "booking": 1}
    assert book(run, 0, 10, room="red") == {"ok": True, "booking": 2}


@pytest.mark.parametrize("start,end", [
    (-1, 10), (10, 10), (10, 9), (1.5, 10), (0, 10.0), ("0", 10), (0, None),
])
def test_bad_times(run, start, end):
    assert book(run, start, end) == refused("bad_value")


@pytest.mark.parametrize("start,end", [
    (100, 200), (50, 101), (199, 250), (120, 130), (50, 250),
])
def test_overlap_is_taken(run, start, end):
    book(run, 100, 200)
    assert book(run, start, end) == refused("taken")


def test_touching_and_later_days_are_free(run):
    book(run, 100, 200)
    assert book(run, 200, 300)["ok"]
    assert book(run, 0, 100)["ok"]
    assert book(run, 1540, 1600)["ok"]


def test_refused_booking_uses_no_number(run):
    book(run, 0, 10)
    book(run, 0, 10)
    assert book(run, 10, 20)["booking"] == 2


def test_bookings_sorted_by_start(run):
    book(run, 600, 660, person="bob")
    book(run, 540, 600)
    assert listed(run) == [
        {"booking": 2, "start": 540, "end": 600, "person": "ann",
         "people": 1},
        {"booking": 1, "start": 600, "end": 660, "person": "bob",
         "people": 1},
    ]


def test_cancel(run):
    book(run, 0, 10)
    assert run("cancel", booking=1) == OK
    assert listed(run) == []
    assert run("cancel", booking=1) == refused("unknown_booking")
    assert book(run, 0, 10)["booking"] == 2


@pytest.mark.parametrize("number", [7, 0, -1, "1", [1]])
def test_unknown_booking(run, number):
    book(run, 0, 10)
    assert run("cancel", booking=number) == refused("unknown_booking")


def test_unknown_room(run):
    assert book(run, 0, 10, room="red") == refused("unknown_room")
    assert run("bookings", room="red") == refused("unknown_room")


def test_bad_value_comes_before_unknown_room(run):
    assert book(run, 10, 0, room="red") == refused("bad_value")


@pytest.mark.parametrize("do", ["fly", "", None, 3, ["book"]])
def test_unknown_command(run, do):
    assert run(do, start=-1) == refused("unknown_command")


@pytest.mark.parametrize("seats", [0, -1, 1.5, 8.0, "8", None])
def test_bad_seats(run, seats):
    assert run("add_room", room="red", seats=seats) == refused("bad_value")
    assert run("bookings", room="red") == refused("unknown_room")


def test_bad_seats_come_before_exists(run):
    assert run("add_room", room="blue", seats=0) == refused("bad_value")


def test_refused_add_room_keeps_seats(run):
    run("add_room", room="blue", seats=2)
    assert run("rooms")["rooms"] == [{"room": "blue", "seats": 8}]


def test_rooms_without_any(run):
    assert answer(Building(), {"do": "rooms"}) == {"ok": True, "rooms": []}


def test_rooms_sorted_by_seats_then_name(run):
    for name, seats in [("red", 10), ("teal", 2), ("amber", 8), ("zinc", 1)]:
        run("add_room", room=name, seats=seats)
    assert run("rooms") == {"ok": True, "rooms": [
        {"room": "zinc", "seats": 1},
        {"room": "teal", "seats": 2},
        {"room": "amber", "seats": 8},
        {"room": "blue", "seats": 8},
        {"room": "red", "seats": 10},
    ]}


@pytest.mark.parametrize("people", [0, -1, 1.5, 2.0, "2", None])
def test_bad_people(run, people):
    answered = run("book", room="red", start=0, end=10, person="ann",
                   people=people)
    assert answered == refused("bad_value")


def test_people_up_to_seats(run):
    request = {"room": "blue", "start": 0, "end": 10, "person": "ann"}
    assert run("book", people=9, **request) == refused("too_small")
    assert run("book", people=8, **request) == {"ok": True, "booking": 1}
    assert listed(run)[0]["people"] == 8


def test_too_small_comes_before_taken(run):
    book(run, 0, 10)
    answered = run("book", room="blue", start=0, end=10, person="bob",
                   people=9)
    assert answered == refused("too_small")


@pytest.mark.parametrize("start,end", [
    (480, 1080), (480, 481), (1079, 1080), (1920, 2520),
])
def test_within_hours(run, start, end):
    assert run("set_hours", open=480, close=1080) == OK
    assert book(run, start, end)["ok"]


@pytest.mark.parametrize("start,end", [
    (479, 500), (1000, 1081), (0, 10), (1100, 1200), (1000, 1940),
    (1440, 1500),
])
def test_outside_hours(run, start, end):
    run("set_hours", open=480, close=1080)
    assert book(run, start, end) == refused("outside_hours")
    assert listed(run) == []
    assert book(run, 480, 500)["booking"] == 1


def test_whole_day_at_the_start(run):
    assert book(run, 0, 1440)["ok"]
    assert book(run, 2880, 4320)["ok"]


@pytest.mark.parametrize("start,end", [(1430, 1450), (0, 1441)])
def test_over_midnight_is_outside_hours(run, start, end):
    assert book(run, start, end) == refused("outside_hours")


@pytest.mark.parametrize("opens,closes", [
    (-1, 10), (10, 10), (10, 9), (0, 1441), (1440, 1441), (0.0, 10),
    (0, 10.0), ("0", 10), (0, None),
])
def test_bad_hours_change_nothing(run, opens, closes):
    run("set_hours", open=480, close=1080)
    assert run("set_hours", open=opens, close=closes) == refused("bad_value")
    assert book(run, 0, 10) == refused("outside_hours")
    assert book(run, 480, 1080)["ok"]


def test_old_bookings_stay_when_hours_change(run):
    book(run, 0, 10)
    assert run("set_hours", open=480, close=1080) == OK
    assert [b["booking"] for b in listed(run)] == [1]
    assert run("cancel", booking=1) == OK
    assert book(run, 0, 10) == refused("outside_hours")


def test_outside_hours_comes_after_too_small_and_before_taken(run):
    book(run, 0, 10)
    run("set_hours", open=480, close=1080)
    request = {"room": "blue", "start": 0, "end": 10, "person": "bob"}
    assert run("book", people=9, **request) == refused("too_small")
    assert run("book", **request) == refused("outside_hours")


def move(run, start, end, room="blue", booking=1):
    return run("move", booking=booking, room=room, start=start, end=end)


def test_move_to_other_room_and_time(run):
    run("add_room", room="red", seats=4)
    run("book", room="blue", start=0, end=10, person="bob", people=3)
    assert move(run, 600, 660, room="red") == OK
    assert listed(run) == []
    assert listed(run, "red") == [
        {"booking": 1, "start": 600, "end": 660, "person": "bob",
         "people": 3},
    ]
    assert book(run, 0, 10)["booking"] == 2


@pytest.mark.parametrize("start,end", [(100, 200), (150, 250), (50, 300)])
def test_own_old_time_is_no_obstacle(run, start, end):
    book(run, 100, 200)
    assert move(run, start, end) == OK
    assert [(b["start"], b["end"]) for b in listed(run)] == [(start, end)]


@pytest.mark.parametrize("changes,code", [
    ({"start": -1}, "bad_value"),
    ({"end": 600}, "bad_value"),
    ({"start": 1.5, "room": "none"}, "bad_value"),
    ({"room": "none", "booking": 9}, "unknown_room"),
    ({"booking": 9, "room": "tiny"}, "unknown_booking"),
    ({"booking": "1"}, "unknown_booking"),
    ({"room": "tiny", "start": 0, "end": 10}, "too_small"),
    ({"start": 0, "end": 10}, "outside_hours"),
    ({"start": 700, "end": 800}, "taken"),
])
def test_refused_move_changes_nothing(run, changes, code):
    run("add_room", room="tiny", seats=1)
    run("book", room="blue", start=500, end=560, person="ann", people=2)
    book(run, 700, 800)
    run("set_hours", open=480, close=1080)
    before = listed(run)
    request = {"booking": 1, "room": "blue", "start": 600, "end": 660}
    assert run("move", **{**request, **changes}) == refused(code)
    assert listed(run) == before
    assert listed(run, "tiny") == []


def test_cancelled_booking_cannot_be_moved(run):
    book(run, 0, 10)
    run("cancel", booking=1)
    assert move(run, 20, 30) == refused("unknown_booking")
    assert listed(run) == []


def set_gap(run, minutes, room="blue"):
    return run("set_gap", room=room, minutes=minutes)


@pytest.mark.parametrize("start,end", [
    (50, 86), (214, 250), (50, 100), (200, 250), (120, 130),
])
def test_too_close_is_taken(run, start, end):
    book(run, 100, 200)
    assert set_gap(run, 15) == OK
    assert book(run, start, end) == refused("taken")
    assert book(run, 300, 310)["booking"] == 2


@pytest.mark.parametrize("start,end", [(50, 85), (215, 250)])
def test_exactly_the_gap_is_free(run, start, end):
    book(run, 100, 200)
    set_gap(run, 15)
    assert book(run, start, end)["ok"]


def test_gap_counts_across_midnight(run):
    set_gap(run, 15)
    book(run, 1400, 1440)
    assert book(run, 1450, 1500) == refused("taken")


def test_gap_belongs_to_one_room(run):
    run("add_room", room="red", seats=4)
    set_gap(run, 15)
    book(run, 100, 200, room="red")
    assert book(run, 200, 300, room="red")["ok"]


def test_last_gap_counts(run):
    book(run, 100, 200)
    set_gap(run, 15)
    assert set_gap(run, 0) == OK
    assert book(run, 200, 300)["ok"]


@pytest.mark.parametrize("minutes", [-1, 1.5, 15.0, "15", None])
def test_bad_gap_changes_nothing(run, minutes):
    set_gap(run, 15)
    assert set_gap(run, minutes) == refused("bad_value")
    assert set_gap(run, minutes, room="red") == refused("bad_value")
    book(run, 100, 200)
    assert book(run, 210, 220) == refused("taken")


def test_gap_of_unknown_room(run):
    assert set_gap(run, 15, room="red") == refused("unknown_room")


def test_existing_bookings_stay_but_cannot_be_moved_too_close(run):
    book(run, 100, 200)
    book(run, 200, 300)
    before = listed(run)
    assert set_gap(run, 15) == OK
    assert listed(run) == before
    assert move(run, 100, 200) == refused("taken")
    assert listed(run) == before


def test_move_needs_no_gap_to_its_own_old_time(run):
    set_gap(run, 15)
    book(run, 100, 200)
    assert move(run, 205, 300) == OK


def test_move_keeps_the_gap_of_the_new_room(run):
    run("add_room", room="red", seats=8)
    set_gap(run, 15, room="red")
    book(run, 100, 200, room="red")
    book(run, 0, 10)
    assert move(run, 210, 300, room="red", booking=2) == refused("taken")
    assert move(run, 215, 300, room="red", booking=2) == OK


def free(run, day=0, room="blue"):
    answered = run("free", room=room, day=day)
    assert answered["ok"]
    return [(f["start"], f["end"]) for f in answered["free"]]


def test_free_whole_day(run):
    assert run("free", room="blue", day=0) == {
        "ok": True, "free": [{"start": 0, "end": 1440}]}
    assert free(run, day=2) == [(2880, 4320)]


def test_free_around_bookings_and_hours(run):
    run("set_hours", open=480, close=1080)
    book(run, 600, 660)
    book(run, 540, 600)
    book(run, 1020, 1080)
    assert free(run) == [(480, 540), (660, 1020)]
    assert free(run, day=1) == [(1920, 2520)]


def test_free_keeps_the_gap_also_from_other_days(run):
    book(run, 1400, 1440)
    book(run, 1600, 1700)
    set_gap(run, 15)
    assert free(run) == [(0, 1385)]
    assert free(run, day=1) == [(1455, 1585), (1715, 2880)]
    set_gap(run, 5000)
    assert free(run, day=2) == []


def test_free_ignores_bookings_outside_new_hours_except_their_gap(run):
    book(run, 400, 470)
    run("set_hours", open=480, close=1080)
    assert free(run) == [(480, 1080)]
    set_gap(run, 15)
    assert free(run) == [(485, 1080)]


def test_free_after_move_and_cancel(run):
    run("add_room", room="red", seats=1)
    book(run, 100, 200)
    move(run, 300, 400, room="red")
    assert free(run) == [(0, 1440)]
    assert free(run, room="red") == [(0, 300), (400, 1440)]
    run("cancel", booking=1)
    assert free(run, room="red") == [(0, 1440)]


@pytest.mark.parametrize("day", [-1, 0.0, 1.5, "0", None])
def test_bad_day(run, day):
    assert run("free", room="red", day=day) == refused("bad_value")


def test_free_of_unknown_room(run):
    assert run("free", room="red", day=0) == refused("unknown_room")


@pytest.mark.parametrize("gap", [0, 1, 7])
def test_free_agrees_with_book(run, gap):
    run("set_hours", open=10, close=90)
    book(run, 20, 30)
    book(run, 45, 46)
    book(run, 80, 90)
    set_gap(run, gap)
    run("block", room="blue", start=60, end=70)
    stretches = free(run)
    for minute in range(0, 100):
        is_free = any(s <= minute < e for s, e in stretches)
        answered = book(run, minute, minute + 1)
        assert answered["ok"] == is_free, minute
        if answered["ok"]:
            run("cancel", booking=answered["booking"])
    for start, end in stretches:
        number = book(run, start, end)["booking"]
        run("cancel", booking=number)


def inbox(run, person="ann"):
    answered = run("messages", person=person)
    assert answered["ok"]
    return answered["messages"]


def message(kind, start, end, room="blue", booking=1):
    return {"kind": kind, "booking": booking, "room": room, "start": start,
            "end": end}


def test_messages_of_unknown_person(run):
    book(run, 0, 10)
    assert run("messages", person="zoe") == {"ok": True, "messages": []}


def test_book_move_cancel_send_messages_oldest_first(run):
    run("add_room", room="red", seats=4)
    book(run, 540, 600)
    move(run, 600, 660, room="red")
    run("cancel", booking=1)
    expected = [
        message("booked", 540, 600),
        message("moved", 600, 660, room="red"),
        message("cancelled", 600, 660, room="red"),
    ]
    assert inbox(run) == expected
    assert inbox(run) == expected


def test_messages_go_to_the_person_of_the_booking(run):
    book(run, 0, 10)
    book(run, 10, 20, person="bob")
    move(run, 30, 40, booking=2)
    assert inbox(run) == [message("booked", 0, 10)]
    assert inbox(run, "bob") == [
        message("booked", 10, 20, booking=2),
        message("moved", 30, 40, booking=2),
    ]


def test_move_to_where_it_is_sends_a_message(run):
    book(run, 0, 10)
    move(run, 0, 10)
    assert inbox(run)[1:] == [message("moved", 0, 10)]


def test_refused_commands_and_settings_send_nothing(run):
    book(run, 0, 10)
    book(run, 10, 20)
    before = inbox(run)
    assert book(run, 0, 10) == refused("taken")
    assert move(run, 10, 20) == refused("taken")
    assert run("cancel", booking=9) == refused("unknown_booking")
    set_gap(run, 15)
    run("set_hours", open=480, close=1080)
    assert inbox(run) == before


def series(run, start=540, end=600, every=7, times=3, **more):
    request = {"room": "blue", "person": "ann", **more}
    return run("book_series", start=start, end=end, every=every, times=times,
               **request)


def cancel_series(run, number=1):
    return run("cancel_series", series=number)


def test_book_series(run):
    book(run, 0, 10)
    assert series(run, people=2) == {
        "ok": True, "series": 1, "bookings": [2, 3, 4]}
    assert listed(run)[1:] == [
        {"booking": n, "start": s, "end": s + 60, "person": "ann",
         "people": 2}
        for n, s in [(2, 540), (3, 10620), (4, 20700)]
    ]
    assert series(run, start=700, end=710, times=1) == {
        "ok": True, "series": 2, "bookings": [5]}
    assert listed(run)[2]["people"] == 1


@pytest.mark.parametrize("field", ["every", "times", "people"])
@pytest.mark.parametrize("value", [0, -1, 1.5, 7.0, "7", None])
def test_bad_series_value(run, field, value):
    assert series(run, room="red", **{field: value}) == refused("bad_value")


def test_bad_series_time(run):
    assert series(run, end=540, room="red") == refused("bad_value")


@pytest.mark.parametrize("changes,code", [
    ({"room": "red"}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"start": 0, "end": 10}, "outside_hours"),
    ({}, "taken"),
])
def test_refused_series_changes_nothing(run, changes, code):
    book(run, 10620, 10680)
    run("set_hours", open=480, close=1080)
    before = listed(run), inbox(run)
    assert series(run, **changes) == refused(code)
    assert (listed(run), inbox(run)) == before
    assert series(run, start=700, end=710) == {
        "ok": True, "series": 1, "bookings": [2, 3, 4]}


def test_series_keeps_the_gap_to_itself(run):
    set_gap(run, 1381)
    assert series(run, every=1) == refused("taken")
    assert listed(run) == []
    set_gap(run, 1380)
    assert series(run, every=1)["ok"]


def test_cancel_series_takes_what_is_left(run):
    run("add_room", room="red", seats=4)
    series(run)
    book(run, 0, 10)
    run("cancel", booking=1)
    move(run, 100, 200, room="red", booking=3)
    assert cancel_series(run) == {"ok": True, "cancelled": 2}
    assert listed(run, "red") == []
    assert [b["booking"] for b in listed(run)] == [4]
    assert inbox(run)[-2:] == [
        message("cancelled", 10620, 10680, booking=2),
        message("cancelled", 100, 200, room="red", booking=3),
    ]
    assert cancel_series(run) == refused("unknown_series")
    assert series(run)["series"] == 2


def test_series_cancelled_one_by_one_is_unknown(run):
    series(run, times=1)
    run("cancel", booking=1)
    assert cancel_series(run) == refused("unknown_series")


@pytest.mark.parametrize("number", [2, 0, -1, "1", [1], None])
def test_unknown_series(run, number):
    series(run)
    book(run, 0, 10)
    before = listed(run)
    assert cancel_series(run, number) == refused("unknown_series")
    assert listed(run) == before
