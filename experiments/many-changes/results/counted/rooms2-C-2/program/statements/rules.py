"""Rules for every command, also those added later."""

from kit import standing

ADD = {"do": "add_room", "room": "blue", "seats": 8}
BOOK = {"do": "book", "room": "blue", "start": 540, "end": 600, "person": "ann"}
CANCEL = {"do": "cancel", "booking": 1}
LIST = {"do": "bookings", "room": "blue"}
HOURS = {"do": "set_hours", "open": 480, "close": 1080}
OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


shape = standing(
    "answer-shape", "An accepted command answers `{\"ok\": true}` plus exactly the fields its requirement names. A "
    "refused command answers exactly `{\"ok\": false, \"error\": \"<code>\"}` and changes nothing.")


@shape.case("add_room", "book", "cancel", "bookings")
def answers_have_exactly_these_fields(run):
    assert run([ADD, BOOK, LIST, CANCEL, CANCEL]) == [
        OK, {"ok": True, "booking": 1, "minutes": 60},
        {"ok": True, "bookings": [{"booking": 1, "start": 540, "end": 600, "person": "ann", "people": 1}]},
        OK, refused("unknown_booking")]


unknown = standing("unknown-command", "Any `do` that names no command is refused with `unknown_command`.")


@unknown.case()
def other_names_are_unknown(run):
    assert run([{"do": "fly"}, {"do": ""}, {"do": 3}, {"do": ["book"]}]) == [refused("unknown_command")] * 4


for name in ("add_room", "book", "cancel", "bookings", "rooms", "set_hours"):
    unknown.exempt_command(name, "it is a known command")


order = standing(
    "error-order", "When several errors apply to one command, it answers with the one that comes first in this order: "
    "`unknown_command`, `bad_value`, `unknown_room`, `unknown_booking`, `unknown_series`, `unknown_waiting`, `unknown_block`, `exists`, `past`, `too_small`, `outside_hours`, `blocked`, `over_quota`, `taken`, `nothing_free`. A later requirement says "
    "where a new error stands in this order.")


@order.case("book")
def book_bad_value_then_unknown_room(run):
    assert run([BOOK | {"end": 540}, BOOK]) == [refused("bad_value"), refused("unknown_room")]


@order.case("book")
def book_bad_value_before_taken(run):
    assert run([ADD, BOOK, BOOK | {"start": -1}])[-1] == refused("bad_value")


@order.case("add_room")
def add_room_bad_name_before_anything(run):
    assert run([ADD, {"do": "add_room", "room": "  "}])[-1] == refused("bad_value")


@order.case("bookings")
def bookings_bad_first_before_unknown_room(run):
    assert run([LIST | {"first": 0}]) == [refused("bad_value")]


@order.case("add_room")
def add_room_bad_seats_before_exists(run):
    assert run([ADD, ADD | {"seats": 0}])[-1] == refused("bad_value")


@order.case("book")
def book_bad_people_then_unknown_room(run):
    assert run([BOOK | {"people": 0}]) == [refused("bad_value")]


@order.case("book")
def book_too_small_between_unknown_room_and_taken(run):
    many = BOOK | {"people": 9}
    assert run([many, ADD, BOOK, many, many | {"end": 540}]) == [
        refused("unknown_room"), OK, {"ok": True, "booking": 1, "minutes": 60}, refused("too_small"), refused("bad_value")]


@order.case("book", "set_hours")
def book_outside_hours_between_too_small_and_taken(run):
    early = BOOK | {"start": 420}
    assert run([ADD, BOOK, HOURS | {"open": 600}, early | {"people": 9}, early, BOOK])[3:] == [
        refused("too_small"), refused("outside_hours"), refused("outside_hours")]


order.exempt_command("rooms", "only one error, bad_value for `first`, can apply to it")


names = standing(
    "new-room-names", "Whenever a command makes a room, blanks (all white space) around the given name are dropped, "
    "and a name that is then empty or longer than 12 characters is refused with `bad_value`. The room is kept under "
    "the trimmed name. Names given to refer to a room that should exist are taken exactly as given, not trimmed.")


@names.case("add_room")
def new_names_are_trimmed_and_limited(run):
    def add(name):
        return {"do": "add_room", "room": name, "seats": 8}

    assert run([add(" \tblue  "), ADD, add(""), add("   "), add("a" * 13), add(" " + "a" * 12 + " "),
                add("a" * 12)]) == [OK, refused("exists"), refused("bad_value"), refused("bad_value"),
                                    refused("bad_value"), OK, refused("exists")]


@names.case("book", "bookings")
def references_are_not_trimmed(run):
    assert run([ADD, BOOK | {"room": " blue"}, LIST | {"room": "blue "}])[1:] == [refused("unknown_room")] * 2


names.exempt_command("cancel", "it neither makes nor names a room")
names.exempt_command("rooms", "it neither makes nor names a room")


taken_names = standing("room-names-unique", "A command that would give a room a name already in use is refused with `exists`.")


@taken_names.case("add_room")
def second_room_of_a_name_is_refused(run):
    assert run([ADD, ADD]) == [OK, refused("exists")]


for name in ("book", "cancel", "bookings"):
    taken_names.exempt_command(name, "it gives no room a name")
taken_names.exempt_command("rooms", "it gives no room a name")


rooms = standing("unknown-room", "A command that refers to a room that does not exist is refused with `unknown_room`.")


@rooms.case("book", "bookings")
def missing_room_is_refused(run):
    assert run([BOOK, LIST]) == [refused("unknown_room")] * 2


rooms.exempt_command("add_room", "it makes the room it names")
rooms.exempt_command("cancel", "it names no room")
rooms.exempt_command("rooms", "it refers to no particular room")


numbers = standing(
    "unknown-booking", "A command that refers to a booking that does not exist or was cancelled is refused with "
    "`unknown_booking`.")


@numbers.case("cancel")
def missing_or_cancelled_booking_is_refused(run):
    assert run([CANCEL, ADD, BOOK, CANCEL, CANCEL])[::4] == [refused("unknown_booking")] * 2


for name in ("add_room", "book", "bookings"):
    numbers.exempt_command(name, "it refers to no booking")
numbers.exempt_command("rooms", "it refers to no booking")


times = standing(
    "times", "Times are whole minutes counted from the beginning of day 0; a day has 1440 minutes, and times go on "
    "past the first day. A time must be a JSON integer (not text, not a number with a fraction or exponent such as "
    "540.0), a `start` at least 0 and an `end` greater than its `start`; otherwise `bad_value`.")


@times.case("book")
def bad_times_are_refused(run):
    bad = [{"start": -1}, {"end": 540}, {"end": 500}, {"start": 540.5}, {"start": 540.0}, {"end": "600"},
           {"start": None}]
    assert run([ADD] + [BOOK | change for change in bad])[1:] == [refused("bad_value")] * len(bad)


@times.case("book")
def times_start_at_zero_and_pass_midnight(run):
    assert run([ADD, BOOK | {"start": 0, "end": 1}, BOOK | {"start": 2880, "end": 2940}])[1:] == [
        {"ok": True, "booking": 1, "minutes": 1}, {"ok": True, "booking": 2, "minutes": 61}]


for name in ("add_room", "cancel", "bookings"):
    times.exempt_command(name, "it is given no time")
times.exempt_command("rooms", "it is given no time")


overlap = standing(
    "no-overlap", "Two bookings in one room may touch (one ends at the minute the other starts) but never overlap; a "
    "command that would make them overlap is refused with `taken`. The same holds for bookings of two different rooms that are in each other's way (see `rooms-in-each-others-way`); bookings of other rooms do not matter. Touching is allowed only while the room's gap is 0 (see `room-gap`). A `book` with `\"wait\": true` is not refused but becomes a waiting request (see `waiting-request`).")


@overlap.case("book")
def touching_is_allowed_overlapping_is_not(run):
    def at(start, end):
        return BOOK | {"start": start, "end": end}

    answers = run([ADD, BOOK, at(480, 540), at(600, 660), at(539, 541), at(599, 601), at(550, 560), at(0, 1440),
                   BOOK, {"do": "add_room", "room": "red", "seats": 8}, BOOK | {"room": "red"}])
    assert [a["ok"] for a in answers[2:4]] == [True, True]
    assert answers[4:9] == [refused("taken")] * 5
    assert answers[10]["ok"]


overlap.exempt_command("add_room", "a new room has no bookings")
overlap.exempt_command("cancel", "it only removes a booking")
overlap.exempt_command("bookings", "it only reads")
overlap.exempt_command("rooms", "it only reads")


first = standing(
    "first", "Every command that only reads and whose answer has a list can carry `first`, a JSON integer of at least "
    "1, otherwise `bad_value` (also for null, text or 1.0): the list in the answer then holds only its first so many "
    "entries, in the list's usual order, and all else stays the same. Without `first` the list is whole. Other "
    "commands ignore the field, except `swap`, for which it names a booking (see `swap`). In the code, naming the command in `LIST_FIELDS` does this.")


@first.case("bookings")
def first_shortens_the_list(run):
    early = BOOK | {"start": 0, "end": 60}
    answers = run([ADD, BOOK, early, LIST, LIST | {"first": 1}, LIST | {"first": 9}])
    assert answers[4] == {"ok": True, "bookings": answers[3]["bookings"][:1]}
    assert answers[4]["bookings"][0]["booking"] == 2
    assert answers[5] == answers[3]


@first.case("rooms")
def first_shortens_the_room_list(run):
    add = [ADD, ADD | {"room": "red", "seats": 12}]
    answers = run(add + [{"do": "rooms", "first": 1}, {"do": "rooms", "first": 0}])
    assert answers[2:] == [{"ok": True, "rooms": [{"room": "red", "seats": 12}]}, refused("bad_value")]


@first.case("bookings")
def first_must_be_a_whole_number_from_one(run):
    bad = [0, -1, 1.5, 1.0, "1", None]
    assert run([ADD] + [LIST | {"first": value} for value in bad])[1:] == [refused("bad_value")] * len(bad)


for name in ("add_room", "book", "cancel"):
    first.exempt_command(name, "it changes something, so it does not only read")


highest = standing(
    "numbered-lists-highest-first", "A list of things that have a number begins with the highest number, unless the "
    "requirement of that list names another order.")

highest.exempt_command("rooms", "rooms have names, not numbers")
highest.exempt_command("add_room", "its answer has no list")
highest.exempt_command("book", "its answer has no list")
highest.exempt_command("cancel", "its answer has no list")
highest.exempt_command("bookings", "its requirement names another order: by `start`")


@shape.case("add_room", "rooms")
def rooms_answer_has_exactly_these_fields(run):
    assert run([ADD, {"do": "rooms"}]) == [OK, {"ok": True, "rooms": [{"room": "blue", "seats": 8}]}]


seats = standing(
    "seats", "A room has seats. Whenever a command is given a number of seats for a room, it must be a whole number "
    "(JSON integer) of at least 1, otherwise `bad_value`.")


@seats.case("add_room")
def bad_seats_are_refused(run):
    bad = [0, -1, 1.5, 8.0, "8", None]
    answers = run([ADD | {"seats": value} for value in bad] + [ADD | {"seats": 1}])
    assert answers == [refused("bad_value")] * len(bad) + [OK]


for name in ("book", "cancel", "bookings", "rooms"):
    seats.exempt_command(name, "it is given no number of seats")


fit = standing(
    "people-fit-seats", "No booking has more people than its room has seats; as many as the seats are allowed. A "
    "command that would make it otherwise is refused with `too_small`.")


@fit.case("book")
def more_people_than_seats_are_refused(run):
    assert run([ADD, BOOK | {"people": 9}, BOOK | {"people": 8}])[1:] == [
        refused("too_small"), {"ok": True, "booking": 1, "minutes": 60}]


fit.exempt_command("add_room", "a new room has no bookings")
fit.exempt_command("cancel", "it only removes a booking")
fit.exempt_command("bookings", "it only reads")
fit.exempt_command("rooms", "it only reads")


sizes = standing(
    "room-list-order", "Every list of rooms in any answer is sorted by seats, the room with the most seats first, and rooms with "
    "equally many seats by name (by the code points of the name, so capitals come first). `first` cuts the list "
    "after sorting. In the code, `Store.sorted_rooms` gives this order.")


@sizes.case("rooms")
def rooms_are_sorted_by_seats_then_name(run):
    add = [ADD | {"room": name, "seats": number} for name, number in
           (("a", 10), ("d", 2), ("c", 4), ("b", 4), ("Z", 4))]
    answers = run(add + [{"do": "rooms"}, {"do": "rooms", "first": 2}])
    assert [entry["room"] for entry in answers[-2]["rooms"]] == ["a", "Z", "b", "c", "d"]
    assert [entry["room"] for entry in answers[-1]["rooms"]] == ["a", "Z"]


for name in ("add_room", "book", "cancel", "bookings"):
    sizes.exempt_command(name, "its answer has no list of rooms")

names.exempt_command("set_hours", "it neither makes nor names a room")
taken_names.exempt_command("set_hours", "it gives no room a name")
rooms.exempt_command("set_hours", "it refers to no room")
numbers.exempt_command("set_hours", "it refers to no booking")
times.exempt_command("set_hours", "it is given no time of a booking; `open` and `close` are ruled by `set-hours`")
overlap.exempt_command("set_hours", "it changes no booking")
first.exempt_command("set_hours", "it changes something, so it does not only read")
highest.exempt_command("set_hours", "its answer has no list")
seats.exempt_command("set_hours", "it is given no number of seats")
fit.exempt_command("set_hours", "it changes no booking and no seats")
sizes.exempt_command("set_hours", "its answer has no list of rooms")


@shape.case("set_hours")
def set_hours_answer_has_exactly_these_fields(run):
    assert run([HOURS, HOURS | {"close": 0}, HOURS]) == [
        {"ok": True, "before": {"open": 0, "close": 1440}}, refused("bad_value"),
        {"ok": True, "before": {"open": 480, "close": 1080}}]


within = standing(
    "opening-hours", "A booking must lie within one day and within the opening hours: with `day` = `start` // 1440, "
    "`start` is at least `day` * 1440 + `open` and `end` at most `day` * 1440 + `close` (ending exactly at `close`, "
    "also at the end of the day when `close` is 1440, is allowed). The hours are those of `set-hours`, the same for "
    "every day. A command, also one added later, that would put a booking (a new or an existing one) to a time "
    "outside them is refused with `outside_hours`. Bookings that already exist stay as they are when the hours "
    "change. In the code, `check_open` does this.")


@within.case("book", "set_hours")
def bookings_must_lie_within_the_hours(run):
    def at(start, end, day=0):
        return BOOK | {"start": day * 1440 + start, "end": day * 1440 + end}

    answers = run([ADD, HOURS, at(479, 500), at(1000, 1081), at(480, 500), at(1000, 1080), at(479, 500, day=2),
                   at(1000, 1081, day=2), at(480, 1080, day=2)])
    assert answers[2:4] == answers[6:8] == [refused("outside_hours")] * 2
    assert [answers[i]["ok"] for i in (4, 5, 8)] == [True] * 3


@within.case("book")
def bookings_must_lie_within_one_day(run):
    answers = run([ADD, BOOK | {"start": 1400, "end": 1441}, BOOK | {"start": 1400, "end": 3000},
                   BOOK | {"start": 1400, "end": 1440}, BOOK | {"start": 1440, "end": 2880}])
    assert answers[1:3] == [refused("outside_hours")] * 2
    assert [a["ok"] for a in answers[3:]] == [True, True]


@within.case("set_hours", "book", "bookings")
def existing_bookings_stay_when_the_hours_change(run):
    answers = run([ADD, BOOK, LIST, HOURS | {"open": 700}, LIST])
    assert answers[3]["ok"]
    assert answers[4] == answers[2]
    assert len(answers[4]["bookings"]) == 1


within.exempt_command("add_room", "a new room has no bookings")
within.exempt_command("cancel", "it only removes a booking")
within.exempt_command("rooms", "it only reads")


before = standing(
    "set-answers-before", "Every command whose name begins with `set_` answers, when accepted, with `before`: the "
    "value that was valid until then, of what it sets (for `set_hours` `{\"open\": ..., \"close\": ...}`, for `set_gap` the gap of that room as a plain number of "
    "minutes).")


@before.case("set_hours")
def set_hours_answers_the_hours_before(run):
    assert run([HOURS, HOURS | {"open": 0}])[1] == {"ok": True, "before": {"open": 480, "close": 1080}}


for name in ("add_room", "book", "cancel", "bookings", "rooms"):
    before.exempt_command(name, "its name does not begin with `set_`")


days = standing(
    "day-and-week", "Wherever a command takes a `day` or a `week`, it is a whole number (JSON integer) of at least 0, "
    "otherwise `bad_value` (also for null, text or 1.0). The field can be left out: then it is the day, or week, of "
    "the present time (see `now`; at the start it is 0): `now` // 1440 is the present day, and that // 7 the present week. "
    "Day `d` runs from minute `d` * 1440 up to (`d` + 1) * 1440.")

for name in ("add_room", "book", "cancel", "bookings", "rooms", "set_hours"):
    days.exempt_command(name, "it takes no `day` and no `week`")


def moved(room="blue", start=540, end=600, booking=1):
    return {"do": "move", "booking": booking, "room": room, "start": start, "end": end}


@shape.case("move")
def move_answers_minutes_and_a_refused_move_changes_nothing(run):
    bad = [moved(end=540), moved("red"), moved(booking=9), moved("tiny"), moved(start=0, end=2000),
           moved(start=700, end=800)]
    setup = [ADD, ADD | {"room": "tiny", "seats": 1}, BOOK | {"people": 2}, BOOK | {"start": 700, "end": 800}]
    looks = [LIST, LIST | {"room": "tiny"}]
    answers = run(setup + looks + bad + looks + [BOOK | {"start": 900, "end": 960}, moved(start=600, end=660)])
    assert not any(a["ok"] for a in answers[6:12])
    assert all(set(a) == {"ok", "error"} for a in answers[6:12])
    assert answers[12:14] == answers[4:6]
    assert answers[14]["booking"] == 3
    assert answers[15] == {"ok": True, "minutes": 220}


@order.case("move")
def move_errors_come_in_order(run):
    setup = [ADD, ADD | {"room": "tiny", "seats": 1}, BOOK | {"people": 2},
             BOOK | {"room": "tiny", "start": 700, "end": 800}, {"do": "set_hours", "open": 500, "close": 1080}]
    answers = run(setup + [
        moved("red", 540, 540, booking=9), moved("red", booking=9), moved("tiny", 0, 60, booking=9),
        moved("tiny", 0, 60), moved("tiny", 0, 800, booking=2), moved("tiny", 700, 800)])
    assert answers[5:] == [refused(code) for code in (
        "bad_value", "unknown_room", "unknown_booking", "too_small", "outside_hours", "too_small")]


@order.case("move")
def move_outside_hours_before_taken(run):
    answers = run([ADD, BOOK, BOOK | {"start": 700, "end": 800}, HOURS | {"open": 600}, moved(start=550, end=750),
                   moved(start=650, end=750)])
    assert answers[4:] == [refused("outside_hours"), refused("taken")]


@names.case("move")
def move_does_not_trim_the_room(run):
    assert run([ADD, BOOK, moved(" blue")])[-1] == refused("unknown_room")


@rooms.case("move")
def move_to_a_missing_room_is_refused(run):
    assert run([ADD, BOOK, moved("red")])[-1] == refused("unknown_room")


@numbers.case("move")
def missing_or_cancelled_booking_cannot_move(run):
    answers = run([ADD, moved(), BOOK, CANCEL, moved()])
    assert answers[1] == answers[4] == refused("unknown_booking")


@times.case("move")
def move_refuses_bad_times(run):
    bad = [moved(start=-1), moved(end=540), moved(start=540.0), moved(end="600"), moved(start=None)]
    assert run([ADD, BOOK] + bad)[2:] == [refused("bad_value")] * len(bad)


@overlap.case("move")
def move_may_touch_but_not_overlap(run):
    answers = run([ADD, BOOK, BOOK | {"start": 700, "end": 800}, moved(start=650, end=701),
                   moved(start=640, end=700)])
    assert answers[3] == refused("taken")
    assert answers[4]["ok"]


@fit.case("move")
def move_to_a_room_too_small_is_refused(run):
    answers = run([ADD, ADD | {"room": "red", "seats": 3}, ADD | {"room": "tiny", "seats": 2},
                   BOOK | {"people": 3}, moved("tiny"), moved("red")])
    assert answers[4] == refused("too_small")
    assert answers[5]["ok"]


@within.case("move", "set_hours")
def move_must_lie_within_the_hours_and_one_day(run):
    answers = run([ADD, BOOK, HOURS, moved(start=479, end=500), moved(start=1000, end=1081),
                   moved(start=1440 + 480, end=1440 + 1080), HOURS | {"open": 0, "close": 1440},
                   moved(start=1400, end=1441)])
    assert answers[3:5] == [refused("outside_hours")] * 2
    assert answers[5]["ok"]
    assert answers[7] == refused("outside_hours")


minutes = standing(
    "booked-minutes", "Every command that gives bookings a place and time (new or existing bookings; one booking or "
    "several) answers, when accepted, with `minutes` in addition to its other fields. Take the persons (the `person` "
    "names, compared exactly) of the bookings it has placed (not those made from waiting requests, see `waiting-tried`), each person once, also when several of these bookings are "
    "theirs. `minutes` is the sum of `end` - `start` over all bookings that exist after the command's own changes, before "
    "the waiting requests are tried, and belong to one of these persons, in all rooms and at all times, also those the command did not touch; cancelled bookings do not "
    "count, and `people` does not multiply anything. It is one number for all these persons together. In the code, "
    "`place` in commands.py does this. A `book` that becomes a waiting request places no booking and "
    "answers no `minutes`.")


@minutes.case("book", "move")
def minutes_are_those_of_the_person_over_all_rooms_and_times(run):
    answers = run([ADD, ADD | {"room": "red"}, BOOK | {"people": 4}, BOOK | {"room": "red", "start": 2000, "end": 2030},
                   BOOK | {"person": "bob", "start": 0, "end": 10}, moved("red", 600, 700),
                   {"do": "cancel", "booking": 2}, BOOK | {"start": 800, "end": 805},
                   BOOK | {"person": "Ann", "start": 900, "end": 907}])
    assert [answers[i]["minutes"] for i in (2, 3, 4, 5, 7, 8)] == [60, 90, 10, 130, 105, 7]


minutes.exempt_command("add_room", "it places no booking")
minutes.exempt_command("cancel", "it only removes a booking")
minutes.exempt_command("bookings", "it only reads")
minutes.exempt_command("rooms", "it only reads")
minutes.exempt_command("set_hours", "it changes no booking")

unknown.exempt_command("move", "it is a known command")
taken_names.exempt_command("move", "it gives no room a name")
first.exempt_command("move", "it changes something, so it does not only read")
highest.exempt_command("move", "its answer has no list")
seats.exempt_command("move", "it is given no number of seats")
sizes.exempt_command("move", "its answer has no list of rooms")
before.exempt_command("move", "its name does not begin with `set_`")
days.exempt_command("move", "it takes no `day` and no `week`")


def gap(minutes, room="blue"):
    return {"do": "set_gap", "room": room, "minutes": minutes}


def at(start, end):
    return BOOK | {"start": start, "end": end}


spaced = standing(
    "room-gap", "Between two bookings of one room at least the room's gap (see `set-gap`) must lie free: a booking from "
    "`start` to `end` and another one of the room from `s` to `e` need `start` >= `e` + gap or `s` >= `end` + "
    "gap, so exactly the gap is allowed, also across midnight. Between bookings of two different rooms that are "
    "in each other's way (see `rooms-in-each-others-way`), the larger gap of the two rooms is kept in the same "
    "way. A command, also one added later, that would put a booking (a new or an existing one) closer than this "
    "to another one, before or after it, is refused with `taken` (for `book` with `wait` see `waiting-request`). "
    "The booking's own old time is no obstacle. The same gap is kept from blocks, there with `blocked` (see "
    "`blocked-time`). Bookings in rooms that are not in the way do not matter. Bookings that already exist stay "
    "as they are when the gap changes. In the code, `check_free` does this.")


@spaced.case("book", "set_gap")
def new_bookings_keep_the_gap_before_and_after(run):
    answers = run([ADD, at(600, 660), gap(15), at(500, 586), at(674, 700), at(660, 700), at(500, 585), at(675, 700)])
    assert answers[3:6] == [refused("taken")] * 3
    assert [a["ok"] for a in answers[6:]] == [True, True]


@spaced.case("book", "set_gap")
def gap_holds_across_midnight_and_only_in_its_room(run):
    answers = run([ADD, ADD | {"room": "red"}, gap(15), at(1380, 1440), at(1440, 1500),
                   at(1440, 1500) | {"room": "red"}, at(1455, 1500)])
    assert answers[4] == refused("taken")
    assert [a["ok"] for a in answers[5:]] == [True, True]


@spaced.case("move", "set_gap")
def move_keeps_the_gap_except_to_itself(run):
    answers = run([ADD, at(600, 660), at(800, 860), gap(15), moved(start=610, end=670), moved(start=700, end=786),
                   moved(start=874, end=900), moved(start=700, end=785)])
    assert answers[4]["ok"]
    assert answers[5:7] == [refused("taken")] * 2
    assert answers[7]["ok"]


@spaced.case("set_gap", "book", "bookings", "move")
def existing_bookings_stay_when_the_gap_grows(run):
    answers = run([ADD, at(600, 660), at(660, 720), LIST, gap(30), LIST, moved(start=600, end=660)])
    assert answers[4] == {"ok": True, "before": 0}
    assert answers[5] == answers[3]
    assert answers[6] == refused("taken")


spaced.exempt_command("add_room", "a new room has no bookings")
spaced.exempt_command("cancel", "it only removes a booking")
spaced.exempt_command("rooms", "it only reads")
spaced.exempt_command("set_hours", "it changes no booking")


@shape.case("add_room", "set_gap")
def set_gap_answer_has_exactly_these_fields(run):
    assert run([ADD, gap(15), gap(-1), gap(0)])[1:] == [
        {"ok": True, "before": 0}, refused("bad_value"), {"ok": True, "before": 15}]


@order.case("set_gap")
def set_gap_bad_value_before_unknown_room(run):
    assert run([gap(-1), gap(0)]) == [refused("bad_value"), refused("unknown_room")]


@names.case("set_gap")
def set_gap_does_not_trim_the_room(run):
    assert run([ADD, gap(5, " blue")])[-1] == refused("unknown_room")


@rooms.case("set_gap")
def gap_for_a_missing_room_is_refused(run):
    assert run([gap(5)]) == [refused("unknown_room")]


@before.case("set_gap")
def set_gap_answers_the_gap_before(run):
    assert run([ADD, gap(15), gap(0)])[-1] == {"ok": True, "before": 15}


unknown.exempt_command("set_gap", "it is a known command")
taken_names.exempt_command("set_gap", "it gives no room a name")
numbers.exempt_command("set_gap", "it refers to no booking")
times.exempt_command("set_gap", "it is given no time of a booking; `minutes` is ruled by `set-gap`")
overlap.exempt_command("set_gap", "it changes no booking")
first.exempt_command("set_gap", "it changes something, so it does not only read")
highest.exempt_command("set_gap", "its answer has no list")
seats.exempt_command("set_gap", "it is given no number of seats")
fit.exempt_command("set_gap", "it changes no booking and no seats")
sizes.exempt_command("set_gap", "its answer has no list of rooms")
within.exempt_command("set_gap", "it changes no booking")
days.exempt_command("set_gap", "it takes no `day` and no `week`")
minutes.exempt_command("set_gap", "it places no booking; its `minutes` is the gap it is given")


def free(day=0, room="blue"):
    return {"do": "free", "room": room, "day": day}


def stretches(*pairs):
    return {"ok": True, "free": [{"start": start, "end": end} for start, end in pairs]}


follows = standing(
    "free-follows-the-booking-rules", "A stretch that `free` answers is one in which every new booking, from any start "
    "to any later end inside it, would be accepted at that moment, and it cannot be made longer. All rules about when a "
    "booking is possible count, also those added later (now `opening-hours`, which includes lying within one day, "
    "`no-overlap` and `room-gap`, also towards bookings of the days before and after, `blocked-time` and `nothing-in-the-past`). Rules about people (seats, "
    "persons, number of people) do not count. A command, also one added later, that changes when bookings are "
    "possible changes the answer of `free` accordingly. In the code, `check_when` holds these rules.")


@follows.case("free", "set_hours")
def only_the_opening_hours_of_the_day_are_free(run):
    assert run([ADD, HOURS, free(), free(1)])[2:] == [stretches((480, 1080)), stretches((1920, 2520))]


@follows.case("free", "book", "set_hours")
def the_example_stretch_and_its_edges_can_be_booked(run):
    answers = run([ADD, HOURS | {"close": 600}, at(540, 600), free(), at(479, 540), at(480, 541), at(480, 540), free()])
    assert answers[3] == stretches((480, 540))
    assert answers[4:6] == [refused("outside_hours"), refused("taken")]
    assert answers[6]["ok"]
    assert answers[7] == stretches()


@follows.case("free", "book", "set_gap")
def the_gap_is_kept_free_before_and_after(run):
    answers = run([ADD, at(600, 660), gap(15), free()])
    assert answers[-1] == stretches((0, 585), (675, 1440))


@follows.case("free", "book", "set_gap")
def the_gap_reaches_over_midnight(run):
    answers = run([ADD, at(1430, 1440), at(2880, 2890), gap(30), free(1)])
    assert answers[-1] == stretches((1470, 2850))


@follows.case("free", "book", "set_gap")
def a_space_too_narrow_for_the_gaps_is_no_stretch(run):
    answers = run([ADD, at(600, 660), at(690, 750), gap(15), free(), gap(16), free()])
    assert answers[4] == stretches((0, 585), (765, 1440))
    assert answers[6] == stretches((0, 584), (766, 1440))


@follows.case("free", "book", "move", "cancel")
def moved_and_cancelled_bookings_give_their_time_back(run):
    answers = run([ADD, BOOK, moved(start=700, end=800), free(), CANCEL, free()])
    assert answers[3] == stretches((0, 700), (800, 1440))
    assert answers[5] == stretches((0, 1440))


@follows.case("free", "book")
def seats_and_people_do_not_matter(run):
    answers = run([ADD | {"seats": 1}, free(), BOOK, free()])
    assert answers[1] == stretches((0, 1440))
    assert answers[3] == stretches((0, 540), (600, 1440))


follows.exempt_command("add_room", "it makes an empty room, which no rule about time treats differently")
follows.exempt_command("bookings", "it only reads")
follows.exempt_command("rooms", "it only reads")


@shape.case("free", "add_room")
def free_answer_has_exactly_these_fields(run):
    assert run([ADD, free(), free(-1), free(room="red")])[1:] == [
        stretches((0, 1440)), refused("bad_value"), refused("unknown_room")]


@order.case("free")
def free_bad_value_before_unknown_room(run):
    assert run([free(-1), free() | {"first": 0}, free()]) == [
        refused("bad_value"), refused("bad_value"), refused("unknown_room")]


@names.case("free")
def free_does_not_trim_the_room(run):
    assert run([ADD, free(room=" blue")])[-1] == refused("unknown_room")


@rooms.case("free")
def free_times_of_a_missing_room_are_refused(run):
    assert run([free()]) == [refused("unknown_room")]


@first.case("free")
def first_shortens_the_free_list(run):
    answers = run([ADD, BOOK, free() | {"first": 1}, free() | {"first": 9}])
    assert answers[2:] == [stretches((0, 540)), stretches((0, 540), (600, 1440))]


@days.case("free")
def the_day_can_be_left_out_and_must_be_a_whole_number(run):
    bad = [-1, 1.5, 1.0, "1", None]
    answers = run([ADD, {"do": "free", "room": "blue"}] + [free(value) for value in bad])
    assert answers[1] == stretches((0, 1440))
    assert answers[2:] == [refused("bad_value")] * len(bad)


unknown.exempt_command("free", "it is a known command")
taken_names.exempt_command("free", "it gives no room a name")
numbers.exempt_command("free", "it refers to no booking")
times.exempt_command("free", "it is given no time of a booking; `day` is ruled by `day-and-week`")
overlap.exempt_command("free", "it only reads; that booked time is not free is in `free-follows-the-booking-rules`")
highest.exempt_command("free", "its entries have no number, and its requirement names the order: earliest first")
seats.exempt_command("free", "it is given no number of seats")
fit.exempt_command("free", "it only reads")
sizes.exempt_command("free", "its answer has no list of rooms")
within.exempt_command("free", "it only reads; its part is in `free-follows-the-booking-rules`")
before.exempt_command("free", "its name does not begin with `set_`")
minutes.exempt_command("free", "it places no booking")
spaced.exempt_command("free", "it only reads; its part is in `free-follows-the-booking-rules`")


def inbox(person="ann"):
    return {"do": "messages", "person": person}


def message(kind, booking=1, room="blue", start=540, end=600):
    return {"kind": kind, "booking": booking, "room": room, "start": start, "end": end}


def received(*entries):
    return {"ok": True, "messages": list(entries)}


told = standing(
    "message-per-change", "Whenever a command, also one added later, creates, moves or ends a booking, the person of "
    "that booking gets exactly one message for it (see `messages`): `kind` is `booked` (created), `moved` or "
    "`cancelled` (ended), `booking` its number, and `room`, `start` and `end` are those the booking has after the "
    "command, for `cancelled` those it had last. The one exception: `remove_room` removes bookings that started before "
    "now without a message (see `started-bookings-stay`). An accepted command that moves a booking sends `moved` also when "
    "room and time stay the same. A message never changes afterwards. A refused command sends none. In the code, "
    "`Store.change_bookings` in store.py does this; every change of bookings goes through it.")


@told.case("book", "messages")
def a_new_booking_is_told_and_a_refused_one_is_not(run):
    assert run([ADD, BOOK, BOOK, inbox()])[-1] == received(message("booked"))


@told.case("move", "messages")
def a_move_is_told_with_the_new_room_and_time(run):
    answers = run([ADD, ADD | {"room": "red"}, BOOK, moved("red", 600, 660), moved("red", 600, 660),
                   moved("green"), inbox()])
    there = message("moved", room="red", start=600, end=660)
    assert answers[-1] == received(message("booked"), there, there)


@told.case("cancel", "messages")
def a_cancellation_is_told_with_the_last_room_and_time(run):
    answers = run([ADD, BOOK, moved(start=700, end=800), CANCEL, CANCEL, inbox()])
    assert answers[-1] == received(message("booked"), message("moved", start=700, end=800),
                                   message("cancelled", start=700, end=800))


for name in ("add_room", "set_hours", "set_gap"):
    told.exempt_command(name, "it creates, moves and ends no booking")
for name in ("bookings", "rooms", "free"):
    told.exempt_command(name, "it only reads")


in_turn = standing(
    "messages-in-booking-order", "When one command creates, moves or ends several bookings, its messages are sent in "
    "the order of the booking numbers, lowest first, whatever the kinds and persons; so in a person's list they stand "
    "in this order. In the code, one call of `Store.change_bookings` with all changes of the command does this; the "
    "bookings made from waiting requests follow in later calls, and their numbers are higher than all before.")

for name in ("book", "move", "cancel"):
    in_turn.exempt_command(name, "it affects only one booking")
for name in ("add_room", "set_hours", "set_gap"):
    in_turn.exempt_command(name, "it affects no booking")
for name in ("bookings", "rooms", "free", "messages"):
    in_turn.exempt_command(name, "it only reads")


@shape.case("messages")
def messages_answer_has_exactly_these_fields(run):
    assert run([inbox(), ADD, BOOK, inbox()])[::3] == [received(), received(message("booked"))]


@first.case("messages")
def first_shortens_the_message_list(run):
    answers = run([ADD, BOOK, CANCEL, inbox() | {"first": 1}, inbox() | {"first": 9}, inbox() | {"first": 0}])
    assert answers[3:] == [received(message("booked")), received(message("booked"), message("cancelled")),
                           refused("bad_value")]


unknown.exempt_command("messages", "it is a known command")
order.exempt_command("messages", "only one error, bad_value for `first`, can apply to it")
names.exempt_command("messages", "it neither makes nor names a room")
taken_names.exempt_command("messages", "it gives no room a name")
rooms.exempt_command("messages", "it refers to no room")
numbers.exempt_command("messages", "it refers to no booking; it also tells of cancelled ones")
times.exempt_command("messages", "it is given no time")
overlap.exempt_command("messages", "it only reads")
highest.exempt_command("messages", "its requirement names another order: oldest first")
seats.exempt_command("messages", "it is given no number of seats")
fit.exempt_command("messages", "it only reads")
sizes.exempt_command("messages", "its answer has no list of rooms")
within.exempt_command("messages", "it only reads")
before.exempt_command("messages", "its name does not begin with `set_`")
days.exempt_command("messages", "it takes no `day` and no `week`")
minutes.exempt_command("messages", "it places no booking")
spaced.exempt_command("messages", "it only reads")
follows.exempt_command("messages", "it only reads")


unknown.exempt_command("book_series", "it is a known command")
unknown.exempt_command("cancel_series", "it is a known command")
taken_names.exempt_command("book_series", "it gives no room a name")
taken_names.exempt_command("cancel_series", "it gives no room a name")
seats.exempt_command("book_series", "it is given no number of seats")
seats.exempt_command("cancel_series", "it is given no number of seats")
first.exempt_command("book_series", "it changes something, so it does not only read")
first.exempt_command("cancel_series", "it changes something, so it does not only read")
sizes.exempt_command("book_series", "its answer has no list of rooms")
sizes.exempt_command("cancel_series", "its answer has no list of rooms")
before.exempt_command("book_series", "its name does not begin with `set_`")
before.exempt_command("cancel_series", "its name does not begin with `set_`")
days.exempt_command("book_series", "it takes no `day` and no `week`")
days.exempt_command("cancel_series", "it takes no `day` and no `week`")
names.exempt_command("cancel_series", "it neither makes nor names a room")
rooms.exempt_command("cancel_series", "it names no room")
numbers.exempt_command("book_series", "it refers to no booking")
numbers.exempt_command("cancel_series", "it refers to no booking, only to a series")
times.exempt_command("cancel_series", "it is given no time")
overlap.exempt_command("cancel_series", "it only removes bookings")
highest.exempt_command("book_series", "its requirement names another order: the order of time")
highest.exempt_command("cancel_series", "its answer has no list")
fit.exempt_command("cancel_series", "it only removes bookings")
within.exempt_command("cancel_series", "it only removes bookings")
minutes.exempt_command("cancel_series", "it only removes bookings")
spaced.exempt_command("cancel_series", "it only removes bookings")
order.exempt_command("cancel_series", "only one error, unknown_series, can apply to it")


gone = standing(
    "unknown-series", "A command that refers to a series that does not exist, or has no booking left (all cancelled, "
    "one by one or together), is refused with `unknown_series`. Bookings that started before now (see `started-bookings-stay`) do "
    "not count as left: a series with only such bookings is unknown. In the code, `bookings_left` does this.")


@gone.case("cancel_series", "book_series", "cancel")
def missing_or_emptied_series_is_refused(run):
    answers = run([stop(), ADD, series(times=2), CANCEL, CANCEL | {"booking": 2}, stop(), series(times=1), stop(2),
                   stop(2), stop(0), stop(3)])
    assert [answers[i] for i in (0, 5, 8, 9, 10)] == [refused("unknown_series")] * 5
    assert answers[7] == {"ok": True, "cancelled": 1}


for name in ("add_room", "book", "cancel", "move", "bookings", "rooms", "free", "messages", "set_hours", "set_gap"):
    gone.exempt_command(name, "it refers to no series")


def series(times=3, every=7, **change):
    return BOOK | {"do": "book_series", "every": every, "times": times} | change


def stop(number=1):
    return {"do": "cancel_series", "series": number}


@shape.case("book_series", "cancel_series")
def series_answers_have_exactly_these_fields(run):
    assert run([ADD, series(times=2), series(), stop(), stop()])[1:] == [
        {"ok": True, "series": 1, "bookings": [1, 2], "minutes": 120}, refused("taken"),
        {"ok": True, "cancelled": 2}, refused("unknown_series")]


@order.case("book_series")
def series_errors_come_in_order(run):
    answers = run([series(times=0), series(start="540"), series(people=0), series(people=9), ADD, BOOK,
                   series(people=9, start=420), HOURS | {"open": 600}, series(), HOURS | {"open": 0}, series()])
    assert [answers[i] for i in (0, 1, 2, 3, 6, 8, 10)] == [refused(code) for code in (
        "bad_value", "bad_value", "bad_value", "unknown_room", "too_small", "outside_hours", "taken")]


@names.case("book_series")
def series_does_not_trim_the_room(run):
    assert run([ADD, series(room=" blue")])[-1] == refused("unknown_room")


@rooms.case("book_series")
def series_in_a_missing_room_is_refused(run):
    assert run([series()]) == [refused("unknown_room")]


@times.case("book_series")
def series_refuses_bad_times(run):
    bad = [{"start": -1}, {"end": 540}, {"start": 540.0}, {"end": "600"}, {"start": None}]
    assert run([ADD] + [series(**change) for change in bad])[1:] == [refused("bad_value")] * len(bad)


@overlap.case("book_series")
def series_may_touch_but_not_overlap(run):
    answers = run([ADD, BOOK, series(start=600, end=660), series(start=659, end=700)])
    assert answers[2]["ok"]
    assert answers[3] == refused("taken")


@fit.case("book_series")
def series_with_too_many_people_is_refused(run):
    assert run([ADD, series(people=9)])[-1] == refused("too_small")


@within.case("book_series", "set_hours")
def series_must_lie_within_the_hours(run):
    assert run([ADD, HOURS, series(start=470), series(start=1400, end=1441)])[2:] == [refused("outside_hours")] * 2


@spaced.case("book_series", "set_gap")
def series_keeps_the_gap_to_other_bookings(run):
    answers = run([ADD, at(7 * 1440 + 610, 7 * 1440 + 700), gap(15), series(), series(end=595)])
    assert answers[3] == refused("taken")
    assert answers[4]["ok"]


@minutes.case("book_series")
def series_answers_all_minutes_of_the_person(run):
    answers = run([ADD, ADD | {"room": "red"}, BOOK | {"room": "red"}, series(people=4)])
    assert answers[-1]["minutes"] == 240


@follows.case("free", "book_series", "cancel_series")
def series_takes_time_and_gives_it_back(run):
    answers = run([ADD, series(), free(7), stop(), free(7)])
    assert answers[2] == stretches((10080, 10620), (10680, 11520))
    assert answers[4] == stretches((10080, 11520))


@told.case("book_series", "cancel_series", "messages")
def series_bookings_are_told_one_by_one(run):
    answers = run([ADD, series(times=2), series(), inbox(), stop(), inbox()])
    there = [(1, 540, 600), (2, 10620, 10680)]
    booked = [message("booked", n, start=s, end=e) for n, s, e in there]
    assert answers[3] == received(*booked)
    assert answers[5] == received(*booked, *(message("cancelled", n, start=s, end=e) for n, s, e in there))


@in_turn.case("book_series", "cancel_series", "messages")
def series_messages_follow_the_booking_numbers(run):
    answers = run([ADD, series(), moved(start=30000, end=30060), stop(), inbox()])
    assert [(m["kind"], m["booking"]) for m in answers[-1]["messages"]] == [
        ("booked", 1), ("booked", 2), ("booked", 3), ("moved", 1),
        ("cancelled", 1), ("cancelled", 2), ("cancelled", 3)]


def quota(minutes, person="ann"):
    return {"do": "set_quota", "person": person, "minutes": minutes}


limited = standing(
    "quota", "No command, also none added later, may create or move a booking so that afterwards its person has more "
    "minutes booked in the week of the booking than their quota (see `set-quota`); it is refused with `over_quota`. "
    "Exactly the quota is allowed. Week `w` is the days 7 * `w` up to 7 * `w` + 6 (week 0 is day 0 to 6); the week of a "
    "booking is that of its (new) `start`. The minutes are the sum of `end` - `start` over the bookings of that person "
    "(name compared exactly) in that week, in all rooms; `people` does not multiply anything, cancelled bookings do not "
    "count, and a moved booking counts with its new time only. A move within a week is refused too when the person "
    "stays above a quota lowered since, even if it shortens the booking. Existing bookings stay when a quota changes. "
    "In the code, `check_quota` does this.")


@limited.case("book", "set_quota")
def a_week_holds_at_most_the_quota_over_all_rooms(run):
    answers = run([ADD, ADD | {"room": "red"}, quota(100), BOOK | {"people": 8}, at(700, 741) | {"room": "red"},
                   at(700, 740) | {"room": "red"}, at(800, 801), at(800, 900) | {"person": "bob"},
                   at(900, 1000) | {"person": "Ann"}])
    assert answers[4] == answers[6] == refused("over_quota")
    assert [answers[i]["ok"] for i in (5, 7, 8)] == [True] * 3


@limited.case("book", "set_quota")
def each_week_counts_for_itself(run):
    week = 7 * 1440
    answers = run([ADD, quota(60), at(week - 60, week), at(week, week + 60), at(0, 1), at(2 * week - 1, 2 * week),
                   at(2 * week, 2 * week + 60)])
    assert answers[4:6] == [refused("over_quota")] * 2
    assert [answers[i]["ok"] for i in (2, 3, 6)] == [True] * 3


@limited.case("book", "cancel", "set_quota")
def cancelled_time_and_a_lifted_quota_allow_again(run):
    answers = run([ADD, quota(0), BOOK, quota(60), BOOK, at(700, 760), CANCEL, at(700, 760), quota(None),
                   at(800, 900)])
    assert answers[2] == answers[5] == refused("over_quota")
    assert [answers[i]["ok"] for i in (4, 7, 9)] == [True] * 3


@limited.case("move", "set_quota")
def move_counts_the_booking_at_its_new_time_in_its_new_week(run):
    week = 7 * 1440
    answers = run([ADD, BOOK, at(week + 540, week + 600), quota(90), moved(start=600, end=691),
                   moved(start=600, end=690), moved(start=week + 700, end=week + 731),
                   moved(start=week + 700, end=week + 730)])
    assert answers[4] == answers[6] == refused("over_quota")
    assert answers[5]["ok"] and answers[7]["ok"]


@limited.case("move", "set_quota")
def above_a_lowered_quota_no_move_stays_in_the_week(run):
    answers = run([ADD, BOOK, at(700, 760), quota(60), moved(), moved(start=540, end=570),
                   moved(start=10620, end=10680)])
    assert answers[4:6] == [refused("over_quota")] * 2
    assert answers[6]["ok"]


@limited.case("book_series", "set_quota", "messages")
def a_series_counts_its_earlier_bookings_and_is_refused_whole(run):
    answers = run([ADD, quota(119), series(every=1), inbox(), series(every=7)])
    assert answers[2] == refused("over_quota")
    assert answers[3] == received()
    assert answers[4]["bookings"] == [1, 2, 3]


for name in ("add_room", "bookings", "rooms", "free", "messages", "set_hours", "set_gap"):
    limited.exempt_command(name, "it creates and moves no booking")
for name in ("cancel", "cancel_series"):
    limited.exempt_command(name, "it only removes bookings")


@order.case("book", "move", "set_quota")
def over_quota_stands_between_outside_hours_and_taken(run):
    answers = run([ADD, BOOK, at(700, 760), HOURS, quota(120), BOOK | {"people": 9}, at(420, 600), BOOK,
                   moved(start=700, end=761), moved(start=700, end=760)])
    assert answers[5:] == [refused(code) for code in (
        "too_small", "outside_hours", "over_quota", "over_quota", "taken")]


@order.case("book_series", "set_quota")
def series_over_quota_before_taken(run):
    assert run([ADD, BOOK, quota(60), series()])[-1] == refused("over_quota")


@order.case("set_quota")
def set_quota_has_only_bad_value(run):
    assert run([quota(-1)]) == [refused("bad_value")]


@shape.case("set_quota")
def set_quota_answer_has_exactly_these_fields(run):
    assert run([quota(300), quota(-1), quota(None)]) == [
        {"ok": True, "before": None}, refused("bad_value"), {"ok": True, "before": 300}]


@before.case("set_quota")
def set_quota_answers_the_quota_before(run):
    assert run([quota(300), quota(None)])[-1] == {"ok": True, "before": 300}


@follows.case("free", "book", "set_quota")
def a_quota_does_not_change_the_free_times(run):
    answers = run([ADD, BOOK, quota(0), free()])
    assert answers[-1] == stretches((0, 540), (600, 1440))


unknown.exempt_command("set_quota", "it is a known command")
names.exempt_command("set_quota", "it neither makes nor names a room")
taken_names.exempt_command("set_quota", "it gives no room a name")
rooms.exempt_command("set_quota", "it refers to no room")
numbers.exempt_command("set_quota", "it refers to no booking")
gone.exempt_command("set_quota", "it refers to no series")
times.exempt_command("set_quota", "it is given no time of a booking; `minutes` is ruled by `set-quota`")
overlap.exempt_command("set_quota", "it changes no booking")
first.exempt_command("set_quota", "it changes something, so it does not only read")
highest.exempt_command("set_quota", "its answer has no list")
seats.exempt_command("set_quota", "it is given no number of seats")
fit.exempt_command("set_quota", "it changes no booking and no seats")
sizes.exempt_command("set_quota", "its answer has no list of rooms")
within.exempt_command("set_quota", "it changes no booking")
days.exempt_command("set_quota", "it takes no `day` and no `week`")
minutes.exempt_command("set_quota", "it places no booking; its `minutes` is the quota it is given")
spaced.exempt_command("set_quota", "it changes no booking")
told.exempt_command("set_quota", "it creates, moves and ends no booking")
in_turn.exempt_command("set_quota", "it affects no booking")


WAIT = BOOK | {"wait": True}


def waits(room="blue"):
    return {"do": "waiting", "room": room}


def drop(number=1):
    return {"do": "cancel_waiting", "waiting": number}


def requests(*entries):
    return {"ok": True, "waiting": [{"waiting": n, "start": s, "end": e, "person": who, "people": people}
                                    for n, s, e, who, people in entries]}


gone_waiting = standing(
    "unknown-waiting", "A command that refers to a waiting request that does not exist or has ended (cancelled, "
    "become a booking, its room removed, or its start passed, see `waiting-expires`) is refused with `unknown_waiting`. In the code, `check_waiting` does this.")


@gone_waiting.case("cancel_waiting", "book", "cancel")
def missing_cancelled_or_booked_request_is_refused(run):
    answers = run([drop(), ADD, BOOK, WAIT, WAIT, drop(), drop(), CANCEL, drop(2), drop(0), drop(3)])
    assert [answers[i] for i in (0, 6, 8, 9, 10)] == [refused("unknown_waiting")] * 5
    assert answers[5] == OK


for name in ("add_room", "book", "cancel", "move", "bookings", "rooms", "free", "messages", "set_hours", "set_gap",
             "set_quota", "book_series", "cancel_series", "waiting"):
    gone_waiting.exempt_command(name, "it refers to no waiting request")


tried = standing(
    "waiting-tried", "After every accepted command, whatever command it is (also one added later), all waiting requests "
    "are tried once, in the order of their numbers, lowest first. Each that can then be booked under all rules of a "
    "new booking (also those added later; a request tried before it, now booked, counts) becomes a normal booking with "
    "the next booking number, with the room, time, person and people asked for, and ends as a waiting request. Its "
    "person is told `booked`; it belongs to no series. The others keep waiting. The answer of the command does not "
    "mention this and is as before the requests are tried. A refused command is followed by no such try. In the code, "
    "`perform` calls `book_waiting`.")


def booked(run, commands):
    """The numbers and persons of the bookings of the blue room after the commands."""
    return [(b["booking"], b["person"]) for b in run(commands + [LIST])[-1]["bookings"]]


@tried.case("cancel", "book", "waiting", "messages", "bookings")
def requests_are_booked_in_the_order_of_their_numbers(run):
    setup = [ADD, BOOK, WAIT | {"person": "bob", "people": 2}, WAIT | {"person": "eve"},
             WAIT | {"person": "dan", "start": 570, "end": 630}]
    answers = run(setup + [CANCEL, LIST, waits(), {"do": "messages", "person": "bob"}])
    assert answers[5] == OK
    assert answers[6]["bookings"] == [{"booking": 2, "start": 540, "end": 600, "person": "bob", "people": 2}]
    assert answers[7] == requests((3, 570, 630, "dan", 1), (2, 540, 600, "eve", 1))
    assert answers[8]["messages"] == [{"kind": "booked", "booking": 2, "room": "blue", "start": 540, "end": 600}]


@tried.case("move", "book")
def a_move_frees_the_time_and_its_answer_does_not_count_the_new_booking(run):
    answers = run([ADD, BOOK, WAIT, moved(start=700, end=760), LIST])
    assert answers[3] == {"ok": True, "minutes": 60}
    assert [(b["booking"], b["start"]) for b in answers[4]["bookings"]] == [(2, 540), (1, 700)]


@tried.case("cancel_series", "book_series")
def cancelling_a_series_frees_the_time(run):
    commands = [ADD, series(times=2), WAIT | {"person": "bob"}, stop()]
    assert booked(run, commands) == [(3, "bob")]


@tried.case("set_gap")
def a_smaller_gap_lets_a_request_in(run):
    commands = [ADD, gap(30), BOOK, WAIT | {"person": "bob", "start": 600, "end": 660}]
    assert booked(run, commands) == [(1, "ann")]
    assert booked(run, commands + [gap(0)]) == [(1, "ann"), (2, "bob")]


@tried.case("set_hours", "cancel")
def a_request_waits_while_outside_the_hours(run):
    commands = [ADD, BOOK, WAIT | {"person": "bob"}, HOURS | {"open": 600}, CANCEL]
    assert booked(run, commands) == []
    assert booked(run, commands + [HOURS]) == [(2, "bob")]


@tried.case("set_quota", "cancel")
def a_request_waits_while_over_quota(run):
    commands = [ADD, BOOK, WAIT | {"person": "bob"}, quota(0, "bob"), CANCEL]
    assert booked(run, commands) == []
    assert booked(run, commands + [quota(None, "bob")]) == [(2, "bob")]


for name in ("add_room", "book", "book_series"):
    tried.exempt_command(name, "it only adds rooms or bookings, which makes no waiting request bookable")
for name in ("bookings", "rooms", "free", "messages", "waiting"):
    tried.exempt_command(name, "it only reads, so no request becomes bookable by it")
tried.exempt_command("cancel_waiting", "it only ends a request, which makes no other one bookable")


@shape.case("book", "waiting", "cancel_waiting")
def waiting_answers_have_exactly_these_fields(run):
    assert run([ADD, BOOK, WAIT, waits(), drop(), waits(), drop()])[2:] == [
        {"ok": True, "waiting": 1}, requests((1, 540, 600, "ann", 1)), OK, requests(), refused("unknown_waiting")]


@order.case("waiting")
def waiting_bad_value_before_unknown_room(run):
    assert run([waits() | {"first": 0}, waits()]) == [refused("bad_value"), refused("unknown_room")]


order.exempt_command("cancel_waiting", "only one error, unknown_waiting, can apply to it")


@names.case("waiting")
def waiting_does_not_trim_the_room(run):
    assert run([ADD, waits(" blue")])[-1] == refused("unknown_room")


@rooms.case("waiting")
def waiting_of_a_missing_room_is_refused(run):
    assert run([waits()]) == [refused("unknown_room")]


@first.case("waiting")
def first_shortens_the_waiting_list(run):
    answers = run([ADD, BOOK, WAIT, WAIT, waits() | {"first": 1}])
    assert answers[-1] == requests((2, 540, 600, "ann", 1))


@highest.case("waiting")
def waiting_requests_are_listed_highest_first(run):
    answers = run([ADD, BOOK, WAIT, WAIT | {"start": 500, "end": 550}, waits()])
    assert [w["waiting"] for w in answers[-1]["waiting"]] == [2, 1]


@follows.case("free", "book", "cancel")
def a_booked_request_takes_its_time(run):
    answers = run([ADD, BOOK, WAIT | {"end": 570}, free(), CANCEL, free()])
    assert answers[3] == stretches((0, 540), (600, 1440))
    assert answers[5] == stretches((0, 540), (570, 1440))


follows.exempt_command("waiting", "it only reads; waiting requests take no time")
follows.exempt_command("cancel_waiting", "it changes no booking, and waiting requests take no time")

for standing_one in (names, taken_names, rooms):
    standing_one.exempt_command("cancel_waiting", "it neither makes nor names a room")
taken_names.exempt_command("waiting", "it gives no room a name")

for name in ("waiting", "cancel_waiting"):
    unknown.exempt_command(name, "it is a known command")
    numbers.exempt_command(name, "it refers to no booking")
    gone.exempt_command(name, "it refers to no series")
    times.exempt_command(name, "it is given no time")
    overlap.exempt_command(name, "it changes no booking")
    seats.exempt_command(name, "it is given no number of seats")
    fit.exempt_command(name, "it changes no booking and no seats")
    sizes.exempt_command(name, "its answer has no list of rooms")
    within.exempt_command(name, "it changes no booking")
    before.exempt_command(name, "its name does not begin with `set_`")
    days.exempt_command(name, "it takes no `day` and no `week`")
    minutes.exempt_command(name, "it places no booking")
    spaced.exempt_command(name, "it changes no booking")
    told.exempt_command(name, "it itself creates, moves and ends no booking")
    in_turn.exempt_command(name, "it affects no booking")
    limited.exempt_command(name, "it creates and moves no booking")
first.exempt_command("cancel_waiting", "it changes something, so it does not only read")
highest.exempt_command("cancel_waiting", "its answer has no list")


def block(start=600, end=720, room="blue"):
    return {"do": "block", "room": room, "start": start, "end": end}


def unblock(number=1):
    return {"do": "unblock", "block": number}


def blocks(room="blue"):
    return {"do": "blocks", "room": room}


def closed(*entries):
    return {"ok": True, "blocks": [{"block": n, "start": s, "end": e} for n, s, e in entries]}


blocked_time = standing(
    "blocked-time", "No booking overlaps a block of its room, or of a room in its way (see `rooms-in-each-others-way`, `block`): "
    "a command, also one added later, that would put a booking (a new or an existing one) to such a time is "
    "refused with `blocked`, also a `book` with `wait`, and a waiting request does not become a booking there. A "
    "booking also keeps from a block the gap it keeps from other bookings (see `room-gap`): a booking from "
    "`start` to `end` and a block from `s` to `e` need `start` >= `e` + gap or `s` >= `end` + gap, where gap is "
    "that of the booking's room, or, for a block of a different room in its way, the larger of the two rooms' "
    "gaps; otherwise it is `blocked` too. So exactly the gap is allowed, also across midnight, and with gap 0 a "
    "booking may touch a block. Bookings that already exist stay when a block is made or a gap changes, also "
    "when they are then closer than the gap. A command that blocks time cancels the bookings it overlaps, in the "
    "room and in all rooms in its way; only those that started before now stay (see `started-bookings-stay`), "
    "and they alone may overlap a block. In the code, `check_unblocked` does this.")


@blocked_time.case("book", "block", "set_gap")
def bookings_keep_the_gap_from_a_block(run):
    answers = run([ADD, ADD | {"room": "red"}, gap(30), block(), at(540, 571), at(749, 800), at(0, 1440),
                   at(540, 570), at(750, 800), at(600, 720) | {"room": "red"}, WAIT | {"start": 600, "end": 610}])
    assert answers[4:7] == [refused("blocked")] * 3
    assert [a["ok"] for a in answers[7:10]] == [True] * 3
    assert answers[10] == refused("blocked")


@blocked_time.case("book", "block")
def without_a_gap_bookings_may_touch_a_block(run):
    answers = run([ADD, block(), at(540, 601), at(719, 800), at(540, 600), at(720, 800)])
    assert answers[2:4] == [refused("blocked")] * 2
    assert [a["ok"] for a in answers[4:]] == [True, True]


@blocked_time.case("set_gap", "block", "bookings", "move", "book")
def bookings_near_a_new_block_stay_but_cannot_be_placed_there_again(run):
    answers = run([ADD, gap(30), BOOK, at(730, 790), block(), LIST, moved(start=540, end=600),
                   moved(start=540, end=571), moved(start=500, end=570)])
    assert [b["booking"] for b in answers[5]["bookings"]] == [1, 2]
    assert answers[6:8] == [refused("blocked")] * 2
    assert answers[8]["ok"]


@blocked_time.case("book_series", "swap", "set_gap", "block")
def series_and_swaps_keep_the_gap_from_blocks(run):
    swap = {"do": "swap", "first": 1, "second": 2}
    answers = run([ADD, BOOK, at(800, 900), block(), gap(15), swap, series(start=480, end=590)])
    assert answers[5:] == [refused("blocked")] * 2


@blocked_time.case("book", "block", "set_gap", "waiting", "unblock", "bookings")
def a_request_waits_on_while_it_is_too_close_to_a_block(run):
    answers = run([ADD, BOOK, WAIT, block(), gap(15), CANCEL, waits(), LIST, unblock(), LIST])
    assert len(answers[6]["waiting"]) == 1
    assert answers[7]["bookings"] == []
    assert [b["booking"] for b in answers[9]["bookings"]] == [2]


@blocked_time.case("move", "book_series", "block")
def moves_and_series_keep_out_of_blocks(run):
    answers = run([ADD, BOOK, block(7 * 1440 + 500, 7 * 1440 + 510), block(), moved(start=650, end=700), series(start=480, end=540),
                   LIST])
    assert answers[4:6] == [refused("blocked")] * 2
    assert [(b["booking"], b["start"]) for b in answers[6]["bookings"]] == [(1, 540)]


@shape.case("block", "unblock", "blocks")
def block_answers_have_exactly_these_fields(run):
    assert run([ADD, block(), blocks(), unblock(), unblock(), block(end=600)])[1:] == [
        {"ok": True, "block": 1}, closed((1, 600, 720)), OK, refused("unknown_block"), refused("bad_value")]


@order.case("block", "blocks")
def block_bad_value_before_unknown_room(run):
    assert run([block(end=600), block(), blocks() | {"first": 0}, blocks()]) == [
        refused("bad_value"), refused("unknown_room")] * 2


@order.case("book", "block", "set_hours", "set_quota")
def blocked_stands_between_outside_hours_and_over_quota(run):
    answers = run([ADD, BOOK, block(), HOURS | {"open": 600}, quota(0), at(540, 660) | {"people": 9},
                   at(540, 660), at(600, 660), at(720, 780)])
    assert answers[5:] == [refused(code) for code in ("too_small", "outside_hours", "blocked", "over_quota")]


@order.case("book", "block")
def blocked_before_taken(run):
    assert run([ADD, BOOK, block(), at(540, 660)])[-1] == refused("blocked")


order.exempt_command("unblock", "only one error, unknown_block, can apply to it")


@names.case("block", "blocks")
def blocks_do_not_trim_the_room(run):
    assert run([ADD, block(room=" blue"), blocks("blue ")])[1:] == [refused("unknown_room")] * 2


@rooms.case("block", "blocks")
def blocks_of_a_missing_room_are_refused(run):
    assert run([block(), blocks()]) == [refused("unknown_room")] * 2


@numbers.case("block", "cancel")
def a_booking_cancelled_by_a_block_does_not_exist(run):
    assert run([ADD, BOOK, block(540, 600), CANCEL])[-1] == refused("unknown_booking")


@gone.case("block", "book_series", "cancel_series")
def a_series_emptied_by_a_block_is_unknown(run):
    assert run([ADD, series(times=2), block(0, 20000), stop()])[-1] == refused("unknown_series")


@times.case("block")
def block_refuses_bad_times(run):
    bad = [{"start": -1}, {"end": 600}, {"start": 600.0}, {"end": "720"}, {"start": None}]
    assert run([ADD] + [block() | change for change in bad])[1:] == [refused("bad_value")] * len(bad)


@first.case("blocks")
def first_shortens_the_block_list(run):
    answers = run([ADD, block(0, 10), block(20, 30), blocks() | {"first": 1}])
    assert answers[-1] == closed((2, 20, 30))


@highest.case("blocks")
def blocks_are_listed_highest_first(run):
    assert run([ADD, block(20, 30), block(0, 10), blocks()])[-1] == closed((2, 0, 10), (1, 20, 30))


@within.case("block", "set_hours")
def a_block_may_lie_outside_the_hours(run):
    assert run([ADD, HOURS, block(0, 3000)])[-1] == {"ok": True, "block": 1}


@follows.case("free", "block", "unblock", "set_gap")
def blocked_time_and_the_gap_around_it_are_not_free(run):
    answers = run([ADD, gap(30), block(1400, 1500), free(), free(1), unblock(), free()])
    assert answers[3] == stretches((0, 1370))
    assert answers[4] == stretches((1530, 2880))
    assert answers[6] == stretches((0, 1440))


@told.case("block", "messages")
def a_booking_cancelled_by_a_block_is_told(run):
    answers = run([ADD, BOOK, block(550, 560), inbox()])
    assert answers[-1] == received(message("booked"), message("cancelled"))


@in_turn.case("block", "messages")
def a_block_tells_in_the_order_of_the_booking_numbers(run):
    answers = run([ADD, at(700, 760), at(540, 600), block(0, 1440), inbox()])
    assert [(m["kind"], m["booking"]) for m in answers[-1]["messages"]] == [
        ("booked", 1), ("booked", 2), ("cancelled", 1), ("cancelled", 2)]


@tried.case("block", "book")
def time_freed_outside_a_block_goes_to_a_request(run):
    commands = [ADD, BOOK | {"end": 660}, WAIT | {"person": "bob"}, block()]
    assert booked(run, commands) == [(2, "bob")]


@tried.case("unblock", "block")
def a_request_waits_while_blocked(run):
    commands = [ADD, BOOK, WAIT | {"person": "bob"}, block(540, 600)]
    assert booked(run, commands) == []
    assert booked(run, commands + [unblock()]) == [(2, "bob")]


gone_block = standing(
    "unknown-block", "A command that refers to a block that does not exist or has ended is refused with "
    "`unknown_block`. In the code, `check_block` does this.")


@gone_block.case("unblock", "block")
def missing_or_ended_block_is_refused(run):
    answers = run([unblock(), ADD, block(), unblock(), unblock(), unblock(0), unblock(2)])
    assert [answers[i] for i in (0, 4, 5, 6)] == [refused("unknown_block")] * 4


for name in ("add_room", "book", "cancel", "move", "bookings", "rooms", "free", "messages", "set_hours", "set_gap",
             "set_quota", "book_series", "cancel_series", "waiting", "cancel_waiting", "blocks"):
    gone_block.exempt_command(name, "it refers to no block")

for name in ("add_room", "set_hours", "set_gap", "set_quota"):
    blocked_time.exempt_command(name, "it puts no booking to a time")
for name in ("cancel", "cancel_series", "cancel_waiting", "unblock"):
    blocked_time.exempt_command(name, "it puts no booking to a time; it only ends something")
for name in ("bookings", "rooms", "free", "messages", "waiting", "blocks"):
    blocked_time.exempt_command(name, "it only reads")

for name in ("block", "unblock", "blocks"):
    unknown.exempt_command(name, "it is a known command")
    taken_names.exempt_command(name, "it gives no room a name")
    seats.exempt_command(name, "it is given no number of seats")
    sizes.exempt_command(name, "its answer has no list of rooms")
    before.exempt_command(name, "its name does not begin with `set_`")
    days.exempt_command(name, "it takes no `day` and no `week`")
    minutes.exempt_command(name, "it places no booking")
    spaced.exempt_command(name, "it places no booking; gaps do not matter towards a block, see `blocked-time`")
    limited.exempt_command(name, "it creates and moves no booking")
    gone_waiting.exempt_command(name, "it refers to no waiting request")
for name in ("unblock", "blocks"):
    fit.exempt_command(name, "it changes no booking and no seats")
    overlap.exempt_command(name, "it changes no booking")
    within.exempt_command(name, "it changes no booking")
    told.exempt_command(name, "it itself creates, moves and ends no booking")
    in_turn.exempt_command(name, "it affects no booking")
    numbers.exempt_command(name, "it refers to no booking")
    gone.exempt_command(name, "it refers to no series")
    times.exempt_command(name, "it is given no time")
names.exempt_command("unblock", "it neither makes nor names a room")
rooms.exempt_command("unblock", "it names no room")
for name in ("block", "unblock"):
    first.exempt_command(name, "it changes something, so it does not only read")
    highest.exempt_command(name, "its answer has no list")
fit.exempt_command("block", "it only removes bookings")
overlap.exempt_command("block", "it only removes bookings")
follows.exempt_command("blocks", "it only reads")
tried.exempt_command("blocks", "it only reads, so no request becomes bookable by it")


def remove(room="blue"):
    return {"do": "remove_room", "room": room}


emptied = standing(
    "removed-room-leaves-nothing", "Everything that belongs to a room ends when the room is removed (see "
    "`remove-room`): its seats, gap, bookings, waiting requests and blocks, and also whatever a command added later "
    "gives a room. A new room under the same name has nothing of the old one. Numbers of bookings, series, waiting "
    "requests and blocks are not given again. A command that removes a room also removes, in the same way, every "
    "joined room it is a part of (see `join`). In the code, `Store.remove_room` does this.")


@emptied.case("remove_room", "add_room", "book", "set_gap", "block", "bookings", "waiting", "blocks", "free")
def a_new_room_of_the_name_starts_empty(run):
    answers = run([ADD, gap(30), BOOK, WAIT, block(), remove(), ADD | {"seats": 2}, LIST, waits(), blocks(), free(),
                   {"do": "rooms"}, gap(0), BOOK, WAIT, block()])
    assert answers[7:11] == [{"ok": True, "bookings": []}, requests(), closed(), stretches((0, 1440))]
    assert answers[11] == {"ok": True, "rooms": [{"room": "blue", "seats": 2}]}
    assert answers[12] == {"ok": True, "before": 0}
    assert answers[13]["booking"] == 2
    assert answers[14:] == [{"ok": True, "waiting": 2}, {"ok": True, "block": 2}]


@emptied.case("remove_room", "book_series", "move", "bookings")
def moved_and_series_bookings_go_with_their_room(run):
    red = {"room": "red"}
    answers = run([ADD, ADD | red, series(times=2), BOOK | red, moved("red", 700, 760), remove("red"), ADD | red,
                   LIST | red, LIST, series(times=1, start=700, end=800)])
    assert answers[7] == {"ok": True, "bookings": []}
    assert [b["booking"] for b in answers[8]["bookings"]] == [2]
    assert answers[9]["series"] == 2


for name in ("cancel", "cancel_series", "cancel_waiting", "unblock"):
    emptied.exempt_command(name, "it only ends something, so it gives a room nothing")
for name in ("rooms", "messages"):
    emptied.exempt_command(name, "it only reads; messages belong to persons and stay")
for name in ("set_hours", "set_quota"):
    emptied.exempt_command(name, "what it sets belongs to no room")


@shape.case("remove_room")
def remove_room_answer_has_exactly_these_fields(run):
    assert run([ADD, remove(), remove()])[1:] == [OK, refused("unknown_room")]


@names.case("remove_room")
def remove_room_does_not_trim_the_room(run):
    assert run([ADD, remove(" blue"), remove()])[1:] == [refused("unknown_room"), OK]


@rooms.case("remove_room", "book", "bookings")
def a_removed_room_does_not_exist(run):
    assert run([remove(), ADD, remove(), remove(), BOOK, LIST])[::3] == [refused("unknown_room")] * 2


@numbers.case("remove_room", "cancel")
def a_booking_of_a_removed_room_does_not_exist(run):
    assert run([ADD, BOOK, remove(), CANCEL])[-1] == refused("unknown_booking")


@gone.case("remove_room", "book_series", "cancel_series")
def a_series_of_a_removed_room_is_unknown(run):
    assert run([ADD, series(), remove(), ADD, stop()])[-1] == refused("unknown_series")


@gone_waiting.case("remove_room", "cancel_waiting")
def a_request_of_a_removed_room_is_unknown(run):
    assert run([ADD, BOOK, WAIT, remove(), ADD, drop()])[-1] == refused("unknown_waiting")


@gone_block.case("remove_room", "unblock")
def a_block_of_a_removed_room_is_unknown(run):
    assert run([ADD, block(), remove(), ADD, unblock()])[-1] == refused("unknown_block")


@told.case("remove_room", "messages")
def bookings_of_a_removed_room_are_told_as_cancelled_and_requests_are_not(run):
    answers = run([ADD, BOOK, WAIT | {"person": "bob"}, remove(), inbox(), inbox("bob")])
    assert answers[4] == received(message("booked"), message("cancelled"))
    assert answers[5] == received()


@in_turn.case("remove_room", "messages")
def removing_a_room_tells_in_the_order_of_the_booking_numbers(run):
    answers = run([ADD, at(700, 760), at(540, 600), remove(), inbox()])
    assert [(m["kind"], m["booking"]) for m in answers[-1]["messages"]] == [
        ("booked", 1), ("booked", 2), ("cancelled", 1), ("cancelled", 2)]


@tried.case("remove_room", "book", "set_quota")
def removing_a_room_frees_quota_for_requests_elsewhere(run):
    red = {"room": "red"}
    commands = [ADD, ADD | red, BOOK | red, BOOK | {"person": "bob"}, WAIT, quota(60), CANCEL | {"booking": 2}]
    assert booked(run, commands) == []
    assert booked(run, commands + [remove("red")]) == [(3, "ann")]


@follows.case("free", "remove_room", "add_room", "block")
def a_room_made_again_is_free_all_day(run):
    assert run([ADD, BOOK, block(), remove(), ADD, free()])[-1] == stretches((0, 1440))


unknown.exempt_command("remove_room", "it is a known command")
order.exempt_command("remove_room", "only one error, unknown_room, can apply to it")
for standing_one in (taken_names, seats):
    standing_one.exempt_command("remove_room", "it gives no room a name or seats")
for standing_one in (times, days):
    standing_one.exempt_command("remove_room", "it is given no time, day or week")
for standing_one in (overlap, fit, within, spaced, limited, blocked_time, minutes):
    standing_one.exempt_command("remove_room", "it puts no booking to a time; it only ends things")
first.exempt_command("remove_room", "it changes something, so it does not only read")
for standing_one in (highest, sizes):
    standing_one.exempt_command("remove_room", "its answer has no list")
before.exempt_command("remove_room", "its name does not begin with `set_`")


def swap(first=1, second=2):
    return {"do": "swap", "first": first, "second": second}


RED = {"room": "red"}
LATER = at(700, 760) | {"person": "bob"}


def places(run, commands, room="blue"):
    """The number and start of the bookings of the room after the commands."""
    return [(b["booking"], b["start"]) for b in run(commands + [LIST | {"room": room}])[-1]["bookings"]]


@shape.case("swap")
def swap_answers_minutes_and_a_refused_swap_changes_nothing(run):
    setup = [ADD, ADD | {"room": "tiny", "seats": 1}, BOOK | {"people": 2}, LATER | {"room": "tiny"}]
    looks = [LIST, LIST | {"room": "tiny"}, inbox()]
    answers = run(setup + looks + [swap(), swap(1, 1), swap(1, 9)] + looks)
    assert answers[7:10] == [refused("too_small"), refused("bad_value"), refused("unknown_booking")]
    assert answers[10:] == answers[4:7]
    assert run([ADD, BOOK, LATER, swap()])[-1] == {"ok": True, "minutes": 120}


@order.case("swap")
def swap_takes_the_earliest_error_of_both_bookings(run):
    setup = [ADD, ADD | {"room": "tiny", "seats": 1}, BOOK | {"people": 2}, LATER | {"room": "tiny"},
             HOURS | {"open": 600}]
    assert run(setup + [swap(9, 9), swap(1, 9), swap(), swap(2, 1)])[5:] == [
        refused(code) for code in ("bad_value", "unknown_booking", "too_small", "too_small")]


@order.case("swap", "set_hours", "set_quota")
def swap_errors_of_one_booking_do_not_hide_earlier_ones_of_the_other(run):
    week = 7 * 1440
    setup = [ADD, BOOK, at(week + 540, week + 660) | {"person": "bob"}, quota(60)]
    assert run(setup + [swap()])[-1] == refused("over_quota")
    hours = [HOURS | {"open": 600}]
    assert run(setup + hours + [swap(), swap(2, 1)])[-2:] == [refused("outside_hours")] * 2


@numbers.case("swap", "cancel")
def a_missing_or_cancelled_booking_cannot_be_swapped(run):
    answers = run([ADD, BOOK, LATER, swap(1, 3), swap(3, 1), CANCEL, swap()])
    assert [answers[i] for i in (3, 4, 6)] == [refused("unknown_booking")] * 3


@overlap.case("swap")
def swap_of_touching_bookings_of_different_lengths(run):
    setup = [ADD, BOOK, at(600, 700)]
    assert places(run, setup + [swap()]) == [(2, 540), (1, 600)]


@fit.case("swap")
def swap_to_a_room_too_small_is_refused(run):
    setup = [ADD, ADD | {"room": "red", "seats": 3}, BOOK | {"people": 3}, LATER | RED]
    assert run(setup + [swap()])[-1]["ok"]
    assert run(setup[:2] + [BOOK | {"people": 4}, LATER | RED, swap(2, 1)])[-1] == refused("too_small")


@within.case("swap", "set_hours")
def swap_must_lie_within_the_hours(run):
    assert run([ADD, BOOK, LATER, HOURS | {"open": 600}, swap()])[-1] == refused("outside_hours")


@spaced.case("swap", "set_gap")
def swap_ignores_the_old_places_but_keeps_the_gap(run):
    near = [ADD, BOOK, at(610, 670)]
    assert run(near + [gap(30), swap()])[-1] == refused("taken")
    assert run(near + [swap()])[-1]["ok"]
    others = [ADD, ADD | RED, BOOK, LATER | RED, at(610, 670) | RED, gap(30, "red")]
    assert run(others + [swap(1, 2)])[-1]["ok"]
    assert run(others + [at(520, 530), gap(30), swap(1, 2)])[-1] == refused("taken")


@minutes.case("swap")
def swap_answers_the_minutes_of_both_persons(run):
    answers = run([ADD, BOOK, at(700, 730) | {"person": "bob"}, at(800, 805) | {"person": "bob"},
                   at(900, 907) | {"person": "eve"}, swap()])
    assert answers[-1]["minutes"] == 95


@minutes.case("swap")
def swap_counts_one_person_once(run):
    assert run([ADD, BOOK, at(700, 730), swap()])[-1]["minutes"] == 90


@follows.case("free", "swap", "book")
def swap_leaves_the_same_times_taken(run):
    answers = run([ADD, BOOK, at(700, 730), free(), swap(), free()])
    assert answers[5] == answers[3]


@told.case("swap", "messages")
def swap_tells_each_person_of_their_move(run):
    answers = run([ADD, BOOK, LATER, swap(), swap(1, 1), inbox(), inbox("bob")])
    assert answers[5] == received(message("booked"), message("moved", start=700, end=760))
    assert answers[6] == received(message("booked", 2, start=700, end=760), message("moved", 2))


@in_turn.case("swap", "messages")
def swap_tells_in_the_order_of_the_booking_numbers(run):
    answers = run([ADD, BOOK, at(700, 760), swap(2, 1), inbox()])
    assert [(m["kind"], m["booking"]) for m in answers[-1]["messages"]] == [
        ("booked", 1), ("booked", 2), ("moved", 1), ("moved", 2)]


@limited.case("swap", "set_quota")
def swap_counts_both_bookings_at_their_new_times(run):
    week = 7 * 1440
    own = [ADD, BOOK, at(week + 540, week + 660), quota(0)]
    assert run(own + [swap()])[-1] == refused("over_quota")
    assert run(own + [quota(120), swap()])[-1]["ok"]
    assert run([ADD, BOOK, at(week + 540, week + 600), quota(60), swap()])[-1]["ok"]
    other = [ADD, BOOK, at(week + 540, week + 660) | {"person": "bob"}]
    assert run(other + [quota(120), swap()])[-1]["ok"]
    assert run(other + [quota(120), at(week, week + 1), swap()])[-1] == refused("over_quota")


@tried.case("swap", "set_quota")
def a_swap_that_frees_quota_lets_a_request_in(run):
    week = 7 * 1440
    commands = [ADD, BOOK, at(week + 540, week + 570) | {"person": "bob"}, at(800, 860) | {"person": "bob"},
                WAIT | {"person": "ann", "start": 800, "end": 860}, quota(90), {"do": "cancel", "booking": 3}]
    assert booked(run, commands) == [(1, "ann"), (2, "bob")]
    assert booked(run, commands + [swap()]) == [(2, "bob"), (4, "ann"), (1, "ann")]


@emptied.case("swap", "remove_room", "bookings")
def swapped_bookings_go_with_their_new_room(run):
    answers = run([ADD, ADD | RED, BOOK, LATER | RED, swap(), remove("red"), LIST, CANCEL, CANCEL | {"booking": 2}])
    assert [b["booking"] for b in answers[6]["bookings"]] == [2]
    assert answers[7] == refused("unknown_booking")
    assert answers[8] == OK


@gone.case("swap", "book_series", "cancel_series")
def a_swapped_booking_stays_in_its_series(run):
    commands = [ADD, series(times=1), LATER, swap()]
    assert booked(run, commands + [stop()]) == [(2, "bob")]


unknown.exempt_command("swap", "it is a known command")
names.exempt_command("swap", "it neither makes nor names a room")
taken_names.exempt_command("swap", "it gives no room a name")
rooms.exempt_command("swap", "it names no room, and the rooms of existing bookings exist")
times.exempt_command("swap", "it is given no time")
first.exempt_command("swap", "it changes something; its `first` is a booking number")
highest.exempt_command("swap", "its answer has no list")
seats.exempt_command("swap", "it is given no number of seats")
sizes.exempt_command("swap", "its answer has no list of rooms")
before.exempt_command("swap", "its name does not begin with `set_`")
days.exempt_command("swap", "it takes no `day` and no `week`")
gone_waiting.exempt_command("swap", "it refers to no waiting request")
gone_block.exempt_command("swap", "it refers to no block")
blocked_time.exempt_command("swap", "its new places are the old places of bookings, which no block overlaps unless they "
                            "started before now, and those cannot be swapped")


def find(people=1, minutes=60, day=0):
    return {"do": "find", "people": people, "minutes": minutes, "day": day}


def found(start, room="blue"):
    return {"ok": True, "room": room, "start": start}


@shape.case("find")
def find_answers_room_and_start_and_changes_nothing(run):
    answers = run([ADD, BOOK, LIST, inbox(), find(), find(people=9), LIST, inbox(), at(700, 760)])
    assert answers[4:6] == [found(0), refused("nothing_free")]
    assert answers[6:8] == answers[2:4]
    assert answers[8]["booking"] == 2


@order.case("find")
def find_bad_value_before_nothing_free(run):
    assert run([find(people=0), find(minutes=0), find(day=-1), find()]) == [
        refused("bad_value")] * 3 + [refused("nothing_free")]


@days.case("find")
def find_takes_a_day_that_can_be_left_out(run):
    without = {"do": "find", "people": 1, "minutes": 60}
    bad = [-1, 1.5, 1.0, "1", None]
    answers = run([ADD, without, find(day=3)] + [find(day=value) for value in bad])
    assert answers[1:3] == [found(0), found(3 * 1440)]
    assert answers[3:] == [refused("bad_value")] * len(bad)


@fit.case("find")
def find_answers_only_rooms_with_enough_seats(run):
    setup = [ADD | {"room": "tiny", "seats": 2}, ADD, BOOK | {"start": 0, "end": 60}]
    assert run(setup + [find(people=2), find(people=3), find(people=8), find(people=9)])[3:] == [
        found(0, "tiny"), found(60), found(60), refused("nothing_free")]


@follows.case("find", "set_hours", "book", "set_gap", "block")
def find_follows_the_rules_about_when(run):
    setup = [ADD, HOURS, at(540, 600), gap(15), block(700, 800)]
    answers = run(setup + [find(minutes=45), find(minutes=46), find(minutes=70), find(minutes=71), find(minutes=265),
                           find(minutes=266), at(615, 685)])
    assert answers[5:11] == [found(480), found(615), found(615), found(815), found(815), refused("nothing_free")]
    assert answers[11]["ok"]


@follows.case("find", "set_quota", "book")
def find_does_not_mind_quotas(run):
    assert run([ADD, BOOK, quota(0), find()])[-1] == found(0)


unknown.exempt_command("find", "it is a known command")
names.exempt_command("find", "it neither makes nor names a room")
taken_names.exempt_command("find", "it gives no room a name")
rooms.exempt_command("find", "it names no room")
numbers.exempt_command("find", "it refers to no booking")
gone.exempt_command("find", "it refers to no series")
gone_waiting.exempt_command("find", "it refers to no waiting request")
gone_block.exempt_command("find", "it refers to no block")
times.exempt_command("find", "it is given no time; its `minutes` is a length, ruled by `find`")
first.exempt_command("find", "it only reads, but its answer has no list")
highest.exempt_command("find", "its answer has no list")
sizes.exempt_command("find", "its answer has no list of rooms; which room it picks is ruled by `find`")
seats.exempt_command("find", "it is given no number of seats")
before.exempt_command("find", "its name does not begin with `set_`")
minutes.exempt_command("find", "it places no booking; its `minutes` is the length it is given")
for standing_one in (overlap, spaced, within, blocked_time):
    standing_one.exempt_command("find", "it only reads; its part is in `free-follows-the-booking-rules`")
limited.exempt_command("find", "it creates and moves no booking")
told.exempt_command("find", "it only reads")
in_turn.exempt_command("find", "it only reads")
tried.exempt_command("find", "it only reads, so no request becomes bookable by it")
emptied.exempt_command("find", "it only reads, so it gives a room nothing")


def join(name="hall", parts=("blue", "red")):
    return {"do": "join", "room": name, "parts": list(parts)}


def into(room, start=540, end=600):
    return at(start, end) | {"room": room}


# blue and red joined to hall, red and green to wing; hall and wing share red, blue and green share nothing
HALLS = [ADD, ADD | RED, ADD | {"room": "green"}, join(), join("wing", ("red", "green"))]


def accepted(run, commands):
    """Whether each of these commands, given after the halls are made, is accepted."""
    return [answer["ok"] for answer in run(HALLS + commands)[len(HALLS):]]


@shape.case("join", "add_room")
def join_answer_has_exactly_these_fields(run):
    assert run([ADD, ADD | RED, join(), join()])[2:] == [OK, refused("exists")]


@order.case("join")
def join_errors_come_in_order(run):
    answers = run([join(" ", ("x", "y")), join(parts=("x",)), join(parts=("x", "x")), join(parts=("x", "y")), *HALLS,
                   join(parts=("hall", "x")), join("blue", ("x", "red")), join("blue")])
    assert [answers[i] for i in (0, 1, 2, 3, 9, 10, 11)] == [refused(code) for code in (
        "bad_value", "bad_value", "bad_value", "unknown_room", "bad_value", "unknown_room", "exists")]


@names.case("join")
def joined_names_are_new_names_and_parts_are_not_trimmed(run):
    answers = run([ADD, ADD | RED, join("  "), join("a" * 13), join(parts=(" blue", "red")), join(" hall "),
                   join()])
    assert answers[2:] == [refused("bad_value")] * 2 + [refused("unknown_room"), OK, refused("exists")]


@taken_names.case("join")
def join_does_not_take_a_name_in_use(run):
    assert run([ADD, ADD | RED, join("blue"), join(), join()])[2:] == [refused("exists"), OK, refused("exists")]


@rooms.case("join")
def a_missing_part_is_refused(run):
    assert run([ADD, join()])[-1] == refused("unknown_room")


@fit.case("join", "book")
def a_joined_room_has_the_seats_of_its_parts(run):
    answers = run([ADD, ADD | RED | {"seats": 3}, join(), into("hall") | {"people": 12},
                   into("hall") | {"people": 11}, {"do": "rooms"}])
    assert answers[3] == refused("too_small")
    assert answers[4]["ok"]
    assert answers[5]["rooms"][0] == {"room": "hall", "seats": 11}


@follows.case("free", "join", "book", "block", "set_gap")
def rooms_in_the_way_are_not_free(run):
    answers = run(HALLS + [into("blue", 100, 200), block(300, 400, "green"), gap(10, "blue"), free(room="hall"),
                           free(room="wing"), free(room="red")])
    assert answers[-3:] == [stretches((0, 90), (210, 1440)), stretches((0, 300), (400, 1440)), stretches((0, 1440))]


@emptied.case("join", "remove_room", "add_room", "book", "bookings")
def a_removed_joined_room_leaves_nothing_and_its_parts_stay(run):
    answers = run(HALLS + [into("hall"), remove("hall"), join(), LIST | {"room": "hall"}, into("blue")])
    assert answers[-2] == {"ok": True, "bookings": []}
    assert answers[-1]["ok"]


in_way = standing(
    "rooms-in-each-others-way", "Whoever uses a joined room (see `join`) uses its parts, and the other way round. Two rooms are in each "
    "other's way when they are the same, when one is a part of the other, or when they are joined rooms with a "
    "part in common; other rooms are not (two parts of a joined room are not in each other's way). A booking or "
    "a block of one room counts for all rooms in its way, also towards joined rooms made after it: no command, "
    "also one added later, can put a booking there that overlaps it (`taken` or `blocked`), a new block cancels "
    "the overlapping bookings of all those rooms (except those started before now), and between two bookings, or "
    "a booking and a block, of two different rooms in each other's way the larger of their gaps is kept (see "
    "`room-gap`, `blocked-time`). Lists of what a room has (`bookings`, `waiting`, `blocks`) still hold only "
    "what was booked for exactly that room, and the booked minutes of `usage` follow their own rule (see `usage`). "
    "In the code, `Store.in_way` says which rooms these are; "
    "`Store.bookings_in_way` and `Store.blocks_in_way` give what counts.")


@in_way.case("join", "book")
def bookings_count_for_exactly_the_rooms_in_the_way(run):
    assert accepted(run, [into("blue"), into("hall"), into("wing"), into("red"), into("green")]) == [
        True, False, True, False, False]
    assert accepted(run, [into("hall"), into("blue"), into("red"), into("wing"), into("green")]) == [
        True, False, False, False, True]


@in_way.case("join", "book")
def bookings_made_before_the_joining_count(run):
    answers = run([ADD, ADD | RED, into("blue"), into("red"), join(), into("hall"), into("hall", 600, 660)])
    assert [a["ok"] for a in answers[2:]] == [True, True, True, False, True]


@in_way.case("set_gap", "book")
def the_larger_gap_is_kept_between_two_rooms(run):
    for wide in ("blue", "hall"):
        for first, then in (("blue", "hall"), ("hall", "blue")):
            answers = run(HALLS + [gap(30, wide), into(first), into(then, 629, 700), into(then, 630, 700),
                                   into(then, 450, 511), into(then, 450, 510)])
            assert [a["ok"] for a in answers[-4:]] == [False, True, False, True]


@in_way.case("move", "book")
def a_move_keeps_out_of_rooms_in_the_way(run):
    answers = run(HALLS + [into("blue"), into("green", 700, 760), moved("hall", booking=2), moved("wing", booking=2),
                           moved("hall", booking=1),
                           moved("hall", 800, 860, booking=1)])
    assert [a["ok"] for a in answers[-4:]] == [False, True, False, True]


@in_way.case("book_series")
def a_series_keeps_out_of_rooms_in_the_way(run):
    assert accepted(run, [into("blue", 7 * 1440 + 540, 7 * 1440 + 600), series(room="hall")]) == [True, False]


@in_way.case("swap", "set_gap")
def a_swap_keeps_the_larger_gap_between_rooms_in_the_way(run):
    commands = [into("hall"), into("blue", 610, 670)]
    assert accepted(run, commands + [swap()]) == [True, True, True]
    assert accepted(run, commands + [gap(30, "hall"), swap()])[-1] is False


@in_way.case("block", "book", "bookings", "messages")
def a_block_cancels_and_closes_all_rooms_in_the_way(run):
    all_rooms = [into(room) for room in ("blue", "green")] + [into("hall", 700, 760), into("wing", 800, 860)]
    looks = [LIST | {"room": room} for room in ("blue", "green", "hall", "wing")]
    answers = run(HALLS + all_rooms + [block(0, 1440, "hall")] + looks + [inbox(), into("hall"), into("wing"), into("red")])
    assert [len(a["bookings"]) for a in answers[-8:-4]] == [0, 1, 0, 0]
    assert [m["booking"] for m in answers[-4]["messages"] if m["kind"] == "cancelled"] == [1, 3, 4]
    assert [a["error"] for a in answers[-3:-1]] == ["blocked"] * 2
    assert answers[-1]["error"] == "blocked"


@in_way.case("block", "book", "set_gap")
def the_larger_gap_is_kept_from_blocks_of_rooms_in_the_way(run):
    for room in ("blue", "hall"):
        answers = run(HALLS + [gap(30, room), block(600, 720, "blue"), into("hall", 540, 571), into("hall", 540, 570)])
        assert answers[-2] == refused("blocked")
        assert answers[-1]["ok"]


@in_way.case("block", "blocks", "bookings", "waiting", "book")
def lists_hold_only_what_is_of_exactly_that_room(run):
    answers = run(HALLS + [into("hall"), WAIT | {"room": "blue"}, block(700, 800, "hall"), LIST, blocks(),
                           waits("hall"), waits(), blocks("hall")])
    assert answers[-5:] == [{"ok": True, "bookings": []}, closed(), requests(), requests((1, 540, 600, "ann", 1)),
                            closed((1, 700, 800))]


@in_way.case("cancel", "book", "bookings")
def a_request_waits_while_a_room_in_the_way_is_taken(run):
    commands = HALLS + [into("blue"), WAIT | {"room": "hall"}]
    assert places(run, commands, "hall") == []
    assert places(run, commands + [CANCEL], "hall") == [(2, 540)]


@in_way.case("find")
def find_passes_over_rooms_in_the_way(run):
    answers = run(HALLS + [into("blue", 0, 100), find(people=9)])
    assert answers[-1] == found(0, "wing")


@in_way.case("free", "block")
def free_sees_blocks_of_rooms_in_the_way(run):
    assert run(HALLS + [block(0, 100, "wing"), free(room="hall")])[-1] == stretches((100, 1440))


@in_way.case("remove_room", "join", "book", "messages")
def removing_a_part_removes_every_joined_room_of_it(run):
    answers = run(HALLS + [into("hall"), into("wing", 700, 760), into("green", 540, 600), WAIT | {"room": "blue"},
                           remove("red"), {"do": "rooms"}, inbox()])
    assert [r["room"] for r in answers[-2]["rooms"]] == ["blue", "green"]
    assert [(m["kind"], m["booking"]) for m in answers[-1]["messages"]][3:] == [
        ("cancelled", 1), ("cancelled", 2), ("booked", 4)]


for name, reason in (
        ("add_room", "a new room is in no other room's way"),
        ("cancel_series", "it only removes bookings"), ("cancel_waiting", "it only ends a request"),
        ("unblock", "it only ends a block"), ("rooms", "it lists all rooms, joined or not"),
        ("set_hours", "the hours hold for all rooms alike"), ("set_quota", "a quota belongs to a person")):
    in_way.exempt_command(name, reason)

unknown.exempt_command("join", "it is a known command")
for standing_one in (times, days):
    standing_one.exempt_command("join", "it is given no time, day or week")
numbers.exempt_command("join", "it refers to no booking")
gone.exempt_command("join", "it refers to no series")
gone_waiting.exempt_command("join", "it refers to no waiting request")
gone_block.exempt_command("join", "it refers to no block")
seats.exempt_command("join", "it is given no number of seats; the seats of the joined room are ruled by `join`")
for standing_one in (highest, sizes):
    standing_one.exempt_command("join", "its answer has no list")
first.exempt_command("join", "it changes something, so it does not only read")
before.exempt_command("join", "its name does not begin with `set_`")
for standing_one in (overlap, spaced, within, limited, blocked_time, minutes):
    standing_one.exempt_command("join", "it puts no booking to a time; it only adds a room")
for standing_one in (told, in_turn):
    standing_one.exempt_command("join", "it creates, moves and ends no booking")
tried.exempt_command("join", "it only adds a room, which makes no waiting request bookable")


def now(time):
    return {"do": "now", "time": time}


def past_block_setup():
    return [ADD, BOOK, at(700, 760), now(600)]


@order.case("cancel", "now")
def a_started_booking_is_past_only_if_it_exists(run):
    assert run([ADD, BOOK, now(600), CANCEL | {"booking": 2}, CANCEL])[-2:] == [
        refused("unknown_booking"), refused("past")]


@order.case("book", "move", "set_hours")
def past_stands_before_too_small_and_the_later_errors(run):
    answers = run([ADD, BOOK, HOURS | {"open": 600}, now(600), BOOK | {"people": 9}, BOOK | {"room": "red"},
                   moved("blue", 700, 760) | {"booking": 9}, moved("blue", 540, 600),
                   BOOK | {"wait": True}])
    assert answers[4:] == [refused(code) for code in ("past", "unknown_room", "unknown_booking", "past", "past")]


order.exempt_command("now", "only one error, bad_value, can apply to it")


nothing_past = standing(
    "nothing-in-the-past", "Nothing can be booked, moved or blocked to a time that starts before now (see `now`): a "
    "command, also one added later, that would put a booking (a new or an existing one) or a block to a `start` less "
    "than the present time is refused with `past`, also a `book` with `wait`. A `start` equal to now is allowed. In the "
    "code, `check_not_past` does this.")


@nothing_past.case("book", "now")
def nothing_is_booked_before_now(run):
    answers = run([ADD, now(600), at(599, 660), at(599, 660) | {"wait": True}, at(600, 660)])
    assert answers[2:4] == [refused("past")] * 2
    assert answers[4]["ok"]


@nothing_past.case("book_series", "now")
def a_series_starting_in_the_past_is_refused_whole(run):
    answers = run([ADD, now(541), series(), LIST, series(start=541)])
    assert answers[2] == refused("past")
    assert answers[3] == {"ok": True, "bookings": []}
    assert answers[4]["ok"]


@nothing_past.case("move", "now")
def nothing_is_moved_before_now(run):
    answers = run([ADD, at(700, 760), now(600), moved(start=599, end=650), moved(start=600, end=650)])
    assert answers[3] == refused("past")
    assert answers[4]["ok"]


@nothing_past.case("swap", "now")
def a_swap_puts_nothing_before_now(run):
    assert run(past_block_setup() + [swap(2, 1)])[-1] == refused("past")


@nothing_past.case("block", "now")
def nothing_is_blocked_before_now(run):
    answers = run([ADD, now(600), block(599, 700), blocks(), block(600, 700)])
    assert answers[2:4] == [refused("past"), closed()]
    assert answers[4]["ok"]


@nothing_past.case("free", "find", "now")
def the_past_is_not_free(run):
    answers = run([ADD, now(1500), free(), free(1), find(), find(day=1)])
    assert answers[2:] == [stretches(), stretches((1500, 2880)), refused("nothing_free"), found(1500)]


for name, reason in (
        ("add_room", "it puts nothing to a time"), ("join", "it puts nothing to a time"),
        ("set_hours", "it puts nothing to a time"), ("set_gap", "it puts nothing to a time"),
        ("set_quota", "it puts nothing to a time"), ("now", "it sets the present time and puts nothing to a time"),
        ("cancel", "it only ends a booking"), ("cancel_series", "it only ends bookings"),
        ("cancel_waiting", "it only ends a request"), ("unblock", "it only ends a block"),
        ("remove_room", "it only ends things"), ("bookings", "it only reads"), ("rooms", "it only reads"),
        ("messages", "it only reads"), ("waiting", "it only reads"), ("blocks", "it only reads")):
    nothing_past.exempt_command(name, reason)


stay = standing(
    "started-bookings-stay", "A booking that started before now (`start` less than the present time, also when it has "
    "not ended) can no longer be cancelled, moved or swapped: a command, also one added later, asked to do so is "
    "refused with `past` (see `error-order`). `cancel_series`, `block` and `now` (see `confirm-in-time`) leave such bookings as they are, "
    "and `cancel_series` and `block` do not count them; a series that has only such bookings left is `unknown_series`. `remove_room` removes them without a "
    "message. A booking that starts exactly now is not yet started. They are otherwise bookings like all others: they "
    "are listed, take their time and count for quotas and `minutes`.")


@stay.case("cancel", "now")
def a_started_booking_cannot_be_cancelled(run):
    assert run([ADD, BOOK, now(541), CANCEL])[-1] == refused("past")
    assert run([ADD, BOOK, now(540), CANCEL])[-1] == OK


@stay.case("move", "swap", "now")
def a_started_booking_cannot_be_moved_or_swapped(run):
    answers = run(past_block_setup() + [moved(start=800, end=860), swap(), swap(2, 1), LIST])
    assert answers[4:7] == [refused("past")] * 3
    assert [(b["booking"], b["start"]) for b in answers[7]["bookings"]] == [(1, 540), (2, 700)]


@stay.case("cancel_series", "now", "messages")
def cancel_series_leaves_started_bookings(run):
    answers = run([ADD, series(times=2), now(600), stop(), stop(), LIST, inbox()])
    assert answers[3:5] == [{"ok": True, "cancelled": 1}, refused("unknown_series")]
    assert [b["booking"] for b in answers[5]["bookings"]] == [1]
    assert [m["booking"] for m in answers[6]["messages"] if m["kind"] == "cancelled"] == [2]


@stay.case("block", "now", "messages")
def a_block_leaves_started_bookings(run):
    answers = run([ADD, at(540, 660), at(660, 720), now(600), block(600, 700), LIST, inbox()])
    assert answers[4] == {"ok": True, "block": 1}
    assert [b["booking"] for b in answers[5]["bookings"]] == [1]
    assert [m["booking"] for m in answers[6]["messages"] if m["kind"] == "cancelled"] == [2]


@stay.case("remove_room", "now", "messages")
def remove_room_removes_started_bookings_silently(run):
    answers = run(past_block_setup() + [remove(), inbox(), ADD, LIST])
    assert [(m["kind"], m["booking"]) for m in answers[5]["messages"]] == [
        ("booked", 1), ("booked", 2), ("cancelled", 2)]
    assert answers[7] == {"ok": True, "bookings": []}


for name, reason in (
        ("add_room", "it changes no booking"), ("join", "it changes no booking"), ("book", "it only makes new bookings"),
        ("book_series", "it only makes new bookings"), ("set_hours", "it changes no booking"),
        ("set_gap", "it changes no booking"), ("set_quota", "it changes no booking"),
        ("set_confirm", "it changes no booking"), ("cancel_waiting", "it only ends a request"),
        ("unblock", "it only ends a block"), ("bookings", "it only reads"), ("rooms", "it only reads"),
        ("free", "it only reads"), ("find", "it only reads"), ("messages", "it only reads"),
        ("waiting", "it only reads"), ("blocks", "it only reads")):
    stay.exempt_command(name, reason)


# the standing statements about `now`
@shape.case("now")
def now_answers_nothing_more_and_a_refused_one_changes_nothing(run):
    assert run([now(600), now(599), now(600)]) == [OK, refused("bad_value"), OK]


@days.case("free", "find", "now")
def a_day_left_out_is_the_present_one(run):
    answers = run([ADD, now(2 * 1440 + 100), {"do": "free", "room": "blue"}, {"do": "find", "people": 1, "minutes": 60}])
    assert answers[2:] == [stretches((2980, 4320)), found(2980)]


@gone.case("now", "book_series", "cancel_series")
def a_series_with_only_started_bookings_is_unknown(run):
    assert run([ADD, series(times=2), now(20000), stop()])[-1] == refused("unknown_series")


@gone_waiting.case("now", "cancel_waiting", "book")
def a_request_whose_start_passed_is_unknown(run):
    assert run([ADD, BOOK, WAIT, now(541), drop()])[-1] == refused("unknown_waiting")


for standing_one, reason in (
        (unknown, "it is a known command"), (names, "it neither makes nor names a room"),
        (taken_names, "it gives no room a name"), (rooms, "it names no room"), (numbers, "it refers to no booking"),
        (times, "its `time` is the present time, not that of a booking; it is ruled by `now`"),
        (overlap, "it puts no booking to a time"), (first, "it changes something, so it does not only read"),
        (highest, "its answer has no list"), (seats, "it is given no number of seats"),
        (fit, "it puts no booking to a time"), (sizes, "its answer has no list of rooms"),
        (within, "it puts no booking to a time"), (before, "its name does not begin with `set_`"),
        (minutes, "it places no booking"), (spaced, "it puts no booking to a time"),
        (limited, "it creates and moves no booking"),
        (blocked_time, "it puts no booking to a time"), (gone_block, "it refers to no block"),
        (emptied, "it gives a room nothing"), (in_way, "the present time holds for all rooms alike")):
    standing_one.exempt_command("now", reason)


def confirm(booking=1):
    return {"do": "confirm", "booking": booking}


def set_confirm(minutes):
    return {"do": "set_confirm", "minutes": minutes}


confirm_again = standing(
    "confirm-again", "A new booking, however it is made (also from a waiting request), is not confirmed. A confirmed "
    "booking stays confirmed as long as it keeps its room, `start` and `end`; a command, also one added later, that "
    "gives it another room, start or end makes it not confirmed, so it must be confirmed again (see `confirm`). A "
    "command that leaves all three as they are (such as a `move` to its own place, or a refused command) leaves it "
    "confirmed, and so does a change of any setting. In the code, `Store.change_bookings` does this (see "
    "`Store.as_kept`).")


def left(run, commands, room="blue"):
    """The numbers of the bookings of the room that survive a `now` which asks for all to be confirmed."""
    answers = run(commands + [set_confirm(100000), now(0), LIST | {"room": room}])
    return [b["booking"] for b in answers[-1]["bookings"]]


@confirm_again.case("move", "confirm")
def a_move_to_a_new_place_or_time_must_be_confirmed_again(run):
    setup = [ADD, ADD | RED, BOOK, confirm()]
    assert left(run, setup) == [1]
    assert left(run, setup + [moved()]) == [1]
    assert left(run, setup + [moved(end=540)]) == [1]
    assert left(run, setup + [moved(start=541)]) == []
    assert left(run, setup + [moved(end=601)]) == []
    assert left(run, setup + [moved("red")], "red") == []
    assert left(run, setup + [moved(start=700, end=760), confirm()]) == [1]


@confirm_again.case("swap", "confirm")
def both_swapped_bookings_must_be_confirmed_again(run):
    setup = [ADD, BOOK, LATER, confirm(), confirm(2)]
    assert left(run, setup) == [1, 2]
    assert left(run, setup + [swap()]) == []


@confirm_again.case("book", "book_series", "cancel")
def new_bookings_are_not_confirmed(run):
    assert left(run, [ADD, BOOK]) == []
    assert left(run, [ADD, series()]) == []
    assert left(run, [ADD, BOOK, confirm(), WAIT, CANCEL]) == []


@confirm_again.case("set_confirm", "set_gap", "set_hours", "set_quota", "confirm")
def settings_leave_a_booking_confirmed(run):
    setup = [ADD, BOOK, confirm(), set_confirm(5), set_confirm(None), gap(30), HOURS | {"open": 600}, quota(0)]
    assert left(run, setup) == [1]


for name in ("add_room", "join"):
    confirm_again.exempt_command(name, "it only adds a room")
for name in ("cancel_series", "cancel_waiting", "unblock", "block", "remove_room", "now"):
    confirm_again.exempt_command(name, "it gives no booking a place or time; it at most ends things")
for name in ("bookings", "rooms", "free", "find", "messages", "waiting", "blocks"):
    confirm_again.exempt_command(name, "it only reads")


@shape.case("confirm", "set_confirm")
def confirming_answers_have_exactly_these_fields(run):
    assert run([ADD, BOOK, confirm(), confirm(), confirm(2), set_confirm(120), set_confirm(0), set_confirm(None)])[2:] == [
        OK, OK, refused("unknown_booking"), {"ok": True, "before": None}, refused("bad_value"),
        {"ok": True, "before": 120}]


@before.case("set_confirm")
def set_confirm_answers_the_minutes_before(run):
    assert run([set_confirm(120), set_confirm(30)])[-1] == {"ok": True, "before": 120}


@order.case("confirm", "now")
def confirm_unknown_booking_before_past(run):
    assert run([ADD, BOOK, now(541), confirm(2), confirm()])[-2:] == [refused("unknown_booking"), refused("past")]


order.exempt_command("set_confirm", "only one error, bad_value, can apply to it")


@numbers.case("confirm", "now", "set_confirm", "cancel")
def a_booking_cancelled_for_want_of_confirmation_does_not_exist(run):
    assert run([confirm(), ADD, BOOK, set_confirm(1000), now(0), confirm(), CANCEL])[::5] == [
        refused("unknown_booking")] * 2
    assert run([ADD, BOOK, set_confirm(1000), now(0), CANCEL])[-1] == refused("unknown_booking")


@stay.case("confirm", "now")
def a_started_booking_cannot_be_confirmed(run):
    assert run([ADD, BOOK, now(541), confirm()])[-1] == refused("past")
    assert run([ADD, BOOK, now(540), confirm()])[-1] == OK


@stay.case("now", "set_confirm", "bookings")
def now_does_not_cancel_started_bookings(run):
    answers = run([ADD, BOOK, at(700, 760), set_confirm(1000), now(541), LIST])
    assert [b["booking"] for b in answers[-1]["bookings"]] == [1]


@told.case("now", "set_confirm", "messages")
def a_booking_not_confirmed_in_time_is_told_as_cancelled(run):
    answers = run([ADD, BOOK, set_confirm(600), now(0), inbox()])
    assert answers[-1] == received(message("booked"), message("cancelled"))


@told.case("confirm", "messages")
def confirming_sends_no_message(run):
    assert run([ADD, BOOK, confirm(), confirm(), inbox()])[-1] == received(message("booked"))


@in_turn.case("now", "set_confirm", "messages")
def now_tells_in_the_order_of_the_booking_numbers(run):
    answers = run([ADD, at(700, 760), at(540, 600), set_confirm(1000), now(0), inbox()])
    assert [(m["kind"], m["booking"]) for m in answers[-1]["messages"]] == [
        ("booked", 1), ("booked", 2), ("cancelled", 1), ("cancelled", 2)]


@tried.case("now", "set_confirm", "book")
def a_request_takes_the_time_of_a_booking_not_confirmed(run):
    commands = [ADD, BOOK, WAIT | {"person": "bob"}, set_confirm(600), now(0)]
    assert booked(run, commands) == [(2, "bob")]


@tried.case("confirm", "set_confirm")
def confirming_and_setting_leave_requests_waiting(run):
    commands = [ADD, BOOK, WAIT | {"person": "bob"}, confirm(), set_confirm(600), now(0)]
    assert booked(run, commands) == [(1, "ann")]


@follows.case("free", "now", "set_confirm")
def now_gives_back_the_time_of_bookings_not_confirmed(run):
    assert run([ADD, BOOK, set_confirm(600), now(0), free()])[-1] == stretches((0, 1440))


@follows.case("free", "set_confirm", "confirm", "book")
def the_need_to_confirm_does_not_change_what_can_be_booked(run):
    answers = run([ADD, set_confirm(100000), free(), BOOK, confirm(), free()])
    assert answers[2] == stretches((0, 1440))
    assert answers[3]["ok"]
    assert answers[5] == stretches((0, 540), (600, 1440))


for standing_one, reason in (
        (unknown, "it is a known command"), (names, "it neither makes nor names a room"),
        (taken_names, "it gives no room a name"), (rooms, "it names no room"),
        (times, "it is given no time; `minutes` of `set_confirm` is a length, ruled by `set-confirm`"),
        (overlap, "it puts no booking to a time"), (first, "it changes something, so it does not only read"),
        (highest, "its answer has no list"), (seats, "it is given no number of seats"),
        (fit, "it puts no booking to a time"), (sizes, "its answer has no list of rooms"),
        (within, "it puts no booking to a time"), (days, "it takes no `day` and no `week`"),
        (minutes, "it places no booking"), (spaced, "it puts no booking to a time"),
        (limited, "it creates and moves no booking"), (blocked_time, "it puts no booking to a time"),
        (nothing_past, "it puts nothing to a time"), (gone, "it refers to no series"),
        (gone_waiting, "it refers to no waiting request"), (gone_block, "it refers to no block"),
        (emptied, "it gives a room nothing; a confirmation belongs to its booking and ends with it"),
        (in_way, "confirmation and its setting do not depend on rooms")):
    for name in ("confirm", "set_confirm"):
        standing_one.exempt_command(name, reason)

before.exempt_command("confirm", "its name does not begin with `set_`")
numbers.exempt_command("set_confirm", "it refers to no booking")
told.exempt_command("set_confirm", "it creates, moves and ends no booking")
in_turn.exempt_command("confirm", "it changes only one booking and sends no message")


def usage(week=0):
    return {"do": "usage", "week": week}


def used(**minutes):
    """The answer of `usage` with these rooms in this order."""
    return {"ok": True, "rooms": [{"room": name, "minutes": number} for name, number in minutes.items()]}


@shape.case("usage")
def usage_answer_has_exactly_these_fields(run):
    assert run([usage(), ADD, BOOK, usage(), usage(-1)]) == [
        used(), OK, {"ok": True, "booking": 1, "minutes": 60}, used(blue=60), refused("bad_value")]


@first.case("usage")
def first_shortens_the_usage_list(run):
    answers = run([ADD, ADD | {"room": "red", "seats": 12}, BOOK, usage() | {"first": 1}, usage() | {"first": 9},
                   usage() | {"first": 0}])
    assert answers[3:] == [used(red=0), used(red=0, blue=60), refused("bad_value")]


@sizes.case("usage")
def usage_lists_rooms_in_the_room_order(run):
    add = [ADD | {"room": name, "seats": number} for name, number in (("a", 2), ("c", 4), ("b", 4), ("Z", 4))]
    answers = run(add + [usage(), usage() | {"first": 2}])
    assert [entry["room"] for entry in answers[-2]["rooms"]] == ["Z", "b", "c", "a"]
    assert [entry["room"] for entry in answers[-1]["rooms"]] == ["Z", "b"]


@days.case("usage", "now", "book")
def the_week_can_be_left_out_and_must_be_a_whole_number(run):
    week = 7 * 1440
    bad = [-1, 1.5, 1.0, "1", None]
    answers = run([ADD, at(week + 540, week + 570), {"do": "usage"}, now(week - 1), {"do": "usage"}, now(week),
                   {"do": "usage"}] + [usage(value) for value in bad])
    assert [answers[i] for i in (2, 4, 6)] == [used(blue=0), used(blue=0), used(blue=30)]
    assert answers[7:] == [refused("bad_value")] * len(bad)


@emptied.case("usage", "remove_room", "add_room", "book")
def a_room_made_again_has_no_booked_minutes(run):
    assert run([ADD, BOOK, remove(), ADD, usage()])[-1] == used(blue=0)


@in_way.case("usage", "join", "book")
def usage_counts_joined_bookings_for_the_parts_but_not_the_other_way(run):
    answers = run(HALLS + [into("blue", 0, 10), into("hall", 100, 120), into("wing", 200, 230), usage()])
    assert {r["room"]: r["minutes"] for r in answers[-1]["rooms"]} == {
        "blue": 30, "red": 50, "green": 30, "hall": 20, "wing": 30}


for standing_one, reason in (
        (unknown, "it is a known command"), (order, "only one error, bad_value, can apply to it"),
        (names, "it neither makes nor names a room"), (taken_names, "it gives no room a name"),
        (rooms, "it names no room"), (numbers, "it refers to no booking"),
        (times, "it is given no time of a booking; `week` is ruled by `day-and-week`"), (overlap, "it only reads"),
        (highest, "its entries have no number; their order is that of `room-list-order`"),
        (seats, "it is given no number of seats"), (fit, "it only reads"), (within, "it only reads"),
        (before, "its name does not begin with `set_`"),
        (minutes, "it places no booking; its `minutes` are those of each room"), (spaced, "it only reads"),
        (follows, "it only reads"), (told, "it only reads"), (in_turn, "it only reads"),
        (gone, "it refers to no series"), (limited, "it only reads"), (gone_waiting, "it refers to no waiting request"),
        (tried, "it only reads, so no request becomes bookable by it"), (blocked_time, "it only reads"),
        (gone_block, "it refers to no block"), (nothing_past, "it puts nothing to a time"), (stay, "it only reads"),
        (confirm_again, "it only reads")):
    standing_one.exempt_command("usage", reason)


def rename(person="ann", name="anna"):
    return {"do": "rename_person", "person": person, "name": name}


everywhere = standing(
    "renamed-everywhere", "A person is known only by their name, and `rename_person` changes it everywhere: whatever "
    "is kept under a person's name (bookings, waiting requests, messages, quota, and also whatever a command added "
    "later keeps for a person) is under the new name afterwards, and nothing is left under the old one. A later "
    "requirement that keeps something new for a person must say what happens when two persons become one. In the "
    "code, `Store.rename_person` does this.")


@everywhere.case("rename_person", "book", "book_series", "bookings", "waiting", "messages", "set_quota")
def all_that_a_person_has_goes_to_the_new_name(run):
    answers = run([ADD, series(times=2), WAIT, quota(500), rename(), LIST, waits(), inbox("anna"), inbox(),
                   quota(None, "anna"), quota(None)])
    assert [b["person"] for b in answers[5]["bookings"]] == ["anna", "anna"]
    assert answers[6] == requests((1, 540, 600, "anna", 1))
    assert len(answers[7]["messages"]) == 2
    assert answers[8] == received()
    assert [a["before"] for a in answers[9:]] == [500, None]


@shape.case("rename_person")
def rename_answers_nothing_more(run):
    assert run([rename(), ADD, BOOK, rename()])[::3] == [OK, OK]


@told.case("rename_person", "messages")
def renaming_sends_no_message(run):
    assert run([ADD, BOOK, rename(), inbox("anna")])[-1] == received(message("booked"))


@first.case("messages", "rename_person")
def first_counts_on_the_merged_message_list(run):
    other = at(700, 760) | {"person": "anna"}
    answers = run([ADD, other, BOOK, rename(), inbox("anna") | {"first": 1}])
    assert answers[-1] == received(message("booked", start=700, end=760))


@stay.case("rename_person", "now", "bookings")
def a_started_booking_is_renamed_too(run):
    answers = run([ADD, BOOK, now(541), rename(), LIST])
    assert [b["person"] for b in answers[-1]["bookings"]] == ["anna"]


@confirm_again.case("rename_person", "confirm")
def renaming_leaves_a_booking_confirmed(run):
    assert left(run, [ADD, BOOK, confirm(), rename()]) == [1]


@tried.case("rename_person", "set_quota", "cancel")
def the_quota_of_the_new_name_can_let_a_request_in(run):
    commands = [ADD, BOOK | {"person": "bob"}, at(700, 760), WAIT, quota(60), CANCEL, quota(600, "anna")]
    assert booked(run, commands) == [(2, "ann")]
    assert booked(run, commands + [rename()]) == [(3, "anna"), (2, "anna")]


@gone_waiting.case("rename_person", "cancel_waiting")
def a_renamed_request_keeps_its_number(run):
    answers = run([ADD, BOOK, WAIT, rename(), drop(), drop()])
    assert answers[-2:] == [OK, refused("unknown_waiting")]


@gone.case("rename_person", "book_series", "cancel_series")
def a_renamed_series_can_still_be_cancelled(run):
    assert run([ADD, series(), rename(), stop()])[-1] == {"ok": True, "cancelled": 3}


for standing_one, reason in (
        (unknown, "it is a known command"), (order, "no error can apply to it"),
        (names, "it neither makes nor names a room; person names are not trimmed, see `rename-person`"),
        (taken_names, "it gives no room a name"), (rooms, "it names no room"), (numbers, "it refers to no booking"),
        (times, "it is given no time"), (overlap, "it puts no booking to a time"),
        (highest, "its answer has no list"), (seats, "it is given no number of seats"),
        (fit, "it puts no booking to a time"), (sizes, "its answer has no list of rooms"),
        (within, "it puts no booking to a time"), (before, "its name does not begin with `set_`"),
        (days, "it takes no `day` and no `week`"), (minutes, "it places no booking"),
        (spaced, "it puts no booking to a time"), (follows, "it changes no time, and persons do not count"),
        (in_turn, "it creates, moves and ends no booking"),
        (limited, "it creates and moves no booking; a merged person may be above the quota, see `rename-person`"),
        (blocked_time, "it puts no booking to a time"), (gone_block, "it refers to no block"),
        (emptied, "it gives a room nothing"), (in_way, "names of persons do not depend on rooms"),
        (nothing_past, "it puts nothing to a time")):
    standing_one.exempt_command("rename_person", reason)

for name in ("add_room", "join", "set_hours", "set_gap", "set_confirm", "now", "block", "unblock", "blocks", "rooms",
             "free", "find", "usage"):
    everywhere.exempt_command(name, "it keeps and answers nothing under a person's name")
for name in ("remove_room", "move", "swap", "cancel", "cancel_series", "cancel_waiting", "confirm"):
    everywhere.exempt_command(name, "it keeps the person of what it changes or ends, and names no person")


def plan(day=0):
    return {"do": "plan", "day": day}


def plan_of(run, commands, *fields):
    """These fields of every booking that `plan` lists after the commands."""
    return [tuple(entry[name] for name in fields) for entry in run(commands + [plan()])[-1]["bookings"]]


@shape.case("plan")
def plan_answer_has_exactly_these_fields(run):
    entry = {"booking": 1, "room": "blue", "start": 540, "end": 600, "person": "ann", "people": 1, "confirmed": False}
    assert run([plan(), ADD, BOOK, plan(), plan(-1)]) == [
        {"ok": True, "bookings": []}, OK, {"ok": True, "booking": 1, "minutes": 60},
        {"ok": True, "bookings": [entry]}, refused("bad_value")]


@days.case("plan", "now", "book")
def the_plan_day_can_be_left_out_and_must_be_a_whole_number(run):
    bad = [-1, 1.5, 1.0, "1", None]
    answers = run([ADD, at(1980, 2040), {"do": "plan"}, now(1440), {"do": "plan"}] + [plan(value) for value in bad])
    assert answers[2]["bookings"] == []
    assert [b["booking"] for b in answers[4]["bookings"]] == [1]
    assert answers[5:] == [refused("bad_value")] * len(bad)


@first.case("plan")
def first_shortens_the_plan(run):
    answers = run([ADD, at(700, 760), BOOK, plan() | {"first": 1}, plan() | {"first": 9}, plan() | {"first": 0}])
    assert [[b["booking"] for b in a["bookings"]] for a in answers[3:5]] == [[2], [2, 1]]
    assert answers[-1] == refused("bad_value")


@sizes.case("plan")
def equal_starts_in_the_plan_follow_the_room_order(run):
    rooms_of = (("a", 2), ("c", 4), ("b", 4), ("Z", 4))
    commands = [ADD | {"room": name, "seats": number} for name, number in rooms_of]
    commands += [BOOK | {"room": name} for name, _ in rooms_of]
    assert plan_of(run, commands, "room") == [("Z",), ("b",), ("c",), ("a",)]


@confirm_again.case("plan", "confirm", "move")
def the_plan_shows_whether_a_booking_is_confirmed(run):
    confirmed = [ADD, BOOK, confirm()]
    assert plan_of(run, confirmed, "confirmed") == [(True,)]
    assert plan_of(run, confirmed + [moved(start=600, end=660)], "confirmed") == [(False,)]


@stay.case("plan", "now")
def started_bookings_stay_in_the_plan(run):
    assert plan_of(run, [ADD, BOOK, now(1000)], "booking") == [(1,)]


@everywhere.case("plan", "rename_person")
def the_plan_shows_the_new_name(run):
    assert plan_of(run, [ADD, BOOK, rename()], "person") == [("anna",)]


@emptied.case("plan", "remove_room", "add_room", "book")
def a_removed_room_leaves_nothing_in_the_plan(run):
    assert plan_of(run, [ADD, BOOK, remove(), ADD], "booking") == []
    assert plan_of(run, [ADD, BOOK, now(1000), remove(), ADD], "booking") == []


@in_way.case("plan", "join", "book")
def the_plan_lists_a_joined_booking_once_under_its_room(run):
    assert plan_of(run, HALLS + [into("hall")], "room") == [("hall",)]


for standing_one, reason in (
        (unknown, "it is a known command"), (order, "only one error, bad_value, can apply to it"),
        (names, "it neither makes nor names a room"), (taken_names, "it gives no room a name"),
        (rooms, "it names no room"), (numbers, "it refers to no booking"),
        (times, "it is given no time of a booking; `day` is ruled by `day-and-week`"), (overlap, "it only reads"),
        (highest, "its requirement names another order: by `start`"),
        (seats, "it is given no number of seats"), (fit, "it only reads"), (within, "it only reads"),
        (before, "its name does not begin with `set_`"), (minutes, "it only reads"), (spaced, "it only reads"),
        (follows, "it only reads"), (told, "it only reads"), (in_turn, "it only reads"),
        (gone, "it refers to no series"), (limited, "it only reads"), (gone_waiting, "it refers to no waiting request"),
        (tried, "it only reads, so no request becomes bookable by it"), (blocked_time, "it only reads"),
        (gone_block, "it refers to no block"), (nothing_past, "it puts nothing to a time")):
    standing_one.exempt_command("plan", reason)
