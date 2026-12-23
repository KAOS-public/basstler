import pytest

from commands import answer
from store import Store

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def run():
    store = Store()
    return lambda do, **fields: answer(store, {"do": do, **fields})


@pytest.fixture
def blue(run):
    run("add_room", room="blue", seats=8)
    return run


def booked(number, minutes):
    return {"ok": True, "booking": number, "minutes": minutes}


def book(run, start, end, room="blue", person="ann"):
    return run("book", room=room, start=start, end=end, person=person)


def test_add_room_once(run):
    assert run("add_room", room="blue", seats=8) == OK
    assert run("add_room", room="blue", seats=8) == refused("exists")
    assert run("add_room", room="  blue ", seats=8) == refused("exists")


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_room_name(run, name):
    assert run("add_room", room=name, seats=8) == refused("bad_value")


def test_room_name_is_trimmed_before_its_length_counts(run):
    padded = "  " + "a" * 12 + "  "
    assert run("add_room", room=padded, seats=8) == OK
    assert book(run, 0, 1, room="a" * 12) == booked(1, 1)


def test_bookings_are_sorted_by_start(blue):
    assert book(blue, 600, 660, person="bob") == booked(1, 60)
    assert book(blue, 540, 600) == booked(2, 60)
    assert blue("bookings", room="blue") == {"ok": True, "bookings": [
        {"booking": 2, "start": 540, "end": 600, "person": "ann",
         "people": 1},
        {"booking": 1, "start": 600, "end": 660, "person": "bob",
         "people": 1},
    ]}


@pytest.mark.parametrize("start,end", [
    (540, 600), (500, 541), (599, 700), (550, 560), (500, 700)])
def test_overlap_is_taken(blue, start, end):
    book(blue, 540, 600)
    assert book(blue, start, end) == refused("taken")


def test_other_room_is_free_and_refusals_use_no_number(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 0, 10)
    book(blue, 0, 10)
    assert book(blue, 0, 10, room="red") == booked(2, 20)


@pytest.mark.parametrize("start,end", [
    (-1, 10), (10, 10), (10, 9), (1.5, 10), (0, 2.5), ("0", 10), (0, None),
    (0, float("inf"))])
def test_bad_times(run, start, end):
    # bad_value wins over unknown_room
    assert book(run, start, end) == refused("bad_value")


def test_integral_float_is_a_whole_number(blue):
    book(blue, 0.0, 10.0)
    entry = blue("bookings", room="blue")["bookings"][0]
    assert (repr(entry["start"]), repr(entry["end"])) == ("0", "10")


def test_unknown_room(run):
    assert book(run, 0, 1) == refused("unknown_room")
    assert run("bookings", room="blue") == refused("unknown_room")


def test_cancel_frees_the_time_but_not_the_number(blue):
    book(blue, 0, 10)
    assert blue("cancel", booking=1) == OK
    assert blue("cancel", booking=1) == refused("unknown_booking")
    assert book(blue, 0, 10) == booked(2, 10)


@pytest.mark.parametrize("number", [0, 7, -1, 1.5, "1", None, [1], {}])
def test_cancel_unknown_booking(blue, number):
    book(blue, 0, 10)
    assert blue("cancel", booking=number) == refused("unknown_booking")


@pytest.mark.parametrize("do", ["fly", "", None, ["book"]])
def test_unknown_command(run, do):
    assert run(do, first=0) == refused("unknown_command")


def test_first_shortens_the_list(blue):
    book(blue, 10, 20)
    book(blue, 0, 10)
    everything = blue("bookings", room="blue")["bookings"]
    for first in (1, 2, 5, 10**30):
        assert blue("bookings", room="blue", first=first) == {
            "ok": True, "bookings": everything[:first]}


@pytest.mark.parametrize("first", [0, -1, 1.5, "1", None])
def test_bad_first_wins_over_unknown_room(run, first):
    assert run("bookings", room="no", first=first) == refused("bad_value")


def test_first_means_nothing_to_commands_without_a_list(run):
    assert run("add_room", room="blue", seats=8, first=0) == OK


@pytest.mark.parametrize("seats", [0, -1, 1.5, "8", None])
def test_bad_seats(run, seats):
    assert run("add_room", room="blue", seats=seats) == refused("bad_value")
    assert run("rooms") == {"ok": True, "rooms": []}


def test_bad_seats_win_over_exists(blue):
    assert blue("add_room", room="blue", seats=0) == refused("bad_value")


def test_rooms_are_sorted_by_most_seats_then_name(run):
    for name, seats in (("c", 4), ("b", 10), ("a", 10), (" d ", 2.0)):
        run("add_room", room=name, seats=seats)
    everything = [
        {"room": "a", "seats": 10}, {"room": "b", "seats": 10},
        {"room": "c", "seats": 4}, {"room": "d", "seats": 2}]
    answer_ = run("rooms")
    assert answer_ == {"ok": True, "rooms": everything}
    assert repr(answer_["rooms"][-1]["seats"]) == "2"
    assert run("rooms", first=2) == {"ok": True, "rooms": everything[:2]}
    assert run("rooms", first=0) == refused("bad_value")


def test_people_are_listed(blue):
    assert blue("book", room="blue", start=0, end=1, person="ann",
                people=8.0) == booked(1, 1)
    entry = blue("bookings", room="blue")["bookings"][0]
    assert repr(entry["people"]) == "8"


@pytest.mark.parametrize("people", [0, -1, 1.5, "2", None])
def test_bad_people_wins_over_unknown_room(run, people):
    assert run("book", room="no", start=0, end=1, person="ann",
               people=people) == refused("bad_value")


def test_too_small_comes_before_taken_and_uses_no_number(blue):
    def with_people(people, room="blue"):
        return blue("book", room=room, start=0, end=10, person="ann",
                    people=people)

    assert with_people(9) == refused("too_small")
    assert with_people(9, room="no") == refused("unknown_room")
    assert with_people(1) == booked(1, 10)
    assert with_people(9) == refused("too_small")
    assert with_people(8) == refused("taken")


def set_hours(run, opening, closing):
    return run("set_hours", open=opening, close=closing)


def test_set_hours_answers_with_the_hours_before(run):
    assert set_hours(run, 480.0, 1080) == {
        "ok": True, "before": {"open": 0, "close": 1440}}
    answer_ = set_hours(run, 0, 1440)
    assert answer_ == {"ok": True, "before": {"open": 480, "close": 1080}}
    assert repr(answer_["before"]["open"]) == "480"


@pytest.mark.parametrize("opening,closing", [
    (-1, 10), (10, 10), (10, 9), (0, 1441), (1440, 1441), (1.5, 10),
    (0, 2.5), ("0", 10), (0, None)])
def test_bad_hours_change_nothing(run, opening, closing):
    assert set_hours(run, opening, closing) == refused("bad_value")
    assert set_hours(run, 0, 1)["before"] == {"open": 0, "close": 1440}


@pytest.mark.parametrize("day", [0, 1440, 14400])
def test_booking_within_the_hours_of_any_day(blue, day):
    set_hours(blue, 480, 1080)
    assert book(blue, day + 479, day + 500) == refused("outside_hours")
    assert book(blue, day + 1000, day + 1081) == refused("outside_hours")
    assert book(blue, day + 480, day + 1080) == booked(1, 600)


def test_booking_lies_within_one_day(blue):
    assert book(blue, 1439, 1441) == refused("outside_hours")
    assert book(blue, 0, 1441) == refused("outside_hours")
    assert book(blue, 1440, 2880) == booked(1, 1440)
    assert book(blue, 0, 1440) == booked(2, 2880)


def test_outside_hours_comes_after_too_small_and_before_taken(blue):
    book(blue, 0, 100)
    set_hours(blue, 480, 1080)

    def early(room="blue", people=1):
        return blue("book", room=room, start=0, end=100, person="ann",
                    people=people)

    assert early(room="no") == refused("unknown_room")
    assert early(people=9) == refused("too_small")
    assert early() == refused("outside_hours")


def test_bookings_stay_when_the_hours_change(blue):
    book(blue, 0, 100)
    before = blue("bookings", room="blue")
    set_hours(blue, 480, 1080)
    assert blue("bookings", room="blue") == before
    assert blue("cancel", booking=1) == OK


def move(run, booking, start, end, room="blue"):
    return run("move", booking=booking, room=room, start=start, end=end)


def listed(run, room="blue"):
    return run("bookings", room=room)["bookings"]


def test_move_keeps_number_person_and_people(blue):
    blue("add_room", room="red", seats=8)
    blue("book", room="blue", start=0, end=10, person="ann", people=3)
    assert move(blue, 1.0, 600.0, 630, room="red") == {
        "ok": True, "minutes": 30}
    assert listed(blue) == []
    entry = listed(blue, "red")[0]
    assert entry == {"booking": 1, "start": 600, "end": 630,
                     "person": "ann", "people": 3}
    assert (repr(entry["booking"]), repr(entry["start"])) == ("1", "600")
    assert book(blue, 0, 10) == booked(2, 40)


def test_own_old_time_is_no_obstacle(blue):
    book(blue, 0, 60)
    assert move(blue, 1, 30, 90) == {"ok": True, "minutes": 60}
    assert move(blue, 1, 30, 90) == {"ok": True, "minutes": 60}


def test_minutes_count_all_bookings_of_that_person_only(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 0, 10)
    book(blue, 100, 200, person="bob")
    # the same time in two rooms counts twice
    assert book(blue, 0, 10, room="red") == booked(3, 20)
    assert book(blue, 1440, 1445) == booked(4, 25)
    assert move(blue, 1, 200, 201) == {"ok": True, "minutes": 16}
    blue("cancel", booking=3)
    assert move(blue, 1, 200, 201) == {"ok": True, "minutes": 6}


@pytest.mark.parametrize("fields,error", [
    ({"start": -1, "room": "no", "booking": 9}, "bad_value"),
    ({"end": 0, "room": "no", "booking": 9}, "bad_value"),
    ({"room": "no", "booking": 9}, "unknown_room"),
    ({"room": "no"}, "unknown_room"),
    ({"booking": 9, "room": "tiny"}, "unknown_booking"),
    ({"booking": [1]}, "unknown_booking"),
    ({"booking": "1"}, "unknown_booking"),
    ({"room": "tiny", "start": 0, "end": 10}, "too_small"),
    ({"start": 0, "end": 10}, "outside_hours"),
    ({"start": 1000, "end": 1010}, "taken"),
])
def test_refused_move_changes_nothing(blue, fields, error):
    blue("add_room", room="tiny", seats=1)
    blue("book", room="blue", start=600, end=660, person="ann", people=2)
    book(blue, 1000, 1100)
    set_hours(blue, 480, 1200)
    before = listed(blue), listed(blue, "tiny")
    request = {"booking": 1, "room": "blue", "start": 700, "end": 710}
    assert blue("move", **{**request, **fields}) == refused(error)
    assert (listed(blue), listed(blue, "tiny")) == before


def test_cancelled_booking_cannot_be_moved(blue):
    book(blue, 0, 10)
    blue("cancel", booking=1)
    assert move(blue, 1, 0, 10) == refused("unknown_booking")


def set_gap(run, minutes, room="blue"):
    return run("set_gap", room=room, minutes=minutes)


def test_set_gap_answers_with_the_gap_before_of_that_room(blue):
    blue("add_room", room="red", seats=8)
    assert set_gap(blue, 15.0) == {"ok": True, "before": 0}
    assert set_gap(blue, 5, room="red") == {"ok": True, "before": 0}
    answer_ = set_gap(blue, 0)
    assert answer_ == {"ok": True, "before": 15}
    assert repr(answer_["before"]) == "15"


@pytest.mark.parametrize("minutes", [-1, 1.5, "15", None, float("inf")])
def test_bad_gap_wins_over_unknown_room_and_changes_nothing(blue, minutes):
    assert set_gap(blue, minutes, room="no") == refused("bad_value")
    assert set_gap(blue, minutes) == refused("bad_value")
    assert set_gap(blue, 0) == {"ok": True, "before": 0}


def test_gap_of_unknown_room(run):
    assert set_gap(run, 15) == refused("unknown_room")


@pytest.mark.parametrize("start,end,free", [
    (500, 525, True), (500, 526, False), (500, 540, False),
    (600, 700, False), (614, 700, False), (615, 700, True)])
def test_gap_before_and_after_a_booking(blue, start, end, free):
    book(blue, 540, 600)
    set_gap(blue, 15)
    expected = booked(2, 60 + end - start) if free else refused("taken")
    assert book(blue, start, end) == expected


def test_gap_reaches_over_midnight(blue):
    set_gap(blue, 15)
    book(blue, 1430, 1440)
    assert book(blue, 1440, 1450) == refused("taken")


def test_gap_holds_in_its_room_only(blue):
    blue("add_room", room="red", seats=8)
    set_gap(blue, 15)
    book(blue, 0, 10, room="red")
    assert book(blue, 10, 20, room="red") == booked(2, 20)


def test_bookings_stay_when_the_gap_changes(blue):
    book(blue, 0, 10)
    book(blue, 10, 20)
    before = listed(blue)
    set_gap(blue, 15)
    assert listed(blue) == before


def test_move_keeps_the_gap_but_not_to_its_own_old_time(blue):
    book(blue, 0, 60)
    book(blue, 100, 160)
    set_gap(blue, 15)
    before = listed(blue)
    assert move(blue, 1, 30, 86) == refused("taken")
    assert listed(blue) == before
    assert move(blue, 1, 25, 85) == {"ok": True, "minutes": 120}


def test_move_into_a_room_keeps_its_gap(blue):
    blue("add_room", room="red", seats=8)
    set_gap(blue, 15, room="red")
    book(blue, 0, 10)
    book(blue, 0, 10, room="red")
    assert move(blue, 1, 10, 20, room="red") == refused("taken")


def free(run, **fields):
    answer_ = run("free", **{"room": "blue", **fields})
    assert answer_["ok"]
    return [(span["start"], span["end"]) for span in answer_["free"]]


def test_free_answer_of_an_empty_room(blue):
    assert blue("free", room="blue", day=0) == {
        "ok": True, "free": [{"start": 0, "end": 1440}]}


def test_free_lies_between_the_bookings_within_the_hours(blue):
    set_hours(blue, 480, 1080)
    book(blue, 600, 660)
    book(blue, 540, 600)
    book(blue, 1020, 1080)
    assert free(blue) == [(480, 540), (660, 1020)]


def test_free_is_of_the_asked_day_and_by_default_of_day_0(blue):
    book(blue, 1440, 2000)
    assert free(blue) == [(0, 1440)]
    assert free(blue, day=1.0) == [(2000, 2880)]
    assert repr(free(blue, day=2.0)) == "[(2880, 4320)]"


def test_free_keeps_the_gap_also_over_midnight(blue):
    book(blue, 1430, 1440)
    book(blue, 1540, 1600)
    book(blue, 2880, 2890)
    set_gap(blue, 15)
    assert free(blue) == [(0, 1415)]
    assert free(blue, day=1) == [(1455, 1525), (1615, 2865)]


def test_free_can_be_empty(blue):
    book(blue, 0, 10)
    set_gap(blue, 10**6)
    assert free(blue) == []


def test_free_keeps_bookings_that_are_now_outside_the_hours(blue):
    book(blue, 400, 450)
    book(blue, 500, 600)
    set_hours(blue, 480, 550)
    set_gap(blue, 40)
    assert free(blue) == []
    set_gap(blue, 10)
    assert free(blue) == [(480, 490)]


def test_free_does_not_care_about_seats_or_other_rooms(blue):
    blue("add_room", room="red", seats=1)
    blue("book", room="blue", start=0, end=10, person="ann", people=8)
    assert free(blue, room="red") == [(0, 1440)]


def test_free_takes_first(blue):
    book(blue, 100, 200)
    assert free(blue, first=1) == [(0, 100)]


@pytest.mark.parametrize("fields", [
    {"day": -1}, {"day": 1.5}, {"day": "0"}, {"day": None}, {"first": 0}])
def test_free_bad_value_wins_over_unknown_room(run, fields):
    assert run("free", room="no", **fields) == refused("bad_value")


def test_free_of_unknown_room(run):
    assert run("free", room="blue") == refused("unknown_room")


def test_free_agrees_with_book_minute_by_minute(blue):
    for start, end in ((1430, 1440), (1500, 1520), (1525, 1530),
                       (1700, 1800), (2885, 2900)):
        book(blue, start, end)
    set_hours(blue, 5, 1435)
    set_gap(blue, 12)
    spans = free(blue, day=1)
    for minute in range(1440, 2880):
        accepted = book(blue, minute, minute + 1)
        assert accepted["ok"] == any(s <= minute < e for s, e in spans)
        if accepted["ok"]:
            blue("cancel", booking=accepted["booking"])
    for start, end in spans:
        accepted = book(blue, start, end)
        assert accepted["ok"]
        blue("cancel", booking=accepted["booking"])


def messages(run, person="ann", **fields):
    answer_ = run("messages", person=person, **fields)
    assert answer_["ok"]
    return answer_["messages"]


def message(kind, booking, start, end, room="blue"):
    return {"kind": kind, "booking": booking, "room": room,
            "start": start, "end": end}


def test_messages_of_an_unheard_of_person(run):
    assert run("messages", person="nobody") == {"ok": True, "messages": []}


def test_each_change_sends_one_message_oldest_first(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 540, 600)
    move(blue, 1.0, 600.0, 660, room="red")
    blue("cancel", booking=1.0)
    sent = messages(blue)
    assert sent == [
        message("booked", 1, 540, 600),
        message("moved", 1, 600, 660, room="red"),
        message("cancelled", 1, 600, 660, room="red")]
    assert repr(sent[2]["booking"]) == "1"


def test_move_to_the_same_place_sends_a_message(blue):
    book(blue, 0, 10)
    move(blue, 1, 0, 10)
    assert messages(blue)[1:] == [message("moved", 1, 0, 10)]


def test_messages_go_to_the_person_of_the_booking(blue):
    book(blue, 0, 10)
    book(blue, 10, 20, person="bob")
    assert messages(blue) == [message("booked", 1, 0, 10)]
    assert messages(blue, "bob") == [message("booked", 2, 10, 20)]


def test_refused_commands_send_nothing(blue):
    book(blue, 0, 10)
    book(blue, 0, 10)
    move(blue, 1, 0, 2000)
    blue("cancel", booking=9)
    assert messages(blue) == [message("booked", 1, 0, 10)]


def test_messages_take_first(blue):
    book(blue, 0, 10)
    book(blue, 10, 20)
    assert messages(blue, first=1) == [message("booked", 1, 0, 10)]
    assert blue("messages", person="ann", first=0) == refused("bad_value")


def test_messages_of_one_command_are_sent_by_booking_number():
    store = Store()
    store.add_room("blue", 8)
    for start in (0, 10):
        store.book("blue", start, start + 10, "ann", 1)
    store.send_messages()
    store.cancel(2)
    store.cancel(1)
    store.send_messages()
    assert [m.booking for m in store.messages_to("ann")] == [1, 2, 1, 2]


def series(run, start=540, end=600, every=7, times=3, **fields):
    return run("book_series", **{
        "room": "blue", "start": start, "end": end, "person": "ann",
        "every": every, "times": times, **fields})


def series_booked(number, bookings, minutes):
    return {"ok": True, "series": number, "bookings": bookings,
            "minutes": minutes}


def cancel_series(run, number):
    return run("cancel_series", series=number)


def test_series_books_the_same_time_every_so_many_days(blue):
    book(blue, 0, 10)
    assert series(blue, people=2) == series_booked(1, [2, 3, 4], 190)
    assert [(b["booking"], b["start"], b["end"], b["people"])
            for b in listed(blue)[1:]] == [
        (2, 540, 600, 2), (3, 10620, 10680, 2), (4, 20700, 20760, 2)]
    assert messages(blue)[1:] == [
        message("booked", 2, 540, 600),
        message("booked", 3, 10620, 10680),
        message("booked", 4, 20700, 20760)]


def test_series_takes_integral_floats_and_one_person_by_default(blue):
    answer_ = series(blue, every=1.0, times=2.0)
    assert answer_ == series_booked(1, [1, 2], 120)
    assert [b["people"] for b in listed(blue)] == [1, 1]
    assert repr(listed(blue)[1]["start"]) == "1980"


@pytest.mark.parametrize("fields", [
    {"every": 0}, {"every": 1.5}, {"every": "7"}, {"every": None},
    {"times": 0}, {"times": -1}, {"times": 2.5}, {"times": None},
    {"people": 0}, {"start": -1}, {"end": 540}])
def test_series_bad_value_wins_over_unknown_room(run, fields):
    assert series(run, room="no", **fields) == refused("bad_value")


@pytest.mark.parametrize("fields,error", [
    ({"room": "no"}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"start": 0, "end": 10}, "outside_hours"),
    ({}, "taken"),
])
def test_refused_series_books_nothing_and_uses_no_number(blue, fields, error):
    set_hours(blue, 480, 1080)
    book(blue, 20700, 20760, person="bob")  # in the way of the third one
    before = listed(blue)
    assert series(blue, **fields) == refused(error)
    assert listed(blue) == before
    assert messages(blue) == []
    assert series(blue, times=2) == series_booked(1, [2, 3], 120)


def test_series_keeps_the_gap_between_its_own_bookings(blue):
    set_gap(blue, 1381)
    assert series(blue, every=1) == refused("taken")
    assert listed(blue) == []
    set_gap(blue, 1380)
    assert series(blue, every=1) == series_booked(1, [1, 2, 3], 180)


def test_very_long_series_stops_at_the_first_refusal(blue):
    book(blue, 1980, 2040)
    assert series(blue, every=1, times=10**30) == refused("taken")


def test_cancel_series_cancels_what_is_left_of_it(blue):
    blue("add_room", room="red", seats=8)
    series(blue)
    series(blue, start=700, end=710, times=1)
    blue("cancel", booking=2)
    move(blue, 3, 0, 10, room="red")
    assert cancel_series(blue, 1.0) == {"ok": True, "cancelled": 2}
    assert [b["booking"] for b in listed(blue)] == [4]
    assert listed(blue, "red") == []
    assert messages(blue)[-2:] == [
        message("cancelled", 1, 540, 600),
        message("cancelled", 3, 0, 10, room="red")]
    assert cancel_series(blue, 1) == refused("unknown_series")


def test_series_with_no_booking_left_is_unknown(blue):
    series(blue, times=1)
    blue("cancel", booking=1)
    assert cancel_series(blue, 1) == refused("unknown_series")


@pytest.mark.parametrize("number", [0, 7, -1, 1.5, "1", None, [1], {}])
def test_cancel_unknown_series(blue, number):
    book(blue, 0, 10)
    series(blue)
    assert cancel_series(blue, number) == refused("unknown_series")
    assert len(listed(blue)) == 4


WEEK = 7 * 1440


def set_quota(run, minutes, person="ann"):
    return run("set_quota", person=person, minutes=minutes)


def test_set_quota_answers_with_the_quota_before(run):
    assert set_quota(run, 300) == {"ok": True, "before": None}
    assert set_quota(run, 0.0) == {"ok": True, "before": 300}
    assert set_quota(run, None) == {"ok": True, "before": 0}
    assert set_quota(run, 5) == {"ok": True, "before": None}


@pytest.mark.parametrize("minutes", [-1, 1.5, "60", [1]])
def test_bad_quota_changes_nothing(run, minutes):
    set_quota(run, 300)
    assert set_quota(run, minutes) == refused("bad_value")
    assert set_quota(run, None) == {"ok": True, "before": 300}


def test_quota_counts_all_rooms_of_one_week(blue):
    blue("add_room", room="red", seats=8)
    set_quota(blue, 120)
    book(blue, 0, 60)
    assert book(blue, 100, 160, room="red") == booked(2, 120)
    assert book(blue, WEEK - 1, WEEK) == refused("over_quota")
    assert book(blue, WEEK, WEEK + 120) == booked(3, 240)
    assert book(blue, 200, 260, person="bob") == booked(4, 60)


def test_no_quota_again_lifts_the_limit(blue):
    set_quota(blue, 0)
    assert book(blue, 0, 60) == refused("over_quota")
    set_quota(blue, None)
    assert book(blue, 0, 60) == booked(1, 60)


@pytest.mark.parametrize("start,end,people,error", [
    (0, 60, 9, "too_small"),
    (0, 60, 1, "outside_hours"),
    (540, 600, 1, "over_quota"),
])
def test_place_of_over_quota_among_errors(blue, start, end, people, error):
    set_hours(blue, 480, 1080)
    book(blue, 540, 600, person="bob")
    set_quota(blue, 0)
    assert blue("book", room="blue", start=start, end=end, person="ann",
                people=people) == refused(error)


def test_move_does_not_count_the_old_time(blue):
    set_quota(blue, 60)
    book(blue, 0, 60)
    assert move(blue, 1, 30, 90) == {"ok": True, "minutes": 60}
    assert move(blue, 1, 0, 61) == refused("over_quota")
    assert move(blue, 1, WEEK, WEEK + 60) == {"ok": True, "minutes": 60}


def test_move_into_a_full_week_is_over_quota(blue):
    set_quota(blue, 60)
    book(blue, 0, 60)
    book(blue, WEEK, WEEK + 60)
    before = listed(blue)
    assert move(blue, 2, 100, 160) == refused("over_quota")
    assert listed(blue) == before


def test_lower_quota_keeps_bookings_but_limits_moves(blue):
    book(blue, 0, 60)
    set_quota(blue, 30)
    assert len(listed(blue)) == 1
    assert move(blue, 1, 100, 160) == refused("over_quota")
    assert move(blue, 1, 100, 130) == {"ok": True, "minutes": 30}


def test_series_counts_its_own_bookings_per_week(blue):
    set_quota(blue, 120)
    assert series(blue, every=1) == refused("over_quota")
    assert listed(blue) == []
    assert messages(blue) == []
    assert series(blue, every=7) == series_booked(1, [1, 2, 3], 180)


def test_free_ignores_quotas(blue):
    set_quota(blue, 0)
    assert blue("free", room="blue") == {
        "ok": True, "free": [{"start": 0, "end": 1440}]}


def wait(run, start=0, end=60, room="blue", person="bob", **fields):
    return run("book", room=room, start=start, end=end, person=person,
               wait=True, **fields)


def waiting_as(number):
    return {"ok": True, "waiting": number}


def waiting_numbers(run, room="blue"):
    return [w["waiting"] for w in run("waiting", room=room)["waiting"]]


def test_wait_books_at_once_when_the_time_is_free(blue):
    assert wait(blue) == booked(1, 60)
    assert waiting_numbers(blue) == []


@pytest.mark.parametrize("value", [False, None, 1, "true"])
def test_only_true_waits(blue, value):
    book(blue, 0, 60)
    assert blue("book", room="blue", start=0, end=60, person="bob",
                wait=value) == refused("taken")
    assert waiting_numbers(blue) == []


def test_taken_booking_waits_and_is_listed_highest_first(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 0, 60)
    book(blue, 0, 60, room="red")
    assert wait(blue, people=2.0) == waiting_as(1)
    assert wait(blue, room="red") == waiting_as(2)
    assert wait(blue, 30.0, 90, person="cem") == waiting_as(3)
    newest = {"waiting": 3, "start": 30, "end": 90, "person": "cem",
              "people": 1}
    oldest = {"waiting": 1, "start": 0, "end": 60, "person": "bob",
              "people": 2}
    assert blue("waiting", room="blue") == {
        "ok": True, "waiting": [newest, oldest]}
    assert blue("waiting", room="blue", first=1) == {
        "ok": True, "waiting": [newest]}
    assert blue("waiting", room="blue", first=0) == refused("bad_value")
    assert blue("waiting", room="no") == refused("unknown_room")
    assert messages(blue, "bob") == []
    assert book(blue, 100, 110) == booked(3, 130)


@pytest.mark.parametrize("fields,error", [
    ({"start": -1}, "bad_value"),
    ({"room": "no"}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"end": 2000}, "outside_hours"),
    ({"person": "ann"}, "over_quota"),
])
def test_other_errors_refuse_a_waiting_booking(blue, fields, error):
    book(blue, 0, 60)
    set_quota(blue, 60)
    assert wait(blue, **fields) == refused(error)
    assert waiting_numbers(blue) == []


def test_waiting_request_is_booked_when_the_time_gets_free(blue):
    book(blue, 0, 60)
    wait(blue, people=3)
    assert blue("cancel", booking=1) == OK
    assert listed(blue) == [{"booking": 2, "start": 0, "end": 60,
                             "person": "bob", "people": 3}]
    assert messages(blue, "bob") == [message("booked", 2, 0, 60)]
    assert waiting_numbers(blue) == []
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")


def test_waiting_requests_are_tried_in_the_order_of_numbers(blue):
    book(blue, 0, 60)
    wait(blue, 0, 40, person="bob")
    wait(blue, 30, 60, person="cem")  # in the way of the first one
    wait(blue, 40, 60, person="dee")
    blue("cancel", booking=1)
    assert [(b["booking"], b["person"]) for b in listed(blue)] == [
        (2, "bob"), (3, "dee")]
    assert waiting_numbers(blue) == [2]


def test_move_answers_without_the_waiting_booking(blue):
    book(blue, 0, 60)
    wait(blue, person="ann")
    assert move(blue, 1, 100, 160) == {"ok": True, "minutes": 60}
    assert [b["booking"] for b in listed(blue)] == [2, 1]
    assert messages(blue)[1:] == [
        message("moved", 1, 100, 160), message("booked", 2, 0, 60)]


def test_waiting_request_waits_until_all_rules_allow_it(blue):
    book(blue, 500, 560)
    wait(blue, 500, 560)
    set_hours(blue, 600, 700)
    set_quota(blue, 0, person="bob")
    blue("cancel", booking=1)
    assert listed(blue) == []
    set_hours(blue, 0, 1440)
    assert waiting_numbers(blue) == [1]
    set_quota(blue, None, person="bob")
    assert [b["booking"] for b in listed(blue)] == [2]


def test_smaller_gap_lets_a_waiting_request_in(blue):
    set_gap(blue, 15)
    book(blue, 0, 60)
    wait(blue, 60, 90)
    set_gap(blue, 0)
    assert len(listed(blue)) == 2


def test_waiting_requests_are_tried_after_any_accepted_command_only():
    store = Store()
    store.add_room("blue", 8)
    store.book("blue", 0, 60, "ann", 1)
    store.add_waiting("blue", 0, 60, "bob", 1)
    store.cancel(1)
    assert not answer(store, {"do": "cancel", "booking": 9})["ok"]
    assert store.bookings_in("blue") == []
    assert answer(store, {"do": "rooms"})["ok"]
    assert [b.number for b in store.bookings_in("blue")] == [2]


def test_cancelled_waiting_request_is_never_booked(blue):
    book(blue, 0, 60)
    wait(blue)
    assert blue("cancel_waiting", waiting=1.0) == OK
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")
    blue("cancel", booking=1)
    assert listed(blue) == []
    book(blue, 0, 60)
    assert wait(blue) == waiting_as(2)


@pytest.mark.parametrize("number", [0, 7, -1, 1.5, "1", None, [1], {}])
def test_cancel_unknown_waiting(blue, number):
    book(blue, 0, 60)
    wait(blue)
    assert blue("cancel_waiting", waiting=number) == refused("unknown_waiting")
    assert waiting_numbers(blue) == [1]


def block(run, start=600, end=720, room="blue"):
    return run("block", room=room, start=start, end=end)


def blocked_as(number):
    return {"ok": True, "block": number}


def test_blocks_are_listed_highest_first_until_ended(blue):
    assert block(blue) == blocked_as(1)
    assert block(blue, 0, 3000) == blocked_as(2)
    first = {"block": 1, "start": 600, "end": 720}
    second = {"block": 2, "start": 0, "end": 3000}
    assert blue("blocks", room="blue") == {
        "ok": True, "blocks": [second, first]}
    assert blue("blocks", room="blue", first=1) == {
        "ok": True, "blocks": [second]}
    assert blue("unblock", block=2) == OK
    assert blue("blocks", room="blue") == {"ok": True, "blocks": [first]}


@pytest.mark.parametrize("number", [0, 1, 2, "1", None, [1]])
def test_unblock_of_unknown_or_ended_block(blue, number):
    block(blue)
    blue("unblock", block=1)
    assert blue("unblock", block=number) == refused("unknown_block")


@pytest.mark.parametrize("do,fields,error", [
    ("block", {"room": "red", "start": 5, "end": 5}, "bad_value"),
    ("block", {"room": "red", "start": 0, "end": 5}, "unknown_room"),
    ("blocks", {"room": "red"}, "unknown_room"),
    ("blocks", {"room": "red", "first": 0}, "bad_value")])
def test_refused_block_commands(blue, do, fields, error):
    assert blue(do, **fields) == refused(error)


def test_block_cancels_only_overlapping_bookings_of_its_room(blue):
    blue("add_room", room="red", seats=8)
    blue("set_gap", room="blue", minutes=15)
    book(blue, 700, 760)
    book(blue, 525, 600)
    book(blue, 775, 800, person="bob")
    book(blue, 600, 720, room="red")
    book(blue, 620, 630, person="bob")
    assert block(blue) == blocked_as(1)
    left = blue("bookings", room="blue")["bookings"]
    assert [b["booking"] for b in left] == [2, 3]
    assert len(blue("bookings", room="red")["bookings"]) == 1
    assert messages(blue)[-1] == message(
        "cancelled", 1, 700, 760)


@pytest.mark.parametrize("start,end", [
    (599, 601), (600, 720), (650, 660), (719, 800), (500, 800)])
def test_booking_that_overlaps_a_block_is_blocked(blue, start, end):
    block(blue)
    assert book(blue, start, end) == refused("blocked")


def test_booking_may_touch_a_block_without_a_gap(blue):
    block(blue)
    assert book(blue, 540, 600) == booked(1, 60)
    assert book(blue, 720, 780) == booked(2, 120)


@pytest.mark.parametrize("start,end,free", [
    (540, 585, True), (540, 586, False), (735, 800, True), (734, 800, False)])
def test_gap_before_and_after_a_block(blue, start, end, free):
    set_gap(blue, 15)
    block(blue)
    assert book(blue, start, end)["ok"] == free
    if not free:
        assert book(blue, start, end) == refused("blocked")


def test_too_close_to_a_block_is_blocked_not_waited_for(blue):
    book(blue, 500, 560)
    set_gap(blue, 15)
    block(blue)
    assert wait(blue, 560, 590) == refused("blocked")


def test_block_keeps_bookings_that_are_only_within_the_gap(blue):
    set_gap(blue, 15)
    book(blue, 540, 600)
    book(blue, 720, 780)
    block(blue)
    assert numbers(blue, "blue") == [1, 2]


def test_move_series_and_swap_keep_the_gap_to_blocks(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 590, 600)  # stays, although it gets too close to the block
    book(blue, 0, 60, room="red")
    set_gap(blue, 15)
    block(blue)
    assert blue("move", booking=2, room="blue",
                start=530, end=590) == refused("blocked")
    assert series(blue, 725, 760) == refused("blocked")
    assert blue("swap", first=1, second=2) == refused("blocked")


@pytest.mark.parametrize("blocked_room,booked_room", [
    ("blue", "hall"), ("hall", "blue")])
def test_the_larger_gap_counts_towards_a_block(hall, blocked_room,
                                               booked_room):
    set_gap(hall, 15)
    block(hall, room=blocked_room)
    assert book(hall, 500, 586, room=booked_room) == refused("blocked")
    assert free(hall, room=booked_room)[0] == (0, 585)
    assert book(hall, 500, 585, room=booked_room)["ok"]


def test_block_of_several_days_closes_only_its_room(blue):
    blue("add_room", room="red", seats=8)
    block(blue, 600, 3000)
    assert book(blue, 1500, 1600) == refused("blocked")
    assert book(blue, 1500, 1600, room="red") == booked(1, 100)


def test_place_of_blocked_among_errors(blue):
    blue("set_quota", person="ann", minutes=0)
    block(blue)
    assert book(blue, 600, 660) == refused("blocked")
    blue("set_hours", open=0, close=600)
    assert book(blue, 600, 660) == refused("outside_hours")


def test_move_and_series_into_a_block_are_blocked(blue):
    book(blue, 0, 60)
    block(blue, 2040, 2160)
    assert blue("move", booking=1, room="blue",
                start=2040, end=2100) == refused("blocked")
    assert series(blue, 600, 660, every=1) == refused("blocked")
    assert len(blue("bookings", room="blue")["bookings"]) == 1


def test_blocked_time_is_not_waited_for(blue):
    block(blue)
    assert wait(blue, 600, 660) == refused("blocked")


def test_waiting_request_stays_until_the_block_ends(blue):
    book(blue, 540, 660)
    wait(blue, 600, 660)
    block(blue)
    assert waiting_numbers(blue) == [1]
    blue("unblock", block=1)
    assert waiting_numbers(blue) == []


def test_block_lets_a_waiting_request_in_outside_of_it(blue):
    book(blue, 540, 660)
    wait(blue, 540, 600)
    block(blue)
    assert waiting_numbers(blue) == []


def test_free_keeps_the_gap_to_blocks(blue):
    set_gap(blue, 15)
    block(blue)
    block(blue, 660, 800)
    assert free(blue) == [(0, 585), (815, 1440)]


def remove_room(run, room="blue"):
    return run("remove_room", room=room)


def test_removed_room_is_unknown_and_not_listed(blue):
    assert remove_room(blue) == OK
    assert blue("rooms") == {"ok": True, "rooms": []}
    assert book(blue, 0, 60) == refused("unknown_room")
    assert remove_room(blue) == refused("unknown_room")


def test_remove_room_cancels_its_bookings_with_messages(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 600, 660)
    book(blue, 0, 60, room="red")
    series(blue, 700, 760, times=2)
    assert remove_room(blue) == OK
    assert messages(blue)[-3:] == [
        message("cancelled", 1, 600, 660),
        message("cancelled", 3, 700, 760),
        message("cancelled", 4, 10780, 10840)]
    assert [b["booking"] for b in listed(blue, "red")] == [2]
    assert blue("cancel", booking=1) == refused("unknown_booking")
    assert cancel_series(blue, 1) == refused("unknown_series")


def test_remove_room_ends_its_waiting_requests_and_blocks_only(blue):
    blue("add_room", room="red", seats=8)
    for room in ("blue", "red"):
        book(blue, 0, 60, room=room)
        wait(blue, room=room)
        block(blue, room=room)
    remove_room(blue)
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert blue("unblock", block=1) == refused("unknown_block")
    assert waiting_numbers(blue, "red") == [2]
    assert blue("unblock", block=2) == OK


def test_new_room_of_a_removed_name_has_nothing_of_the_old(blue):
    blue("set_gap", room="blue", minutes=15)
    book(blue, 0, 60)
    wait(blue)
    block(blue)
    remove_room(blue)
    assert blue("add_room", room="blue", seats=2) == OK
    assert blue("bookings", room="blue") == {"ok": True, "bookings": []}
    assert blue("waiting", room="blue") == {"ok": True, "waiting": []}
    assert blue("blocks", room="blue") == {"ok": True, "blocks": []}
    assert blue("set_gap", room="blue", minutes=0) == {"ok": True, "before": 0}
    assert book(blue, 600, 660) == booked(2, 60)


def test_removing_a_room_lets_waiting_requests_of_other_rooms_in(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 0, 60, room="red")
    wait(blue, room="red")
    book(blue, 0, 60, person="bob")
    blue("set_quota", person="bob", minutes=60)
    blue("cancel", booking=1)
    assert waiting_numbers(blue, "red") == [1]
    remove_room(blue)
    assert waiting_numbers(blue, "red") == []
    assert [b["booking"] for b in listed(blue, "red")] == [3]


def swap(run, first=1, second=2):
    return run("swap", first=first, second=second)


def swapped(minutes):
    return {"ok": True, "minutes": minutes}


def places(run, room="blue"):
    return {b["booking"]: (b["start"], b["end"], b["person"], b["people"])
            for b in listed(run, room)}


def test_swap_exchanges_rooms_and_times_only(blue):
    blue("add_room", room="red", seats=8)
    blue("book", room="blue", start=0, end=60, person="ann", people=2)
    book(blue, 100, 220, room="red", person="bob")
    book(blue, 300, 310, person="bob")
    assert swap(blue) == swapped(60 + 120 + 10)
    assert places(blue) == {2: (0, 60, "bob", 1), 3: (300, 310, "bob", 1)}
    assert places(blue, "red") == {1: (100, 220, "ann", 2)}
    assert messages(blue)[-1] == message("moved", 1, 100, 220, room="red")
    assert messages(blue, "bob")[-1] == message("moved", 2, 0, 60)


def test_swap_counts_a_person_once_and_sends_by_booking_number(blue):
    book(blue, 0, 60)
    book(blue, 100, 220)
    assert swap(blue, 2, 1) == swapped(180)
    assert messages(blue)[-2:] == [
        message("moved", 1, 100, 220), message("moved", 2, 0, 60)]


@pytest.mark.parametrize("first,second", [(1, 1), (1, 1.0), (7, 7)])
def test_swap_of_the_same_booking_is_bad_value(blue, first, second):
    book(blue, 0, 60)
    assert swap(blue, first, second) == refused("bad_value")


@pytest.mark.parametrize("first,second", [
    (1, 7), (7, 1), (1, "1"), (None, 1), ([1], 1)])
def test_swap_of_unknown_booking(blue, first, second):
    book(blue, 0, 60)
    assert swap(blue, first, second) == refused("unknown_booking")


def test_swap_keeps_the_gap_between_the_two_new_places(blue):
    book(blue, 0, 60)
    book(blue, 60, 90)
    blue("set_gap", room="blue", minutes=5)
    assert swap(blue) == refused("taken")


def test_swap_keeps_the_gap_to_other_bookings(blue):
    blue("add_room", room="red", seats=8)
    book(blue, 0, 60)
    book(blue, 0, 30, room="red")
    book(blue, 65, 90, room="red")
    blue("set_gap", room="red", minutes=40)
    assert swap(blue) == refused("taken")


@pytest.mark.parametrize("first,second", [(1, 2), (2, 1)])
def test_swap_answers_with_the_first_error_of_both_places(
        blue, first, second):
    blue("add_room", room="red", seats=2)
    blue("book", room="blue", start=600, end=660, person="ann", people=3)
    book(blue, 0, 60, room="red", person="bob")
    blue("set_hours", open=300, close=1440)
    before = places(blue), places(blue, "red"), messages(blue)
    # One new place is outside the hours, the other room is too small.
    assert swap(blue, first, second) == refused("too_small")
    assert (places(blue), places(blue, "red"), messages(blue)) == before


def test_swap_obeys_hours_of_bookings_that_stayed(blue):
    book(blue, 0, 60)
    book(blue, 600, 660)
    blue("set_hours", open=300, close=1440)
    assert swap(blue) == refused("outside_hours")


def test_swap_counts_quota_by_the_new_places(blue):
    week = 7 * 1440
    book(blue, 0, 60)
    book(blue, week, week + 120, person="bob")
    set_quota(blue, 60)
    assert swap(blue) == refused("over_quota")
    set_quota(blue, 120)
    assert swap(blue) == swapped(120 + 60)


def test_swap_within_a_full_week_leaves_out_both_old_places(blue):
    book(blue, 0, 60)
    book(blue, 100, 220)
    set_quota(blue, 180)
    assert swap(blue) == swapped(180)


def test_swap_lets_a_waiting_request_in(blue):
    week = 7 * 1440
    book(blue, 0, 60, person="bob")
    book(blue, week, week + 60)
    book(blue, 100, 160)
    wait(blue, 100, 160)
    set_quota(blue, 60, person="bob")
    blue("cancel", booking=3)
    assert waiting_numbers(blue) == [1]
    assert swap(blue) == swapped(120)
    assert waiting_numbers(blue) == []


def find(run, people=1, minutes=60, **fields):
    return run("find", people=people, minutes=minutes, **fields)


def found(room, start):
    return {"ok": True, "room": room, "start": start}


def test_find_takes_the_earliest_time_over_all_rooms(blue):
    blue("add_room", room="red", seats=20)
    book(blue, 0, 100)
    book(blue, 0, 50, room="red")
    assert find(blue) == found("red", 50)


@pytest.mark.parametrize("name,seats,first", [
    ("zed", 9, "zed"), ("amber", 4, "blue"),
    ("amber", 8, "amber"), ("cyan", 8, "blue")])
def test_find_picks_the_first_room_in_the_order_of_lists(
        blue, name, seats, first):
    blue("add_room", room=name, seats=seats)
    assert find(blue) == found(first, 0)


def test_find_needs_enough_seats(blue):
    blue("add_room", room="red", seats=2)
    assert find(blue, people=2) == found("blue", 0)
    assert find(blue, people=8) == found("blue", 0)
    assert find(blue, people=9) == refused("nothing_free")


def test_find_without_rooms(run):
    assert find(run) == refused("nothing_free")


def test_find_obeys_hours_gaps_and_blocks_of_the_day(blue):
    day = 1440
    blue("set_hours", open=480, close=720)
    blue("set_gap", room="blue", minutes=10)
    book(blue, day + 480, day + 500)
    blue("block", room="blue", start=day + 560, end=day + 600)
    assert find(blue, minutes=40, day=1) == found("blue", day + 510)
    assert find(blue, minutes=41, day=1) == found("blue", day + 610)
    assert find(blue, minutes=110, day=1) == found("blue", day + 610)
    assert find(blue, minutes=111, day=1) == refused("nothing_free")
    assert find(blue) == found("blue", 480)


def test_find_stays_within_one_day(blue):
    assert find(blue, minutes=1440) == found("blue", 0)
    assert find(blue, minutes=1441) == refused("nothing_free")


def test_find_ignores_quotas_and_waiting_requests(blue):
    book(blue, 0, 60)
    wait(blue, 0, 60)
    set_quota(blue, 0)
    assert find(blue) == found("blue", 60)


@pytest.mark.parametrize("fields", [
    {"people": 0}, {"people": 1.5}, {"minutes": 0}, {"minutes": "60"},
    {"day": -1}, {"day": None}])
def test_find_with_bad_values(run, fields):
    # bad_value wins over nothing_free
    assert find(run, **fields) == refused("bad_value")


def test_find_books_nothing(blue):
    assert find(blue) == found("blue", 0)
    assert find(blue) == found("blue", 0)
    assert listed(blue) == []


def join(run, room="hall", parts=("blue", "red")):
    return run("join", room=room, parts=list(parts))


@pytest.fixture
def hall(blue):
    """blue and red joined to hall, green and blue joined to lounge."""
    blue("add_room", room="red", seats=4)
    blue("add_room", room="green", seats=2)
    join(blue)
    join(blue, "lounge", ["green", "blue"])
    return blue


def numbers(run, room):
    return [b["booking"] for b in run("bookings", room=room)["bookings"]]


def test_joined_room_has_the_seats_of_its_parts_and_no_gap(blue):
    blue("add_room", room="red", seats=4)
    blue("set_gap", room="blue", minutes=10)
    assert join(blue, "  hall ", ["blue", "red", "blue"]) == OK
    assert blue("rooms")["rooms"][0] == {"room": "hall", "seats": 12}
    assert blue("set_gap", room="hall", minutes=0) == {"ok": True, "before": 0}


@pytest.mark.parametrize("room,parts", [
    ("new", []), ("new", ["blue"]), ("new", ["blue", "blue"]),
    ("new", "blue"), ("new", None), ("", ["blue", "red"]),
    ("new", ["hall", "green"]), ("new", ["nowhere", "hall"]),
    ("blue", ["hall", "red"])])
def test_bad_join(hall, room, parts):
    assert hall("join", room=room, parts=parts) == refused("bad_value")


def test_join_of_unknown_part_or_used_name(hall):
    assert join(hall, "blue", ["red", "no"]) == refused("unknown_room")
    assert join(hall, "green", ["blue", "red"]) == refused("exists")


@pytest.mark.parametrize("first,second", [
    ("blue", "hall"), ("hall", "blue"), ("hall", "lounge")])
def test_rooms_in_each_others_way_are_taken(hall, first, second):
    book(hall, 0, 60, room=first)
    assert book(hall, 30, 90, room=second) == refused("taken")
    assert book(hall, 60, 90, room=second) == booked(2, 90)


def test_rooms_without_a_common_part_do_not_disturb(hall):
    book(hall, 0, 60, room="red")
    assert book(hall, 0, 60, room="lounge") == booked(2, 120)
    assert numbers(hall, "hall") == []


@pytest.mark.parametrize("gapped", ["blue", "hall"])
@pytest.mark.parametrize("first,second", [("blue", "hall"), ("hall", "blue")])
def test_larger_gap_is_kept_between_rooms(hall, gapped, first, second):
    hall("set_gap", room=gapped, minutes=10)
    book(hall, 100, 200, room=first)
    assert book(hall, 209, 300, room=second) == refused("taken")
    assert book(hall, 50, 91, room=second) == refused("taken")
    assert hall("free", room=second)["free"] == [
        {"start": 0, "end": 90}, {"start": 210, "end": 1440}]
    assert book(hall, 210, 300, room=second)["ok"]


@pytest.mark.parametrize("closed,wanted", [
    ("blue", "hall"), ("hall", "blue"), ("hall", "lounge")])
def test_block_counts_for_rooms_in_the_way(hall, closed, wanted):
    book(hall, 0, 60, room=wanted)
    book(hall, 100, 160, room=wanted)
    block(hall, 30, 100, room=closed)
    assert numbers(hall, wanted) == [2]
    assert book(hall, 90, 95, room=wanted) == refused("blocked")
    assert hall("free", room=wanted)["free"] == [
        {"start": 0, "end": 30}, {"start": 160, "end": 1440}]
    assert hall("blocks", room=wanted)["blocks"] == []


def test_block_from_before_the_join_counts(blue):
    blue("add_room", room="red", seats=4)
    block(blue, 0, 60)
    join(blue)
    assert book(blue, 0, 60, room="hall") == refused("blocked")


def test_move_and_swap_respect_joined_rooms(hall):
    book(hall, 0, 60, room="hall")
    book(hall, 100, 160, room="red")
    assert hall("move", booking=2, room="blue", start=30,
                end=90) == refused("taken")
    assert hall("move", booking=1, room="blue", start=30, end=90)["ok"]
    assert hall("swap", first=1, second=2)["ok"]


def test_waiting_for_a_joined_room(hall):
    book(hall, 0, 60)
    assert hall("book", room="hall", start=0, end=60, person="bob",
                wait=True) == {"ok": True, "waiting": 1}
    assert hall("waiting", room="blue")["waiting"] == []
    hall("cancel", booking=1)
    assert numbers(hall, "hall") == [2]


def test_find_passes_over_rooms_in_the_way(hall):
    book(hall, 0, 60)
    assert find(hall, people=10) == found("hall", 60)


def test_removing_a_part_removes_its_joined_rooms(hall):
    book(hall, 0, 10, room="hall")
    book(hall, 20, 30, room="lounge")
    book(hall, 40, 50, room="blue")
    assert remove_room(hall, "blue") == OK
    assert [r["room"] for r in hall("rooms")["rooms"]] == ["red", "green"]
    sent = hall("messages", person="ann")["messages"][3:]
    assert [(m["kind"], m["booking"]) for m in sent] == [
        ("cancelled", 1), ("cancelled", 2), ("cancelled", 3)]


def test_removing_a_joined_room_keeps_its_parts(hall):
    book(hall, 0, 10)
    assert remove_room(hall, "hall") == OK
    assert numbers(hall, "blue") == [1]
    assert book(hall, 0, 10, room="red")["ok"]


def at(run, time):
    assert run("now", time=time) == OK


def numbers(run, room="blue"):
    return [b["booking"] for b in run("bookings", room=room)["bookings"]]


def kinds(run, person="ann"):
    return [m["kind"] for m in run("messages", person=person)["messages"]]


@pytest.mark.parametrize("time", [99, -1, 100.5, "200", None])
def test_clock_never_goes_back(run, time):
    at(run, 100)
    at(run, 100)
    assert run("now", time=time) == refused("bad_value")


def test_nothing_is_booked_before_now(blue):
    at(blue, 100)
    assert book(blue, 99, 200) == refused("past")
    assert blue("book", room="blue", start=99, end=200, person="ann",
                wait=True) == refused("past")
    assert blue("book_series", room="blue", start=99, end=200, person="ann",
                every=1, times=3) == refused("past")
    assert blue("block", room="blue", start=99, end=200) == refused("past")
    assert book(blue, 100, 200) == booked(1, 100)
    assert blue("move", booking=1, room="blue", start=99,
                end=200) == refused("past")


def test_past_stands_directly_before_too_small(blue):
    at(blue, 100)
    blue("set_hours", open=480, close=1080)
    assert blue("book", room="blue", start=0, end=10, person="ann",
                people=9) == refused("past")
    assert blue("book", room="red", start=0, end=10,
                person="ann") == refused("unknown_room")
    assert blue("block", room="red", start=0,
                end=10) == refused("unknown_room")


def test_started_booking_stays(blue):
    book(blue, 10, 20)
    book(blue, 200, 300)
    at(blue, 11)
    assert blue("cancel", booking=1) == refused("past")
    assert blue("move", booking=1, room="blue", start=400,
                end=410) == refused("past")
    assert blue("swap", first=1, second=2) == refused("past")
    assert blue("swap", first=2, second=1) == refused("past")
    assert blue("swap", first=1, second=9) == refused("unknown_booking")
    assert numbers(blue) == [1, 2]
    assert kinds(blue) == ["booked", "booked"]


def test_booking_that_starts_now_can_be_cancelled(blue):
    book(blue, 10, 20)
    at(blue, 10)
    assert blue("cancel", booking=1) == OK


def test_cancel_series_passes_over_started_bookings(blue):
    blue("book_series", room="blue", start=10, end=20, person="ann",
         every=1, times=3)
    at(blue, 11)
    assert blue("cancel_series", series=1) == {"ok": True, "cancelled": 2}
    assert numbers(blue) == [1]
    assert blue("cancel_series", series=1) == refused("unknown_series")


def test_block_leaves_started_bookings(blue):
    book(blue, 10, 200)
    book(blue, 200, 300)
    at(blue, 100)
    assert blue("block", room="blue", start=100,
                end=400) == {"ok": True, "block": 1}
    assert numbers(blue) == [1]
    assert kinds(blue) == ["booked", "booked", "cancelled"]


def test_remove_room_tells_nothing_of_started_bookings(blue):
    book(blue, 10, 20)
    book(blue, 200, 300)
    at(blue, 100)
    assert blue("remove_room", room="blue") == OK
    assert kinds(blue) == ["booked", "booked", "cancelled"]
    blue("add_room", room="blue", seats=8)
    assert numbers(blue) == []


def test_waiting_request_ends_once_its_start_has_passed(blue):
    book(blue, 10, 30)
    for start in (15, 20):
        blue("book", room="blue", start=start, end=25, person="bob",
             wait=True)
    at(blue, 20)
    assert [w["waiting"] for w in blue("waiting", room="blue")["waiting"]
            ] == [2]
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert kinds(blue, "bob") == []


def test_free_and_find_begin_now(blue):
    at(blue, 1440 + 100)
    today = {"ok": True, "free": [{"start": 1540, "end": 2880}]}
    assert blue("free", room="blue") == today
    assert blue("free", room="blue", day=0) == {"ok": True, "free": []}
    assert blue("find", people=1, minutes=10) == {
        "ok": True, "room": "blue", "start": 1540}
    assert blue("find", people=1, minutes=10,
                day=0) == refused("nothing_free")


def confirm(run, booking):
    return run("confirm", booking=booking)


def need_confirmation(run, minutes=100):
    assert run("set_confirm", minutes=minutes)["ok"]


def test_set_confirm_answers_with_the_value_before(run):
    assert run("set_confirm", minutes=120) == {"ok": True, "before": None}
    assert run("set_confirm", minutes=1) == {"ok": True, "before": 120}
    assert run("set_confirm", minutes=None) == {"ok": True, "before": 1}
    assert run("set_confirm", minutes=5) == {"ok": True, "before": None}


@pytest.mark.parametrize("minutes", [0, -1, 1.5, "120"])
def test_bad_confirm_minutes(run, minutes):
    assert run("set_confirm", minutes=minutes) == refused("bad_value")


def test_confirm_refusals(blue):
    book(blue, 10, 20)
    assert confirm(blue, 2) == refused("unknown_booking")
    assert confirm(blue, [1]) == refused("unknown_booking")
    at(blue, 11)
    assert confirm(blue, 1) == refused("past")


def test_confirm_twice_sends_no_message(blue):
    book(blue, 10, 20)
    at(blue, 10)
    assert confirm(blue, 1) == OK
    assert confirm(blue, 1) == OK
    assert kinds(blue) == ["booked"]


def test_now_cancels_what_is_not_confirmed_in_time(blue):
    for start in (49, 50, 149, 150, 120):
        book(blue, start, start + 1)
    confirm(blue, 5)
    need_confirmation(blue)
    assert numbers(blue) == [1, 2, 5, 3, 4]  # setting it cancels nothing
    at(blue, 50)
    assert numbers(blue) == [1, 5, 4]
    sent = blue("messages", person="ann")["messages"][5:]
    assert [(m["kind"], m["booking"]) for m in sent] == [
        ("cancelled", 2), ("cancelled", 3)]


def test_each_now_cancels_even_at_the_same_time(blue):
    need_confirmation(blue)
    at(blue, 10)
    book(blue, 20, 30)
    assert numbers(blue) == [1]
    at(blue, 10)
    assert numbers(blue) == []


def test_nothing_is_cancelled_once_unset(blue):
    book(blue, 20, 30)
    need_confirmation(blue)
    need_confirmation(blue, None)
    at(blue, 10)
    assert numbers(blue) == [1]


@pytest.mark.parametrize("change", [
    {"room": "red", "start": 20, "end": 30},
    {"room": "blue", "start": 25, "end": 30},
    {"room": "blue", "start": 20, "end": 35},
])
def test_moved_booking_must_be_confirmed_again(blue, change):
    blue("add_room", room="red", seats=8)
    book(blue, 20, 30)
    confirm(blue, 1)
    assert blue("move", booking=1, **change)["ok"]
    need_confirmation(blue)
    at(blue, 0)
    assert kinds(blue)[-1] == "cancelled"


def test_move_to_the_same_place_keeps_confirmation(blue):
    book(blue, 20, 30)
    confirm(blue, 1)
    assert blue("move", booking=1, room="blue", start=20, end=30)["ok"]
    need_confirmation(blue)
    at(blue, 0)
    assert numbers(blue) == [1]


def test_swapped_bookings_must_be_confirmed_again(blue):
    book(blue, 20, 30)
    book(blue, 40, 50)
    confirm(blue, 1)
    confirm(blue, 2)
    assert blue("swap", first=1, second=2)["ok"]
    need_confirmation(blue)
    at(blue, 0)
    assert numbers(blue) == []


def test_waiting_request_takes_the_place_of_a_cancelled_booking(blue):
    book(blue, 20, 30)
    blue("book", room="blue", start=20, end=30, person="bob", wait=True)
    need_confirmation(blue)
    at(blue, 0)
    assert numbers(blue) == [2]
    at(blue, 0)
    assert numbers(blue) == []


def usage(*minutes_by_room):
    return {"ok": True, "rooms": [
        {"room": room, "minutes": minutes}
        for room, minutes in minutes_by_room
    ]}


@pytest.fixture
def one_hall(blue):
    blue("add_room", room="red", seats=4)
    blue("join", room="hall", parts=["blue", "red"])
    return blue


def test_usage_lists_every_room_in_the_order_of_rooms(one_hall):
    assert one_hall("usage", week=0) == usage(
        ("hall", 0), ("blue", 0), ("red", 0))


def test_usage_without_rooms(run):
    assert run("usage", week=0) == {"ok": True, "rooms": []}


def test_usage_of_joined_room_counts_for_its_parts_only_downwards(one_hall):
    book(one_hall, 0, 60, room="hall")
    book(one_hall, 60, 90, room="blue")
    assert one_hall("usage", week=0) == usage(
        ("hall", 60), ("blue", 90), ("red", 60))


def test_usage_counts_only_the_week_asked_for(blue):
    book(blue, WEEK - 60, WEEK)
    book(blue, WEEK, WEEK + 30)
    book(blue, WEEK + 30, WEEK + 50, person="bob")
    assert blue("usage", week=0) == usage(("blue", 60))
    assert blue("usage", week=1) == usage(("blue", 50))
    assert blue("usage", week=2) == usage(("blue", 0))


def test_usage_defaults_to_the_present_week_and_keeps_past_bookings(blue):
    book(blue, 0, 60)
    book(blue, WEEK, WEEK + 30)
    assert blue("usage") == usage(("blue", 60))
    blue("now", time=WEEK + 100)
    assert blue("usage") == usage(("blue", 30))
    assert blue("usage", week=0) == usage(("blue", 60))


def test_usage_ignores_cancelled_bookings_waiting_requests_and_blocks(blue):
    book(blue, 0, 60)
    blue("book", room="blue", start=0, end=60, person="bob", wait=True)
    blue("block", room="blue", start=100, end=200)
    assert blue("usage") == usage(("blue", 60))
    blue("block", room="blue", start=0, end=60)
    assert blue("usage") == usage(("blue", 0))


def test_usage_can_be_cut_with_first(one_hall):
    assert one_hall("usage", first=1) == usage(("hall", 0))


@pytest.mark.parametrize("fields", [
    {"week": -1}, {"week": 0.5}, {"week": "0"}, {"week": None}, {"first": 0},
])
def test_usage_with_bad_value(blue, fields):
    assert blue("usage", **fields) == refused("bad_value")


def rename(run, person="ann", name="anna"):
    return run("rename_person", person=person, name=name)


def kinds_and_bookings(run, person):
    return [(m["kind"], m["booking"])
            for m in run("messages", person=person)["messages"]]


def persons(run, command, field, room="blue"):
    return [entry["person"] for entry in run(command, room=room)[field]]


def test_rename_person_everywhere_without_a_message(blue):
    book(blue, 0, 60)
    blue("book", room="blue", start=0, end=60, person="ann", wait=True)
    blue("set_quota", person="ann", minutes=300)
    assert rename(blue) == OK
    assert persons(blue, "bookings", "bookings") == ["anna"]
    assert persons(blue, "waiting", "waiting") == ["anna"]
    assert kinds_and_bookings(blue, "anna") == [("booked", 1)]
    assert kinds_and_bookings(blue, "ann") == []
    assert blue("set_quota", person="anna", minutes=None)["before"] == 300
    assert blue("set_quota", person="ann", minutes=None)["before"] is None


def test_rename_person_renames_past_bookings_too(blue):
    book(blue, 0, 60)
    blue("now", time=100)
    rename(blue)
    assert persons(blue, "bookings", "bookings") == ["anna"]


def test_merged_messages_are_in_the_order_of_sending(blue):
    book(blue, 0, 60, person="anna")
    book(blue, 60, 120)
    book(blue, 120, 180, person="bob")
    blue("cancel", booking=1)
    blue("cancel", booking=2)
    rename(blue)
    assert kinds_and_bookings(blue, "anna") == [
        ("booked", 1), ("booked", 2), ("cancelled", 1), ("cancelled", 2)]
    assert kinds_and_bookings(blue, "bob") == [("booked", 3)]


@pytest.mark.parametrize("old,new,merged", [
    (100, 200, 200), (200, 100, 100), (100, 0, 0), (100, None, 100),
    (None, 200, 200), (None, None, None),
])
def test_quota_of_merged_persons(run, old, new, merged):
    run("set_quota", person="ann", minutes=old)
    run("set_quota", person="anna", minutes=new)
    rename(run)
    assert run("set_quota", person="anna", minutes=None)["before"] == merged
    assert run("set_quota", person="ann", minutes=None)["before"] is None


def test_merged_bookings_count_together_and_stay_over_quota(blue):
    blue("set_quota", person="anna", minutes=60)
    book(blue, 0, 60)
    book(blue, 60, 120, person="anna")
    assert rename(blue) == OK
    assert persons(blue, "bookings", "bookings") == ["anna", "anna"]
    assert book(blue, 200, 201, person="anna") == refused("over_quota")
    assert book(blue, 200, 260) == booked(3, 60)


def test_waiting_request_is_tried_under_the_merged_quota(blue):
    blue("set_quota", person="anna", minutes=120)
    book(blue, 0, 60)
    book(blue, 100, 160, person="bob")
    blue("book", room="blue", start=100, end=160, person="ann", wait=True)
    blue("set_quota", person="ann", minutes=60)
    blue("cancel", booking=2)
    assert persons(blue, "waiting", "waiting") == ["ann"]
    rename(blue)
    assert persons(blue, "waiting", "waiting") == []
    assert persons(blue, "bookings", "bookings") == ["anna", "anna"]
    assert kinds_and_bookings(blue, "anna") == [("booked", 1), ("booked", 3)]


def test_rename_person_to_the_same_name_changes_nothing(blue):
    book(blue, 0, 60)
    blue("set_quota", person="ann", minutes=60)
    assert rename(blue, name="ann") == OK
    assert persons(blue, "bookings", "bookings") == ["ann"]
    assert kinds_and_bookings(blue, "ann") == [("booked", 1)]
    assert blue("set_quota", person="ann", minutes=None)["before"] == 60


def test_rename_of_an_unheard_of_person_changes_nothing(blue):
    book(blue, 0, 60, person="anna")
    blue("set_quota", person="anna", minutes=60)
    assert rename(blue) == OK
    assert persons(blue, "bookings", "bookings") == ["anna"]
    assert kinds_and_bookings(blue, "anna") == [("booked", 1)]
    assert blue("set_quota", person="anna", minutes=None)["before"] == 60


def test_rename_keeps_confirmation_and_series(blue):
    blue("set_confirm", minutes=30)
    blue("book_series", room="blue", start=100, end=160, person="ann",
         every=1, times=2)
    blue("confirm", booking=1)
    rename(blue)
    blue("now", time=90)
    assert persons(blue, "bookings", "bookings") == ["anna", "anna"]
    assert blue("cancel_series", series=1) == {"ok": True, "cancelled": 2}


def planned(run, **fields):
    return [b["booking"] for b in run("plan", **fields)["bookings"]]


def test_plan_tells_everything_about_each_booking(blue):
    book(blue, 540, 600)
    entry = {"booking": 1, "room": "blue", "start": 540, "end": 600,
             "person": "ann", "people": 1, "confirmed": False}
    assert blue("plan", day=0) == {"ok": True, "bookings": [entry]}
    blue("confirm", booking=1)
    assert blue("plan", day=0)["bookings"] == [{**entry, "confirmed": True}]


def test_plan_is_sorted_by_start_then_like_lists_of_rooms(run):
    for name, seats in [("small", 2), ("b", 5), ("a", 5), ("big", 9)]:
        run("add_room", room=name, seats=seats)
    book(run, 100, 160, room="big")
    for name in ["small", "b", "a"]:
        book(run, 0, 60, room=name)
    book(run, 100, 160, room="small")
    assert planned(run) == [4, 3, 2, 1, 5]
    assert planned(run, first=2) == [4, 3]


def test_plan_has_only_the_bookings_of_that_day(blue):
    book(blue, 1440, 1500)
    book(blue, 1380, 1440)
    book(blue, 2880, 2940)
    assert planned(blue, day=0) == [2]
    assert planned(blue, day=1) == [1]
    assert planned(blue, day=3) == []


def test_plan_without_a_day_is_of_the_present_day(blue):
    book(blue, 1440, 1500)
    assert planned(blue) == []
    blue("now", time=1600)
    assert planned(blue) == [1]


def test_plan_lists_a_joined_booking_once_under_its_room(blue):
    blue("add_room", room="red", seats=2)
    blue("join", room="hall", parts=["blue", "red"])
    book(blue, 0, 60, room="hall")
    assert [b["room"] for b in blue("plan")["bookings"]] == ["hall"]


@pytest.mark.parametrize("fields", [
    {"day": -1}, {"day": 1.5}, {"day": None}, {"first": 0}])
def test_plan_refuses_bad_values(run, fields):
    assert run("plan", **fields) == refused("bad_value")
