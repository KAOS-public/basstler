import pytest

from commands import answer
from store import Store

OK = {"ok": True}


def booked(number, minutes):
    return {"ok": True, "booking": number, "minutes": minutes}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def store():
    store = Store()
    assert send(store, "add_room", room="blue", seats=8) == OK
    return store


def send(store, do, **fields):
    return answer(store, {"do": do, **fields})


def book(store, start, end, room="blue", person="ann"):
    return send(store, "book", room=room, start=start, end=end, person=person)


def numbers(store, **fields):
    listed = send(store, "bookings", room="blue", **fields)["bookings"]
    return [entry["booking"] for entry in listed]


def test_room_name_in_use(store):
    assert send(store, "add_room", room="blue", seats=8) == refused("exists")
    assert send(store, "add_room", room="  blue ", seats=8) == refused("exists")


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_room_name(store, name):
    assert send(store, "add_room", room=name, seats=8) == refused("bad_value")


def test_room_name_is_stripped_before_measuring(store):
    name = "a" * 12
    assert send(store, "add_room", room=f"  {name}  ", seats=8) == OK
    assert book(store, 0, 1, room=name) == booked(1, 1)


def test_only_making_a_room_strips_the_name(store):
    assert book(store, 0, 1, room=" blue ") == refused("unknown_room")


def test_booking_numbers_and_listing(store):
    assert book(store, 600, 660, person="bob") == booked(1, 60)
    assert book(store, 540, 600) == booked(2, 60)
    assert send(store, "bookings", room="blue") == {"ok": True, "bookings": [
        {"booking": 2, "start": 540, "end": 600, "person": "ann", "people": 1},
        {"booking": 1, "start": 600, "end": 660, "person": "bob", "people": 1},
    ]}


@pytest.mark.parametrize("start,end", [
    (-1, 5), (5, 5), (6, 5), (1.5, 5), (0, 5.5), ("0", 5), (0, None),
])
def test_bad_times(store, start, end):
    assert book(store, start, end) == refused("bad_value")


@pytest.mark.parametrize("start,end", [
    (100, 200), (50, 101), (199, 250), (120, 130), (50, 250),
])
def test_overlap_is_taken(store, start, end):
    book(store, 100, 200)
    assert book(store, start, end) == refused("taken")


def test_touching_and_other_rooms_are_free(store):
    book(store, 100, 200)
    send(store, "add_room", room="red", seats=8)
    assert book(store, 50, 100)["ok"]
    assert book(store, 200, 250)["ok"]
    assert book(store, 100, 200, room="red")["ok"]


def test_refused_booking_uses_no_number(store):
    book(store, 0, 10)
    book(store, 0, 10)
    assert book(store, 10, 20) == booked(2, 20)


def test_cancel_frees_the_time_and_not_the_number(store):
    book(store, 0, 10)
    assert send(store, "cancel", booking=1) == OK
    assert send(store, "cancel", booking=1) == refused("unknown_booking")
    assert numbers(store) == []
    assert book(store, 0, 10) == booked(2, 10)


@pytest.mark.parametrize("booking", [99, 0, "1", [1], None])
def test_unknown_booking(store, booking):
    assert send(store, "cancel", booking=booking) == refused("unknown_booking")


@pytest.mark.parametrize("do", ["fly", "", None, 3, ["book"], {}])
def test_unknown_command(store, do):
    assert send(store, do, first=0) == refused("unknown_command")


def test_unknown_room(store):
    assert book(store, 0, 1, room="red") == refused("unknown_room")
    assert send(store, "bookings", room="red") == refused("unknown_room")


def test_bad_value_precedes_unknown_room(store):
    assert book(store, 5, 5, room="red") == refused("bad_value")
    reply = send(store, "bookings", room="red", first=0)
    assert reply == refused("bad_value")


def test_first_cuts_the_list(store):
    for start in (20, 0, 10):
        book(store, start, start + 10)
    assert numbers(store, first=1) == [2]
    assert numbers(store, first=2) == [2, 3]
    assert numbers(store, first=9) == [2, 3, 1]


@pytest.mark.parametrize("first", [0, -1, 1.5, "1", None])
def test_bad_first(store, first):
    reply = send(store, "bookings", room="blue", first=first)
    assert reply == refused("bad_value")


def test_first_is_ignored_by_commands_that_change(store):
    assert send(store, "add_room", room="red", seats=8, first=0) == OK


def rooms(store, **fields):
    return send(store, "rooms", **fields)


@pytest.mark.parametrize("seats", [0, -1, 1.5, "8", None])
def test_bad_seats(store, seats):
    reply = send(store, "add_room", room="red", seats=seats)
    assert reply == refused("bad_value")


def test_bad_seats_precede_exists(store):
    reply = send(store, "add_room", room="blue", seats=0)
    assert reply == refused("bad_value")


@pytest.mark.parametrize("people", [0, -1, 1.5, "2", None])
def test_bad_people(store, people):
    reply = send(store, "book", room="red", start=0, end=1,
                 person="ann", people=people)
    assert reply == refused("bad_value")


def book_for(store, people, room="blue"):
    return send(store, "book", room=room, start=0, end=10,
                person="ann", people=people)


def test_people_up_to_the_seats_are_listed(store):
    assert book_for(store, 8) == booked(1, 10)
    listed = send(store, "bookings", room="blue")["bookings"]
    assert listed[0]["people"] == 8


def test_too_many_people_book_nothing(store):
    assert book_for(store, 9) == refused("too_small")
    assert numbers(store) == []
    assert book_for(store, 1) == booked(1, 10)


def test_too_small_between_unknown_room_and_taken(store):
    assert book_for(store, 9, room="red") == refused("unknown_room")
    book_for(store, 1)
    assert book_for(store, 9) == refused("too_small")


def test_no_rooms():
    assert rooms(Store()) == {"ok": True, "rooms": []}


def test_rooms_are_sorted_by_most_seats_then_name(store):
    for name, seats in (("red", 10), ("tan", 2), ("  ash ", 8)):
        send(store, "add_room", room=name, seats=seats)
    expected = [
        {"room": "red", "seats": 10},
        {"room": "ash", "seats": 8},
        {"room": "blue", "seats": 8},
        {"room": "tan", "seats": 2},
    ]
    assert rooms(store) == {"ok": True, "rooms": expected}
    assert rooms(store, first=2) == {"ok": True, "rooms": expected[:2]}
    assert rooms(store, first=0) == refused("bad_value")


def set_hours(store, opening, closing):
    return send(store, "set_hours", open=opening, close=closing)


def before(opening, closing):
    return {"ok": True, "before": {"open": opening, "close": closing}}


def test_set_hours_answers_with_the_hours_until_then(store):
    assert set_hours(store, 480, 1080) == before(0, 1440)
    assert set_hours(store, 0, 1) == before(480, 1080)
    assert set_hours(store, 1439, 1440) == before(0, 1)


@pytest.mark.parametrize("opening,closing", [
    (-1, 100), (100, 100), (101, 100), (0, 1441), (1440, 1441),
    (1.5, 100), (0, 99.5), ("0", 100), (0, None),
])
def test_bad_hours_change_nothing(store, opening, closing):
    assert set_hours(store, opening, closing) == refused("bad_value")
    assert set_hours(store, 0, 1440) == before(0, 1440)


@pytest.mark.parametrize("day", [0, 1, 5])
def test_booking_within_the_hours_of_any_day(store, day):
    set_hours(store, 480, 1080)
    midnight = day * 1440
    assert book(store, midnight + 480, midnight + 1080)["ok"]


@pytest.mark.parametrize("start,end", [
    (479, 600), (600, 1081), (0, 480), (1080, 1200), (600, 2040),
])
def test_booking_outside_the_hours(store, start, end):
    set_hours(store, 480, 1080)
    for midnight in (0, 1440):
        reply = book(store, midnight + start, midnight + end)
        assert reply == refused("outside_hours")
    assert numbers(store) == []


def test_booking_lies_within_one_day(store):
    assert book(store, 1439, 1441) == refused("outside_hours")
    assert book(store, 0, 1441) == refused("outside_hours")
    assert book(store, 1380, 1440) == booked(1, 60)
    assert book(store, 1440, 2880) == booked(2, 1500)


def test_outside_hours_between_too_small_and_taken(store):
    book(store, 0, 10)
    set_hours(store, 480, 1080)
    assert book_for(store, 9) == refused("too_small")
    assert book_for(store, 1) == refused("outside_hours")


def test_bookings_stay_when_the_hours_change(store):
    book(store, 0, 10)
    set_hours(store, 480, 1080)
    assert numbers(store) == [1]
    assert send(store, "cancel", booking=1) == OK


def move(store, booking, start, end, room="blue"):
    return send(store, "move", booking=booking, room=room,
                start=start, end=end)


def moved(minutes):
    return {"ok": True, "minutes": minutes}


def listed(store, room="blue"):
    return send(store, "bookings", room=room)["bookings"]


def test_move_keeps_number_person_and_people(store):
    send(store, "add_room", room="red", seats=8)
    book_for(store, 3)
    assert move(store, 1, 600, 660, room="red") == moved(60)
    assert listed(store) == []
    assert listed(store, "red") == [
        {"booking": 1, "start": 600, "end": 660, "person": "ann", "people": 3},
    ]
    assert book(store, 0, 10) == booked(2, 70)


@pytest.mark.parametrize("start,end", [(100, 200), (150, 250), (50, 150)])
def test_own_old_time_is_no_obstacle(store, start, end):
    book(store, 100, 200)
    assert move(store, 1, start, end) == moved(end - start)


def test_minutes_are_all_of_the_person_over_rooms_and_days(store):
    send(store, "add_room", room="red", seats=8)
    assert book(store, 0, 10) == booked(1, 10)
    assert book(store, 1440, 1460, room="red") == booked(2, 30)
    assert book(store, 100, 200, person="bob") == booked(3, 100)
    assert move(store, 1, 300, 305) == moved(25)
    send(store, "cancel", booking=2)
    assert book(store, 500, 501) == booked(4, 6)


@pytest.mark.parametrize("booking,room,start,end,code", [
    (9, "none", 5, 5, "bad_value"),
    (9, "none", 0, 10, "unknown_room"),
    (9, "tiny", 0, 10, "unknown_booking"),
    ("1", "blue", 0, 10, "unknown_booking"),
    ([1], "blue", 0, 10, "unknown_booking"),
    (1, "tiny", 0, 10, "too_small"),
    (1, "blue", 0, 10, "outside_hours"),
    (1, "blue", 700, 800, "taken"),
])
def test_refused_move_changes_nothing(store, booking, room, start, end, code):
    send(store, "add_room", room="tiny", seats=1)
    book_for(store, 2)
    book(store, 700, 800)
    set_hours(store, 480, 1080)
    before_move = listed(store)
    reply = move(store, booking, start, end, room=room)
    assert reply == refused(code)
    assert listed(store) == before_move
    assert listed(store, "tiny") == []


def test_cancelled_booking_cannot_be_moved(store):
    book(store, 0, 10)
    send(store, "cancel", booking=1)
    assert move(store, 1, 20, 30) == refused("unknown_booking")


def set_gap(store, minutes, room="blue"):
    return send(store, "set_gap", room=room, minutes=minutes)


def test_set_gap_answers_with_the_gap_until_then(store):
    assert set_gap(store, 15) == {"ok": True, "before": 0}
    assert set_gap(store, 0) == {"ok": True, "before": 15}
    assert set_gap(store, 5) == {"ok": True, "before": 0}


@pytest.mark.parametrize("minutes", [-1, 1.5, "15", None])
def test_bad_gap_changes_nothing(store, minutes):
    set_gap(store, 15)
    assert set_gap(store, minutes) == refused("bad_value")
    assert set_gap(store, 0) == {"ok": True, "before": 15}


def test_gap_of_unknown_room(store):
    assert set_gap(store, 15, room="red") == refused("unknown_room")
    assert set_gap(store, -1, room="red") == refused("bad_value")


@pytest.mark.parametrize("start,end,free", [
    (50, 85, True), (50, 86, False), (215, 250, True), (214, 250, False),
    (120, 130, False),
])
def test_gap_before_and_after(store, start, end, free):
    book(store, 100, 200)
    set_gap(store, 15)
    expected = booked(2, 100 + end - start) if free else refused("taken")
    assert book(store, start, end) == expected


def test_gap_holds_for_its_room_only(store):
    send(store, "add_room", room="red", seats=8)
    set_gap(store, 15)
    book(store, 0, 10, room="red")
    assert book(store, 10, 20, room="red")["ok"]


def test_gap_holds_for_moving(store):
    send(store, "add_room", room="red", seats=8)
    set_gap(store, 15)
    book(store, 100, 200)
    book(store, 100, 200, room="red")
    assert move(store, 2, 214, 250) == refused("taken")
    assert move(store, 1, 110, 210) == moved(200)
    assert move(store, 2, 225, 250) == moved(125)


def test_existing_bookings_stay_when_the_gap_grows(store):
    book(store, 0, 10)
    book(store, 10, 20)
    set_gap(store, 15)
    assert numbers(store) == [1, 2]


def test_gap_may_reach_into_another_day(store):
    book(store, 1430, 1440)
    set_gap(store, 15)
    assert book(store, 1440, 1450) == refused("taken")
    assert book(store, 1455, 1460)["ok"]


def free(store, **fields):
    reply = send(store, "free", room="blue", **fields)
    assert reply["ok"]
    return [(span["start"], span["end"]) for span in reply["free"]]


def test_free_answer_shape(store):
    set_hours = send(store, "set_hours", open=480, close=540)
    assert set_hours["ok"]
    assert send(store, "free", room="blue", day=0) == {
        "ok": True, "free": [{"start": 480, "end": 540}]}


def test_free_lies_between_bookings_on_the_asked_day(store):
    book(store, 1440 + 600, 1440 + 660)
    book(store, 1440 + 540, 1440 + 600)
    assert free(store, day=1) == [(1440, 1980), (2100, 2880)]
    assert free(store) == [(0, 1440)]


def test_free_keeps_the_gap_also_across_midnight(store):
    book(store, 1430, 1440)
    book(store, 1540, 1550)
    set_gap(store, 15)
    assert free(store, day=0) == [(0, 1415)]
    assert free(store, day=1) == [(1455, 1525), (1565, 2880)]


def test_free_with_bookings_outside_the_hours(store):
    book(store, 0, 100)
    book(store, 200, 300)
    book(store, 900, 1000)
    send(store, "set_hours", open=250, close=600)
    assert free(store) == [(300, 600)]


def test_free_of_a_full_day_is_empty(store):
    book(store, 0, 1440)
    assert free(store) == []


def test_free_with_overlapping_blocks(store):
    book(store, 100, 110)
    book(store, 120, 130)
    set_gap(store, 30)
    assert free(store) == [(0, 70), (160, 1440)]


def test_free_ignores_seats_and_other_rooms(store):
    send(store, "add_room", room="red", seats=1)
    book(store, 0, 100, room="red")
    assert free(store) == [(0, 1440)]


def test_free_can_carry_first(store):
    book(store, 100, 200)
    assert free(store, first=1) == [(0, 100)]


@pytest.mark.parametrize("fields", [
    {"day": -1}, {"day": 1.5}, {"day": "0"}, {"day": None}, {"first": 0}])
def test_free_refuses_bad_values_before_the_room(store, fields):
    assert send(store, "free", room="none", **fields) == refused("bad_value")


def test_free_of_unknown_room(store):
    assert send(store, "free", room="none") == refused("unknown_room")


def test_free_agrees_with_book(store):
    send(store, "set_hours", open=10, close=60)
    book(store, 20, 25)
    book(store, 40, 41)
    set_gap(store, 3)
    spans = free(store)
    for start in range(70):
        for end in range(start + 1, 71):
            inside = any(a <= start and end <= b for a, b in spans)
            reply = book(store, start, end)
            assert reply["ok"] == inside, (start, end)
            if reply["ok"]:
                send(store, "cancel", booking=reply["booking"])
