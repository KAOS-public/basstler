"""Rooms and bookings."""

from kit import standing, statement

OK = {"ok": True}
BLUE = {"do": "add_room", "room": "blue", "seats": 8}
RED = {"do": "add_room", "room": "red", "seats": 8}
ROOMS = {"do": "rooms"}
LIST = {"do": "bookings", "room": "blue"}


def refused(code):
    return {"ok": False, "error": code}


def book(start, end, room="blue", person="ann"):
    return {"do": "book", "room": room, "start": start, "end": end, "person": person}


def entry(number, start, end, person="ann", people=1):
    return {"booking": number, "start": start, "end": end, "person": person, "people": people}


def room(name, seats):
    return {"room": name, "seats": seats}


def add(name, seats):
    return {"do": "add_room", **room(name, seats)}


def cancel(number):
    return {"do": "cancel", "booking": number}


def move(number, start, end, room="blue"):
    return {"do": "move", "booking": number, "room": room, "start": start, "end": end}


def gap(minutes, room="blue"):
    return {"do": "set_gap", "room": room, "minutes": minutes}


add_room = statement("add_room", "`add_room` with `room` and `seats` adds a room of that name with that many seats. A name in use is refused with `exists`.")


@add_room.case()
def adds_each_name_once(run):
    assert run([BLUE, RED, BLUE]) == [OK, OK, refused("exists")]


booking = statement(
    "book",
    "`book` with `room`, `start`, `end`, `person` and optionally `people` books the room from `start` up to, not including, `end` and answers "
    "with `booking`, the number of the booking (when the time is taken, `wait` can make it a waiting request instead, see `waiting_request`). Times are whole minutes counted from the beginning of day 0 (a day has "
    "1440), so day d runs from minute d*1440 to (d+1)*1440. The time must be allowed by `within_hours`.",
)


@booking.case()
def books_a_room(run):
    assert run([BLUE, book(540, 600), LIST])[1:] == [{"ok": True, "booking": 1}, {"ok": True, "bookings": [entry(1, 540, 600)]}]


@booking.case()
def books_from_minute_zero_over_midnight(run):
    assert run([BLUE, book(0, 3000)])[-1] == refused("outside_hours")


numbers = statement(
    "booking_numbers",
    "Bookings are numbered 1, 2, 3, ... across all rooms together. A refused `book` uses up no number, and the number "
    "of a cancelled booking is never given again. `book_series` numbers its bookings from the same count; a refused one uses up no number. "
    "A waiting request uses up no booking number until it becomes a booking.",
)


@numbers.case()
def one_count_for_all_rooms(run):
    answers = run([BLUE, RED, book(0, 10), book(0, 10), book(0, 10, "red"), cancel(2), book(0, 10, "red")])
    assert [a.get("booking") for a in answers if "booking" in a] == [1, 2, 3]
    assert answers[3] == refused("taken")


times = statement(
    "book_times",
    "`book`, `book_series`, `move` and `block` are refused with `bad_value` unless `start` and `end` are whole numbers (JSON integers: `540`, not `540.0` "
    "or `\"540\"`), `start` is at least 0 and `end` is greater than `start`.",
)


@times.case()
def refuses_bad_times(run):
    bad = [(-1, 10), (10, 10), (10, 9), (1.5, 10), (0, 10.5), (0.0, 10), ("0", 10), (0, None), ([0], 10)]
    assert run([BLUE] + [book(s, e) for s, e in bad])[1:] == [refused("bad_value")] * len(bad)


@times.case()
def refuses_bad_times_for_a_move(run):
    bad = [(-1, 10), (10, 10), (1.5, 10), (0, 10.0), ("0", 10), (False, 10), (0, True), (0, None)]
    answers = run([BLUE, book(0, 10)] + [move(1, s, e) for s, e in bad] + [LIST])
    assert answers[2:-1] == [refused("bad_value")] * len(bad)
    assert answers[-1]["bookings"] == [entry(1, 0, 10)]


@times.case()
def refuses_booleans_as_times(run):
    answers = run([BLUE, book(False, 10), book(0, True)])
    assert answers[1:] == [refused("bad_value")] * 2


rooms_known = statement("unknown_room", "`book`, `book_series`, `move`, `bookings`, `set_gap`, `free`, `waiting`, `block` and `remove_room` refuse a name that no room has (never added, or removed and not added again) with `unknown_room`.")


@rooms_known.case()
def refuses_a_missing_room(run):
    assert run([book(0, 10), LIST]) == [refused("unknown_room")] * 2


@rooms_known.case()
def refuses_a_gap_for_a_missing_room(run):
    assert run([RED, gap(5)])[-1] == refused("unknown_room")


@rooms_known.case()
def refuses_free_times_of_a_missing_room(run):
    assert run([RED, free(0)])[-1] == refused("unknown_room")


def series(start, end, every=1, times=2, room="blue", person="ann"):
    return {**book(start, end, room, person), "do": "book_series", "every": every, "times": times}


def cancel_series(number):
    return {"do": "cancel_series", "series": number}


def booked(number, *bookings):
    return {"ok": True, "series": number, "bookings": list(bookings)}


def free(day, room="blue"):
    return {"do": "free", "room": room, "day": day}


def stretches(*spans):
    return {"ok": True, "free": [{"start": start, "end": end} for start, end in spans]}


overlap = statement(
    "no_overlap",
    "Two bookings in one room may not overlap, and may touch (one ends where the other starts) only as far as `gap_kept` allows: a `book` that shares a "
    "minute with a booking of that room is refused with `taken` (unless it waits, see `waiting_request`; also a `book_series` with such a booking), and so is a `move` that would share a minute with "
    "another booking of the new room; the old time of the moved booking is no obstacle. Bookings in different rooms do not affect each other.",
)


@overlap.case()
def touching_is_allowed(run):
    assert all(a["ok"] for a in run([BLUE, RED, book(100, 200), book(200, 300), book(50, 100), book(100, 200, "red")]))


@overlap.case()
def a_move_is_blocked_by_others_but_not_by_itself(run):
    answers = run([BLUE, book(100, 200), book(300, 400), move(1, 250, 301), move(1, 150, 250), move(1, 200, 300), move(1, 200, 300)])
    assert answers[3:] == [refused("taken"), OK, OK, OK]


@overlap.case()
def overlapping_is_taken(run):
    spans = [(100, 200), (99, 101), (199, 201), (120, 130), (50, 250)]
    answers = run([BLUE, book(100, 200)] + [book(s, e, person="bob") for s, e in spans])
    assert answers[2:] == [refused("taken")] * len(spans)


cancelling = statement(
    "cancel",
    "`cancel` with `booking` removes the booking of that number, which frees its time. A number that no booking has, or "
    "one that was cancelled, is refused with `unknown_booking`.",
)


@cancelling.case()
def frees_the_time(run):
    answers = run([BLUE, book(0, 10), cancel(1), LIST, book(0, 10)])
    assert answers[2:] == [OK, {"ok": True, "bookings": []}, {"ok": True, "booking": 2}]


@cancelling.case()
def refuses_a_missing_or_cancelled_booking(run):
    answers = run([cancel(1), BLUE, book(0, 10), cancel(2), cancel(0), cancel(1), cancel(1)])
    assert [answers[i] for i in (0, 3, 4, 6)] == [refused("unknown_booking")] * 4


listing = statement(
    "bookings",
    "`bookings` with `room` answers with `bookings`: one `{booking, start, end, person, people}` for each booking of that room "
    "that is not cancelled, sorted by `start`.",
)


@listing.case()
def lists_one_room_by_start(run):
    answers = run([BLUE, RED, book(300, 400), book(0, 10, "red"), book(100, 200, person="bob"), LIST])
    assert answers[-1] == {"ok": True, "bookings": [entry(3, 100, 200, "bob"), entry(1, 300, 400)]}


@listing.case()
def lists_how_many_people(run):
    answers = run([BLUE, {**book(0, 10), "people": 3}, book(10, 20), LIST])
    assert answers[-1]["bookings"] == [entry(1, 0, 10, people=3), entry(2, 10, 20, people=1)]


seats = statement(
    "seats",
    "`add_room` is refused with `bad_value` unless it has `seats`, a whole number (a JSON integer, not `8.0`, `\"8\"` "
    "or `true`) of at least 1.",
)


@seats.case()
def refuses_bad_seats(run):
    bad = [0, -1, 1.5, 8.0, "8", True, None, [8]]
    commands = [add("blue", value) for value in bad] + [{"do": "add_room", "room": "blue"}]
    assert run(commands) == [refused("bad_value")] * len(commands)
    assert run([add("blue", 1)]) == [OK]


people = statement(
    "people",
    "`book` and `book_series` take `people`, a whole number (a JSON integer, so not `true`) of at least 1; without the field it is 1. "
    "Any other value, also `null`, is refused with `bad_value`.",
)


@people.case()
def refuses_bad_people(run):
    bad = [0, -1, 1.5, 2.0, "2", True, None, [2]]
    answers = run([BLUE] + [{**book(0, 10), "people": value} for value in bad])
    assert answers[1:] == [refused("bad_value")] * len(bad)


too_small = statement(
    "too_small",
    "A `book` with more `people` than the room has seats, or a `move` of a booking with more people than the new room has "
    "seats, is refused with `too_small`, and so is a `book_series` with more `people` than the room has seats; as many people as seats fit. "
    "The limit holds for each booking by itself.",
)


@too_small.case()
def refuses_more_people_than_seats(run):
    answers = run([add("blue", 2), {**book(0, 10), "people": 3}, {**book(0, 10), "people": 2}, {**book(10, 20), "people": 2}])
    assert answers[1:] == [refused("too_small"), {"ok": True, "booking": 1}, {"ok": True, "booking": 2}]


@too_small.case()
def refuses_a_move_to_a_room_with_too_few_seats(run):
    rooms = [add("blue", 3), add("red", 2), add("green", 3)]
    answers = run(rooms + [{**book(0, 10), "people": 3}, move(1, 0, 10, "red"), move(1, 0, 10, "green")])
    assert answers[-2:] == [refused("too_small"), OK]


moving = statement(
    "move",
    "`move` with `booking`, `room`, `start` and `end` gives the booking of that number that room (the same or another) and "
    "that time, freeing its old place. It keeps its number, person and people, and the answer has no further fields. All "
    "rules of `book` for room and time hold for the new place (`book_times`, `unknown_room`, `too_small`, `within_hours`, "
    "`no_overlap`, `blocks_kept`), and so does `quota_kept`. A number that no booking has, or one that was cancelled, is refused with `unknown_booking`. A move uses "
    "up no booking number.",
)


@moving.case()
def moves_to_another_room_and_time(run):
    start = [BLUE, RED, {**book(0, 10, person="bob"), "people": 4}]
    answers = run(start + [move(1, 600, 660, "red"), LIST, {**LIST, "room": "red"}, book(0, 10)])
    assert answers[3:] == [
        OK,
        {"ok": True, "bookings": []},
        {"ok": True, "bookings": [entry(1, 600, 660, "bob", 4)]},
        {"ok": True, "booking": 2},
    ]


@moving.case()
def refuses_a_missing_or_cancelled_booking_to_move(run):
    answers = run([BLUE, move(1, 0, 10), book(0, 10), move(2, 20, 30), cancel(1), move(1, 20, 30)])
    assert [answers[i] for i in (1, 3, 5)] == [refused("unknown_booking")] * 3


room_list = statement("rooms", "`rooms` answers with `rooms`, one `{room, seats}` for each room that was added and not removed since.")


@room_list.case()
def lists_all_rooms(run):
    assert run([ROOMS, add("blue", 8), add("red", 3), ROOMS])[::3] == [
        {"ok": True, "rooms": []},
        {"ok": True, "rooms": [room("red", 3), room("blue", 8)]},
    ]


sorted_rooms = standing(
    "room_lists_sorted",
    "Every list of rooms in any answer is sorted by seats, the smallest first, and rooms with equally many seats by name "
    "(compared character by character by code point, so `Z` comes before `a`).",
)


@sorted_rooms.case("rooms")
def rooms_are_sorted_by_seats_then_name(run):
    added = [("b", 10), ("a", 10), ("c", 2), ("Z", 10), ("d", 9)]
    answer = run([add(*pair) for pair in added] + [ROOMS])[-1]
    assert answer["rooms"] == [room("c", 2), room("d", 9), room("Z", 10), room("a", 10), room("b", 10)]


for command in ("add_room", "book", "cancel", "move", "bookings", "set_hours", "set_gap", "free", "messages", "book_series", "cancel_series", "set_quota", "waiting", "cancel_waiting", "block", "unblock", "remove_room"):
    sorted_rooms.exempt_command(command, "its answer holds no list of rooms")


def hours(opening, closing):
    return {"do": "set_hours", "open": opening, "close": closing}


set_hours = statement(
    "set_hours",
    "`set_hours` with `open` and `close` sets the opening hours of every day, in minutes from the beginning of the day, "
    "replacing the hours before. At the start they are 0 and 1440. It is refused with `bad_value` unless both are whole "
    "numbers (JSON integers, not `true` or `480.0`), `open` is at least 0, `close` is greater than `open` and `close` "
    "is at most 1440.",
)


@set_hours.case()
def refuses_bad_hours_and_keeps_the_old_ones(run):
    bad = [(-1, 10), (10, 10), (10, 9), (0, 1441), (1.5, 10), (0, 10.0), ("0", 10), (False, 10), (0, True), (None, 10), (0, None)]
    commands = [hours(*pair) for pair in bad] + [{"do": "set_hours", "open": 0}, {"do": "set_hours", "close": 10}]
    answers = run([BLUE, hours(100, 200), *commands, book(100, 200)])
    assert answers[2:-1] == [refused("bad_value")] * len(commands)
    assert answers[-1]["ok"]


@set_hours.case()
def takes_the_widest_hours_and_replaces_them(run):
    answers = run([BLUE, hours(480, 481), hours(0, 1440), book(0, 1440)])
    assert answers[1:] == [OK, OK, {"ok": True, "booking": 1}]


@set_hours.case()
def keeps_existing_bookings(run):
    answers = run([BLUE, book(0, 60), hours(480, 1080), LIST, book(0, 60)])
    assert answers[-2:] == [{"ok": True, "bookings": [entry(1, 0, 60)]}, refused("outside_hours")]


within = standing(
    "within_hours",
    "No command puts a booking to a time outside the opening hours; it is refused with `outside_hours`. A time from "
    "`start` to `end` is inside when, with d the day of `start` (`start` divided by 1440, rounded down), `start` is at "
    "least d*1440 + open and `end` is at most d*1440 + close, using the hours in force at that command. So it lies "
    "within one day; ending at (d+1)*1440 is still within day d. Bookings that exist stay when the hours change.",
)


@within.case("book")
def book_stays_within_the_hours_of_one_day(run):
    day = 2 * 1440
    inside = [(480, 500), (1000, 1080), (day + 480, day + 1080)]
    outside = [(479, 500), (1000, 1081), (0, 10), (day + 479, day + 500), (day + 1000, day + 1081), (1000, 1440 + 500)]
    answers = run([BLUE, hours(480, 1080)] + [book(*span) for span in outside + inside])
    assert answers[2:2 + len(outside)] == [refused("outside_hours")] * len(outside)
    assert all(a["ok"] for a in answers[2 + len(outside):])


@within.case("book")
def a_booking_may_end_with_its_day_but_not_pass_it(run):
    answers = run([BLUE, book(1400, 1441), book(1400, 1440), book(1440, 2880), book(2880, 5761)])
    assert [a.get("error") for a in answers[1:]] == ["outside_hours", None, None, "outside_hours"]


@within.case("set_hours")
def new_hours_move_no_booking(run):
    assert run([BLUE, book(0, 60), hours(480, 1080), LIST])[-1]["bookings"] == [entry(1, 0, 60)]


@within.case("move")
def a_move_stays_within_the_hours(run):
    answers = run([BLUE, book(0, 60), hours(480, 1080), move(1, 0, 60), move(1, 1050, 1081), move(1, 1020, 1080)])
    assert answers[3:] == [refused("outside_hours"), refused("outside_hours"), OK]


@within.case("book_series")
def a_series_stays_within_the_hours(run):
    answers = run([BLUE, hours(480, 1080), series(479, 500), series(1000, 1081), series(480, 1080)])
    assert [a.get("error") for a in answers[2:]] == ["outside_hours", "outside_hours", None]


within.exempt_command("remove_room", "it only removes bookings; those it lets waiting requests make go through `book`")
within.exempt_command("block", "it gives no booking a time, it only cancels")
within.exempt_command("unblock", "it only books waiting requests, through `book`")
within.exempt_command("set_quota", "it gives no booking a time")
within.exempt_command("cancel_series", "it only removes bookings")
within.exempt_command("set_gap", "it gives no booking a time")
within.exempt_command("add_room", "it gives no booking a time")
within.exempt_command("cancel", "it only removes a booking")
within.exempt_command("bookings", "it only reads")
within.exempt_command("rooms", "it only reads")
within.exempt_command("free", "it only reads")
within.exempt_command("messages", "it only reads")
within.exempt_command("waiting", "it only reads")
within.exempt_command("cancel_waiting", "it only ends a waiting request")


set_gap = statement(
    "set_gap",
    "`set_gap` with `room` and `minutes` sets the gap of that room, the minutes to keep free between its bookings (for "
    "cleaning), replacing the gap before; the answer has no further fields. Every room starts with a gap of 0, and each "
    "room has its own. It is refused with `bad_value` unless `minutes` is a whole number (a JSON integer, not `true` or "
    "`15.0`) of at least 0; there is no upper limit.",
)


@set_gap.case()
def refuses_bad_minutes_and_keeps_the_old_gap(run):
    bad = [-1, 1.5, 15.0, "15", True, False, None, [15]]
    commands = [gap(value) for value in bad] + [{"do": "set_gap", "room": "blue"}]
    answers = run([BLUE, gap(10), *commands, book(0, 10), book(19, 30), book(20, 30)])
    assert answers[2:-3] == [refused("bad_value")] * len(commands)
    assert answers[-2] == refused("taken")
    assert answers[-1]["ok"]


@set_gap.case()
def replaces_the_gap_of_one_room_only(run):
    answers = run([BLUE, RED, gap(100000), gap(0), book(0, 10), book(10, 20), gap(30), book(0, 10, "red"), book(10, 20, "red")])
    assert all(a["ok"] for a in answers)


gap_kept = standing(
    "gap_kept",
    "No command puts a booking closer to another booking of its room than the room's gap: a `book`, a booking of a `book_series` or a `move` to the time "
    "from `start` to `end` is refused with `taken` (a `book` with `wait` becomes a waiting request instead) if for some other booking of that room, from s to e, neither "
    "`start` is at least e + gap nor s is at least `end` + gap, using the gap in force at that command. The gap counts "
    "in minutes from the beginning of day 0, so also across midnight; none is needed before or after the opening hours. "
    "The old time of a moved booking is no obstacle. Bookings that exist stay when the gap changes.",
)


@gap_kept.case("book")
def book_keeps_the_gap_before_and_after(run):
    answers = run([BLUE, gap(15), book(100, 200), book(50, 86), book(214, 300), book(200, 300), book(50, 85), book(215, 300)])
    assert [a.get("error") for a in answers[3:]] == ["taken", "taken", "taken", None, None]


@gap_kept.case("book")
def the_gap_counts_across_midnight_but_not_against_the_hours(run):
    answers = run([BLUE, gap(15), book(1430, 1440), book(1454, 1500), book(1455, 1500), hours(480, 1080), book(1920, 1930)])
    assert [a.get("error") for a in answers[3:]] == ["taken", None, None, None]


@gap_kept.case("move")
def move_keeps_the_gap_of_the_new_room(run):
    start = [BLUE, RED, gap(15, "red"), book(0, 10), book(100, 200, "red")]
    answers = run(start + [move(1, 86, 99, "red"), move(1, 214, 220, "red"), move(1, 215, 220, "red"), move(1, 216, 221, "red")])
    assert answers[-4:] == [refused("taken"), refused("taken"), OK, OK]


@gap_kept.case("set_gap")
def existing_bookings_stay_under_a_new_gap(run):
    answers = run([BLUE, book(0, 10), book(10, 20), gap(60), LIST, move(2, 10, 20), cancel(1), move(2, 11, 21)])
    assert answers[4]["bookings"] == [entry(1, 0, 10), entry(2, 10, 20)]
    assert answers[5] == refused("taken")
    assert answers[-1] == OK


@gap_kept.case("book_series")
def a_series_keeps_the_gap_also_among_its_own_bookings(run):
    day = 1440
    answers = run([BLUE, gap(15), book(day + 100, day + 200), series(214, 300), series(215, 300), gap(day), series(5000, 5100, times=2)])
    assert [a.get("error") for a in answers[3:]] == ["taken", None, None, "taken"]


gap_kept.exempt_command("remove_room", "it only removes bookings; those it lets waiting requests make go through `book`")
gap_kept.exempt_command("block", "it gives no booking a time, it only cancels")
gap_kept.exempt_command("unblock", "it only books waiting requests, through `book`")
gap_kept.exempt_command("set_quota", "it gives no booking a time")
gap_kept.exempt_command("cancel_series", "it only removes bookings")
gap_kept.exempt_command("add_room", "it gives no booking a time")
gap_kept.exempt_command("cancel", "it only removes a booking")
gap_kept.exempt_command("bookings", "it only reads")
gap_kept.exempt_command("rooms", "it only reads")
gap_kept.exempt_command("free", "it only reads")
gap_kept.exempt_command("messages", "it only reads")
gap_kept.exempt_command("waiting", "it only reads")
gap_kept.exempt_command("cancel_waiting", "it only ends a waiting request")
gap_kept.exempt_command("set_hours", "it gives no booking a time")


free_times = statement(
    "free",
    "`free` with `room` and `day` answers with `free`, a list of `{start, end}`: the longest stretches of time of that day "
    "in which the room would accept any booking, earliest first, as `free_is_bookable` says. `start` and `end` are minutes "
    "counted from the beginning of day 0, as in `book`, not from the beginning of the day. A stretch of no minutes is not "
    "listed, so a fully taken day answers with an empty list. Seats and persons do not matter. It is refused with "
    "`bad_value` unless `day` is a whole number (a JSON integer, not `true` or `1.0`) of at least 0.",
)


@free_times.case()
def refuses_bad_days(run):
    bad = [-1, 1.5, 0.0, "0", True, False, None, [0]]
    commands = [free(value) for value in bad] + [{"do": "free", "room": "blue"}]
    assert run([BLUE, *commands])[1:] == [refused("bad_value")] * len(commands)


@free_times.case()
def counts_minutes_from_day_zero(run):
    answers = run([BLUE, hours(480, 1080), book(3360, 3420), free(2), free(3)])
    assert answers[-2:] == [stretches((3420, 3960)), stretches((4800, 5400))]


@free_times.case()
def leaves_out_empty_stretches(run):
    answers = run([BLUE, hours(480, 600), book(480, 540), book(540, 600), free(0)])
    assert answers[-1] == stretches()


bookable = standing(
    "free_is_bookable",
    "After any command, `free` shows exactly the time that can be booked: a `book` of that room with no more people than "
    "seats and without `wait`, by a person whose quota allows it (`quota_kept`), from `start` to `end` within day d, is accepted if and only if one stretch of `free` for day d holds all of it "
    "(its start <= `start` and `end` <= its end). So every rule about when a booking is possible counts, also those added "
    "later; rules about people or persons, such as quotas, do not. These rules are `within_hours`, `no_overlap`, `gap_kept` and `blocks_kept`. Design: `free` and "
    "the checks of `book`, `book_series` and `move` take the rules from the same methods of `Schedule`, so a new rule goes there.",
)


@bookable.case("free", "book")
def each_stretch_can_be_booked_and_not_a_minute_more(run):
    setup = [BLUE, hours(480, 1080), gap(15), book(500, 560), book(600, 660), book(1000, 1070)]
    found = [(480, 485), (575, 585), (675, 985)]
    assert run(setup + [free(0)])[-1] == stretches(*found)
    for start, end in found:
        before = "outside_hours" if start == 480 else "taken"
        answers = run(setup + [book(start - 1, end), book(start, end + 1), book(start, end), free(0)])
        assert answers[-4:-1] == [refused(before), refused("taken"), {"ok": True, "booking": 4}]
        assert answers[-1] == stretches(*[span for span in found if span != (start, end)])


@bookable.case("add_room")
def a_new_room_is_free_all_open_time(run):
    answers = run([BLUE, free(0), hours(480, 1080), RED, free(1, "red")])
    assert [answers[1], answers[4]] == [stretches((0, 1440)), stretches((1920, 2520))]


@bookable.case("set_hours")
def old_bookings_outside_new_hours_still_keep_their_gap(run):
    answers = run([BLUE, book(400, 470), book(1100, 1200), gap(30), hours(480, 1080), free(0), hours(1150, 1180), free(0)])
    assert [answers[5], answers[7]] == [stretches((500, 1070)), stretches()]


@bookable.case("set_gap")
def the_gap_counts_across_midnight(run):
    setup = [BLUE, book(1430, 1440), book(2890, 2900), gap(30)]
    assert run(setup + [free(0), free(1)])[-2:] == [stretches((0, 1400)), stretches((1470, 2860))]
    assert run(setup + [gap(2000), free(1)])[-1] == stretches()


@bookable.case("cancel", "move")
def cancel_and_move_free_the_old_time(run):
    answers = run([BLUE, RED, book(100, 200), book(300, 400), cancel(1), free(0), move(2, 500, 600, "red"), free(0), free(0, "red")])
    assert answers[5] == stretches((0, 300), (400, 1440))
    assert answers[-2:] == [stretches((0, 1440)), stretches((0, 500), (600, 1440))]


@bookable.case("book_series", "cancel_series")
def a_series_takes_time_and_cancelling_it_frees_it(run):
    answers = run([BLUE, series(100, 200), free(0), free(1), cancel_series(1), free(0), free(1)])
    assert answers[2:4] == [stretches((0, 100), (200, 1440)), stretches((1440, 1540), (1640, 2880))]
    assert answers[-2:] == [stretches((0, 1440)), stretches((1440, 2880))]


@bookable.case("set_quota")
def a_quota_takes_no_free_time(run):
    quota = {"do": "set_quota", "person": "ann", "minutes": 0}
    assert run([BLUE, quota, free(0)])[-1] == stretches((0, 1440))


@bookable.case("remove_room")
def a_room_added_again_is_free_all_open_time(run):
    remove = {"do": "remove_room", "room": "blue"}
    block = {"do": "block", "room": "blue", "start": 600, "end": 720}
    answers = run([BLUE, gap(15), book(100, 200), block, remove, BLUE, free(0), book(100, 200), book(600, 720)])
    assert answers[6] == stretches((0, 1440))
    assert [a["ok"] for a in answers[7:]] == [True, True]


@bookable.case("block", "unblock")
def a_block_takes_exactly_its_time_and_unblock_frees_it(run):
    block = {"do": "block", "room": "blue", "start": 600, "end": 720}
    setup = [BLUE, gap(15), block]
    answers = run(setup + [free(0), book(599, 600), book(720, 721), book(600, 601), book(719, 720), free(0)])
    assert answers[3] == stretches((0, 600), (720, 1440))
    assert [a.get("error") for a in answers[4:8]] == [None, None, "blocked", "blocked"]
    assert answers[8] == stretches((0, 584), (736, 1440))
    assert run(setup + [{"do": "unblock", "block": 1}, free(0)])[-1] == stretches((0, 1440))


bookable.exempt_command("bookings", "it only reads")
bookable.exempt_command("rooms", "it only reads")
bookable.exempt_command("messages", "it only reads")
bookable.exempt_command("waiting", "it only reads")
bookable.exempt_command("cancel_waiting", "it takes and frees no time")


book_series = statement(
    "book_series",
    "`book_series` with `room`, `start`, `end`, `person`, optionally `people`, and `every` and `times` books the same time "
    "`times` times, `every` days apart: for k = 0, 1, ... `times` - 1 from `start` + k*every*1440 to `end` + k*every*1440, "
    "each with that room, person and people. The bookings are made in this order, each under all rules of `book`, with "
    "the ones before it already booked. If all are accepted it answers with `series`, the number of the series, and "
    "`bookings`, the list of the booking numbers in this order. If one is refused, the whole command is refused with the "
    "error of the first refused one and nothing is booked. It is refused with `bad_value` unless `every` and `times` are "
    "whole numbers (JSON integers, not `true` or `7.0`) of at least 1; neither has a default or an upper limit.",
)


@book_series.case()
def books_the_same_time_every_some_days(run):
    command = {**series(540, 600, every=7, times=3), "people": 2}
    answers = run([BLUE, command, LIST])
    assert answers[1] == booked(1, 1, 2, 3)
    week = 7 * 1440
    assert answers[2]["bookings"] == [entry(k + 1, 540 + k * week, 600 + k * week, people=2) for k in range(3)]


@book_series.case()
def refuses_bad_every_and_times(run):
    bad = [0, -1, 1.5, 2.0, "2", True, None, [2]]
    commands = [series(0, 10, every=value) for value in bad] + [series(0, 10, times=value) for value in bad]
    commands += [{k: v for k, v in series(0, 10).items() if k != name} for name in ("every", "times")]
    assert run([BLUE, *commands])[1:] == [refused("bad_value")] * len(commands)


@book_series.case()
def books_nothing_when_a_later_booking_is_refused(run):
    answers = run([BLUE, book(2880, 2890), series(0, 10, times=3), LIST, series(0, 10)])
    assert answers[2] == refused("taken")
    assert answers[3]["bookings"] == [entry(1, 2880, 2890)]
    assert answers[4] == booked(1, 2, 3)


series_numbers = statement(
    "series_numbers",
    "Series are numbered 1, 2, 3, ... across all rooms together, apart from the booking numbers. A refused `book_series` "
    "uses up no series number, and the number of a cancelled series is never given again.",
)


@series_numbers.case()
def one_count_for_all_series(run):
    answers = run([BLUE, RED, series(0, 10), series(0, 10), cancel_series(1), series(0, 10, room="red"), series(0, 10)])
    assert [answers[i] for i in (2, 5, 6)] == [booked(1, 1, 2), booked(2, 3, 4), booked(3, 5, 6)]


cancel_of_series = statement(
    "cancel_series",
    "`cancel_series` with `series` cancels every booking of that series that still exists and answers with `cancelled`, "
    "how many there were. A booking stays in its series when it is moved, also to another room. Bookings made with `book` "
    "are in no series. A series that does not exist or has no booking left is refused with `unknown_series`, and so is a "
    "`series` that is not a JSON integer (such as `null`, `true` or `1.0`) or is missing.",
)


@cancel_of_series.case()
def cancels_what_is_left_also_after_moves(run):
    start = [BLUE, RED, book(600, 610), series(0, 10, times=3), series(20, 30)]
    answers = run(start + [cancel(2), move(3, 100, 110, "red"), cancel_series(1), LIST, {**LIST, "room": "red"}])
    assert answers[-3] == {"ok": True, "cancelled": 2}
    assert [b["booking"] for b in answers[-2]["bookings"]] == [5, 1, 6]
    assert answers[-1]["bookings"] == []


@cancel_of_series.case()
def refuses_a_series_that_is_not_there(run):
    bad = [0, 2, None, True, 1.0, "1", [1]]
    commands = [cancel_series(value) for value in bad] + [{"do": "cancel_series"}]
    answers = run([BLUE, book(600, 610), series(0, 10), *commands, cancel(2), cancel(3), cancel_series(1)])
    assert answers[3:3 + len(commands)] == [refused("unknown_series")] * len(commands)
    assert answers[-1] == refused("unknown_series")


removing = statement(
    "remove_room",
    "`remove_room` with `room` removes that room; the answer has no further fields. All its bookings are cancelled as by "
    "`cancel` (each person gets `cancelled`, and they no longer count for quotas), and its waiting requests and blocks "
    "end, so that their numbers are refused with `unknown_waiting` and `unknown_block`. Other rooms keep everything, "
    "also bookings of the same series; messages already sent stay. The name can then be added again as a new room, which "
    "has only what its `add_room` gives it: no bookings, waiting requests, blocks or gap of the old one. Booking, series, "
    "waiting and block numbers are not given again. Opening hours and quotas are not part of a room and stay.",
)


@removing.case()
def a_new_room_of_that_name_has_nothing_of_the_old_one(run):
    remove = {"do": "remove_room", "room": "blue"}
    old = [add("blue", 2), gap(100), book(0, 10), {**book(0, 10), "wait": True}, {"do": "block", "room": "blue", "start": 50, "end": 60}]
    new = [remove, ROOMS, remove, add("blue", 9), LIST, {"do": "waiting", "room": "blue"}, free(0)]
    after = [{"do": "cancel_waiting", "waiting": 1}, {"do": "unblock", "block": 1}, book(0, 10), book(10, 20), {**book(0, 10), "wait": True}]
    answers = run(old + new + after + [{"do": "block", "room": "blue", "start": 50, "end": 60}])
    assert answers[5:8] == [OK, {"ok": True, "rooms": []}, refused("unknown_room")]
    assert answers[9:12] == [{"ok": True, "bookings": []}, {"ok": True, "waiting": []}, stretches((0, 1440))]
    assert answers[12:14] == [refused("unknown_waiting"), refused("unknown_block")]
    assert answers[14:] == [{"ok": True, "booking": 2}, {"ok": True, "booking": 3}, {"ok": True, "waiting": 2}, {"ok": True, "block": 2}]


@removing.case()
def other_rooms_keep_everything(run):
    setup = [BLUE, RED, series(0, 10), move(2, 100, 110, "red"), gap(30, "red"), {**book(100, 110, "red"), "wait": True}]
    setup += [{"do": "block", "room": "red", "start": 500, "end": 600}, {"do": "remove_room", "room": "blue"}]
    answers = run(setup + [{**LIST, "room": "red"}, {"do": "waiting", "room": "red"}, free(0, "red"), cancel_series(1)])
    assert answers[-4]["bookings"] == [entry(2, 100, 110)]
    assert [w["waiting"] for w in answers[-3]["waiting"]] == [1]
    assert answers[-2] == stretches((0, 70), (140, 500), (600, 1440))
    assert answers[-1] == {"ok": True, "cancelled": 1}
