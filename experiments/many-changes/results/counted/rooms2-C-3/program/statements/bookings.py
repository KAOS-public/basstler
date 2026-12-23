from kit import standing, statement
from shared import JOIN, JOINED, RED
from shared import planned

from shared import FIND, SWAP, at, found
from shared import (ADD, BLOCK, BLOCKS, BOOK, CANCEL, CANCEL_SERIES, CANCEL_WAITING, FREE, GAP, HOURS, LIST, MOVE, OK, QUOTA, ROOMS, SERIES,
                    PLAN, UNBLOCK, USAGE, WAIT, WAITING, booked, closed, made, refused, request, shut, used,
                    waits)

times = statement(
    "booking_times",
    "Times are whole minutes counted from the beginning of day 0; a day has 1440 minutes. `book` and `move` need `start` and `end` "
    "as JSON integers (540.0 and \"540\" are not) with `start` at least 0 and `end` greater than `start`, otherwise "
    "`bad_value`, also when a field is missing. There is no last day; each booking lies within one day (see `opening_hours`).",
)


@times.case()
def bad_times_are_refused(run):
    wrong = [{"start": -1}, {"end": 540}, {"end": 539}, {"start": 540.5}, {"start": 540.0}, {"end": "600"}]
    assert run([ADD] + [{**BOOK, **w} for w in wrong])[1:] == [refused("bad_value")] * len(wrong)


@times.case()
def edges_and_later_days_are_accepted(run):
    answers = run([ADD, {**BOOK, "start": 0, "end": 1}, {**BOOK, "start": 144000, "end": 145440}])
    assert [a["ok"] for a in answers] == [True] * 3


@times.case()
def missing_times_are_refused(run):
    bare = {"do": "book", "room": "blue", "person": "ann"}
    assert run([ADD, {**bare, "end": 600}, {**bare, "start": 540}])[1:] == [refused("bad_value")] * 2


overlap = statement(
    "no_overlap",
    "A booking holds its room from `start` up to, not including, `end`. A new or moved booking must not overlap another booking "
    "of its room or of a room in its way (see `rooms_in_each_others_way`), and may only touch one when the room's gap is 0 (see `bookings_keep_the_gap`), otherwise `taken`. Bookings in rooms that are not in each other's way do not affect each other.",
)


@overlap.case()
def touching_is_fine_overlapping_is_not(run):
    spans = [(480, 540), (600, 660), (599, 601), (500, 541), (550, 560), (400, 700), (540, 600)]
    answers = run([ADD, BOOK] + [{**BOOK, "start": s, "end": e} for s, e in spans])[2:]
    assert [a["ok"] for a in answers] == [True, True, False, False, False, False, False]
    assert answers[2] == refused("taken")


@overlap.case()
def rooms_are_separate(run):
    assert run([ADD, {**ADD, "room": "red"}, BOOK, {**BOOK, "room": "red"}])[-1] == booked(2, 120)


numbers = statement(
    "booking_numbers",
    "Accepted bookings are numbered 1, 2, 3, ... in the order of booking, over all rooms together. A refused `book` uses "
    "no number, and the number of a cancelled booking is not given again.",
)


@numbers.case()
def numbers_only_grow(run):
    later = {**BOOK, "start": 700, "end": 800}
    answers = run([ADD, BOOK, BOOK, later, CANCEL, BOOK])
    assert [a.get("booking") for a in answers] == [None, 1, None, 2, None, 3]


cancelling = statement(
    "cancel",
    "`cancel` cancels the booking with the number `booking`, which frees its time. A number that no booking has, or whose "
    "booking was cancelled, is `unknown_booking`. A booking that has started cannot be cancelled (see `started_bookings_stay`).",
)


@cancelling.case()
def a_missing_number_is_unknown(run):
    assert run([ADD, BOOK, {"do": "cancel"}])[-1] == refused("unknown_booking")


@cancelling.case()
def a_cancelled_booking_is_gone(run):
    answers = run([ADD, BOOK, CANCEL, LIST, CANCEL, {**CANCEL, "booking": 9}, BOOK])
    unknown = refused("unknown_booking")
    assert answers[2:] == [OK, {"ok": True, "bookings": []}, unknown, unknown, booked(2)]


listing = statement(
    "bookings_list",
    "`bookings` answers with `bookings`, the list of `{\"booking\", \"start\", \"end\", \"person\", \"people\"}` of the bookings in "
    "the room `room`, sorted by `start`.",
)


@listing.case()
def lists_one_room_by_start(run):
    early = {**BOOK, "start": 60, "end": 120, "person": "bob", "people": 3}
    answers = run([ADD, {**ADD, "room": "red"}, BOOK, early, {**BOOK, "room": "red"}, LIST])
    assert answers[-1] == {"ok": True, "bookings": [
        {"booking": 2, "start": 60, "end": 120, "person": "bob", "people": 3},
        {"booking": 1, "start": 540, "end": 600, "person": "ann", "people": 1}]}


first = standing(
    "first_limits_lists",
    "Every command that only reads and whose answer has a list can carry `first`, a JSON integer of at least 1, otherwise "
    "`bad_value`: the list then holds only its first so many entries (all, if it has fewer), in the list's own order, and "
    "all else in the answer stays the same.",
)


@first.case("bookings")
def bookings_takes_first(run):
    early = {**BOOK, "start": 60, "end": 120}
    answers = run([ADD, BOOK, early] + [{**LIST, "first": n} for n in (1, 5)] + [LIST])
    one, five, full = answers[-3:]
    assert one == {**full, "bookings": full["bookings"][:1]} and one["bookings"][0]["booking"] == 2
    assert five == full and len(full["bookings"]) == 2
    wrong = [0, -1, 1.5, 1.0, "1", None]
    assert run([ADD] + [{**LIST, "first": n} for n in wrong])[1:] == [refused("bad_value")] * len(wrong)


@first.case("rooms")
def rooms_takes_first(run):
    made = [ADD, {**ADD, "room": "red", "seats": 20}]
    one, five, full = run(made + [{**ROOMS, "first": 1}, {**ROOMS, "first": 5}, ROOMS])[-3:]
    assert one == {"ok": True, "rooms": [{"room": "red", "seats": 20}]}
    assert five == full and len(full["rooms"]) == 2
    wrong = [0, -1, 1.5, 1.0, "1", None, True]
    assert run([{**ROOMS, "first": n} for n in wrong]) == [refused("bad_value")] * len(wrong)


@first.case("free")
def free_takes_first(run):
    one, five, full = run([ADD, BOOK, {**FREE, "first": 1}, {**FREE, "first": 5}, FREE])[-3:]
    assert one == {"ok": True, "free": full["free"][:1]} and one["free"][0]["start"] == 0
    assert five == full and len(full["free"]) == 2
    wrong = [0, -1, 1.5, 1.0, "1", None, True]
    assert run([ADD] + [{**FREE, "first": n} for n in wrong])[1:] == [refused("bad_value")] * len(wrong)


@first.case("messages")
def messages_takes_first(run):
    given = {"do": "messages", "person": "ann"}
    one, five, full = run([ADD, BOOK, CANCEL, {**given, "first": 1}, {**given, "first": 5}, given])[-3:]
    assert one == {"ok": True, "messages": full["messages"][:1]} and one["messages"][0]["kind"] == "booked"
    assert five == full and len(full["messages"]) == 2
    wrong = [0, -1, 1.5, 1.0, "1", None, True]
    assert run([{**given, "first": n} for n in wrong]) == [refused("bad_value")] * len(wrong)


@first.case("waiting")
def waiting_takes_first(run):
    one, five, full = run([ADD, BOOK, WAIT, WAIT, {**WAITING, "first": 1}, {**WAITING, "first": 5}, WAITING])[-3:]
    assert one == {"ok": True, "waiting": [request(2)]}
    assert five == full and len(full["waiting"]) == 2
    wrong = [0, -1, 1.5, 1.0, "1", None, True]
    assert run([ADD] + [{**WAITING, "first": n} for n in wrong])[1:] == [refused("bad_value")] * len(wrong)


for command in ("add_room", "book", "cancel", "move", "set_hours", "set_gap", "book_series", "cancel_series", "set_quota", "cancel_waiting"):
    first.exempt_command(command, "it does not only read, and its answer has no list")

highest = standing(
    "numbered_lists_highest_first",
    "A list in an answer of things that have a number (such as bookings) begins with the highest number, unless the "
    "requirement of its command names another order.",
)
@highest.case("waiting")
def waiting_lists_the_highest_number_first(run):
    early = {**WAIT, "start": 550, "end": 560}
    answers = run([ADD, BOOK, WAIT, early, WAITING])
    assert [r["waiting"] for r in answers[-1]["waiting"]] == [2, 1]


highest.exempt_command("cancel_waiting", "its answer has no list")
highest.exempt_command("bookings", "its requirement names another order: sorted by `start`")
highest.exempt_command("free", "stretches of time have no number, and their order is named: earliest first")
highest.exempt_command("messages", "its requirement names another order: oldest first")
highest.exempt_command("rooms", "rooms have no number, and their order is named: by seats, the most first, then by name")
highest.exempt_command("book_series", "its requirement names another order: the order of time")
for command in ("add_room", "book", "cancel", "move", "set_hours", "set_gap", "cancel_series", "set_quota"):
    highest.exempt_command(command, "its answer has no list")

people = statement(
    "booking_people",
    "`book` can carry `people`, a JSON integer of at least 1 (true, 2.0 and \"2\" are not), otherwise `bad_value`; without "
    "the field it is 1. More people than the room has seats is refused with `too_small`; as many as seats is accepted. "
    "The limit holds for each booking by itself. A refused `book` uses no number.",
)


@people.case()
def people_must_be_a_whole_number(run):
    wrong = [0, -1, 1.5, 2.0, "2", None, True]
    assert run([ADD] + [{**BOOK, "people": n} for n in wrong])[1:] == [refused("bad_value")] * len(wrong)


@people.case()
def no_more_people_than_seats(run):
    later = {**BOOK, "start": 700, "end": 800}
    answers = run([ADD, {**BOOK, "people": 9}, {**BOOK, "people": 8}, {**later, "people": 8}])
    assert answers[1:] == [refused("too_small"), booked(1), booked(2, 160)]


@people.case()
def without_the_field_it_is_one(run):
    answers = run([{**ADD, "seats": 1}, BOOK, LIST])
    assert answers[1]["ok"] and answers[2]["bookings"][0]["people"] == 1

opening = statement(
    "opening_hours",
    "The opening hours are the same for every day: from `open` to `close`, in minutes from the beginning of the day; at "
    "the start they are 0 and 1440. Day d begins at minute d * 1440. A booking must lie within the day in which it starts "
    "and within the hours: with day_start = start - start % 1440, day_start + open <= start and end <= day_start + close, "
    "otherwise `outside_hours`. So it may begin at `open` and end at `close`; an end at 1440 minutes after day_start still "
    "belongs to that day. A refused `book` uses no number.",
)


@opening.case()
def at_the_start_a_whole_day_is_open(run):
    spans = [(0, 1440), (2880, 4320), (1439, 1441), (4320, 5761)]
    answers = run([ADD] + [{**BOOK, "start": s, "end": e} for s, e in spans])[1:]
    assert answers == [booked(1, 1440), booked(2, 2880)] + [refused("outside_hours")] * 2


@opening.case()
def hours_hold_on_every_day(run):
    inside = [(480, 540), (1020, 1080), (1920, 2520)]
    outside = [(479, 540), (1020, 1081), (0, 60), (1440, 1500), (1900, 2000), (1020, 1920)]
    answers = run([ADD, HOURS] + [{**BOOK, "start": s, "end": e} for s, e in outside + inside])[2:]
    assert answers[:len(outside)] == [refused("outside_hours")] * len(outside)
    assert [a.get("booking") for a in answers[len(outside):]] == [1, 2, 3]


setting = statement(
    "set_hours",
    "`set_hours` sets the opening hours for every day to `open` and `close`, both needed, JSON integers (true, 480.0 and "
    "\"480\" are not) with `open` at least 0, `close` greater than `open` and at most 1440, otherwise `bad_value`; then "
    "the hours stay as they were.",
)


@setting.case()
def wrong_hours_are_refused_and_change_nothing(run):
    wrong = [{"open": -1}, {"close": 480}, {"close": 479}, {"close": 1441}, {"open": 480.0}, {"close": "1080"}, {"open": True},
             {"open": None}, {"close": None}]
    bare = [{"do": "set_hours", "open": 0}, {"do": "set_hours", "close": 60}]
    given = [{**HOURS, **w} for w in wrong] + bare
    answers = run(given + [HOURS])
    assert answers == [refused("bad_value")] * len(given) + [{"ok": True, "before": {"open": 0, "close": 1440}}]


@setting.case()
def the_widest_and_narrowest_hours_are_accepted(run):
    answers = run([{**HOURS, "open": 1439, "close": 1440}, {**HOURS, "open": 0, "close": 1}])
    assert [a["ok"] for a in answers] == [True, True]


before = standing(
    "set_answers_before",
    "Every command whose name begins with `set_` answers, when accepted, with `before`: the value that was valid until "
    "then, of what it sets. For `set_hours` it is `{\"open\": ..., \"close\": ...}`; for `set_gap` it is the number of minutes "
    "that was the gap of that room; for `set_quota` it is the quota of that person, a number or null; for `set_confirm` it is the minutes, a number or null.",
)


@before.case("set_hours")
def set_hours_answers_the_old_hours(run):
    answers = run([HOURS, {**HOURS, "open": 60, "close": 120}, HOURS])
    assert [a["before"] for a in answers] == [{"open": 0, "close": 1440}, {"open": 480, "close": 1080}, {"open": 60, "close": 120}]


@before.case("set_quota")
def set_quota_answers_the_old_quota_of_the_person(run):
    bob = {**QUOTA, "person": "bob", "minutes": 5}
    answers = run([QUOTA, bob, {**QUOTA, "minutes": 0}, {**QUOTA, "minutes": None}, QUOTA, bob])
    assert [a["before"] for a in answers] == [None, None, 300, 0, None, 5]


@before.case("set_gap")
def set_gap_answers_the_old_gap_of_the_room(run):
    red = {**ADD, "room": "red"}
    answers = run([ADD, red, GAP, {**GAP, "minutes": 30}, {**GAP, "room": "red", "minutes": 5}, GAP])
    assert [a["before"] for a in answers[2:]] == [0, 15, 0, 30]


for command in ("add_room", "book", "cancel", "move", "bookings", "rooms", "free", "messages", "book_series", "cancel_series", "waiting", "cancel_waiting"):
    before.exempt_command(command, "its name does not begin with set_")

within = standing(
    "bookings_put_within_hours",
    "No command puts a booking (a new one, or an existing one moved or copied) to a time outside the opening hours that "
    "are valid then (see `opening_hours`); it is refused with `outside_hours`. Bookings that exist already stay, unchanged, "
    "when the hours change.",
)


@within.case("book")
def book_keeps_to_the_hours(run):
    assert run([ADD, HOURS, {**BOOK, "start": 60, "end": 120}])[-1] == refused("outside_hours")


@within.case("set_hours")
def bookings_stay_when_the_hours_change(run):
    answers = run([ADD, BOOK, {**HOURS, "open": 0, "close": 60}, LIST, BOOK])
    assert [(b["start"], b["end"]) for b in answers[3]["bookings"]] == [(540, 600)]
    assert answers[4] == refused("outside_hours")


@within.case("move")
def move_keeps_to_the_hours(run):
    answers = run([ADD, BOOK, HOURS, {**MOVE, "start": 60, "end": 120}, LIST])
    assert answers[3] == refused("outside_hours")
    assert [(b["start"], b["end"]) for b in answers[4]["bookings"]] == [(540, 600)]


@within.case("book_series")
def a_series_keeps_to_the_hours(run):
    assert run([ADD, HOURS, {**SERIES, "start": 60, "end": 120}, LIST])[2:] == [refused("outside_hours"), {"ok": True, "bookings": []}]


for command in ("add_room", "cancel", "bookings", "rooms", "set_gap", "free", "messages", "cancel_series", "set_quota", "waiting", "cancel_waiting"):
    within.exempt_command(command, "it puts no booking to a time")

present = standing(
    "day_and_week",
    "Wherever a command takes a `day` or a `week`, it is a JSON integer of at least 0 (true, 1.0 and \"1\" are not, nor "
    "is null), otherwise `bad_value`. The field can be left out: then it is the day, or week, of the present time (see "
    "`now`): the day is time // 1440, the week time // 10080.",
)
@present.case("free")
def free_takes_a_day_or_the_present_one(run):
    answers = run([ADD, BOOK, {"do": "free", "room": "blue"}, FREE, {**FREE, "day": 1}])
    assert answers[2] == answers[3] != answers[4]
    wrong = [-1, 1.0, 1.5, "1", True, None]
    assert run([ADD] + [{**FREE, "day": d} for d in wrong])[1:] == [refused("bad_value")] * len(wrong)


for command in ("add_room", "book", "cancel", "move", "bookings", "rooms", "set_hours", "set_gap", "messages", "book_series", "cancel_series", "set_quota", "waiting", "cancel_waiting"):
    present.exempt_command(command, "it takes no day and no week")

moving = statement(
    "move",
    "`move` gives the booking with the number `booking` the room `room` and the time from `start` to `end`; the booking "
    "keeps its number, person and people. All rules for a new booking, also those added later, hold for the new place "
    "and time (`booking_times`, `room_lookup`, `opening_hours`, `no_overlap`, and `too_small` when the booking's people "
    "are more than the new room's seats), except that the booking's own old time is no obstacle. A number that no booking "
    "has, or whose booking was cancelled, is `unknown_booking`, as is a `booking` that is not a JSON integer (also for "
    "`cancel`) or is missing; a missing `room` is `unknown_room`. A booking that has started cannot be moved (see "
    "`started_bookings_stay`). `move` uses no booking number.",
)


@moving.case()
def a_moved_booking_keeps_number_person_and_people(run):
    red = {**ADD, "room": "red"}
    answers = run([ADD, red, {**BOOK, "people": 3}, {**MOVE, "room": "red"}, LIST, {**LIST, "room": "red"}, BOOK])
    assert answers[3:] == [
        {"ok": True, "minutes": 60}, {"ok": True, "bookings": []},
        {"ok": True, "bookings": [{"booking": 1, "start": 600, "end": 660, "person": "ann", "people": 3}]}, booked(2, 120)]


@moving.case()
def only_its_own_old_time_is_no_obstacle(run):
    other = {**BOOK, "start": 660, "end": 720}
    answers = run([ADD, BOOK, other, {**MOVE, "start": 570, "end": 630}, {**MOVE, "start": 630, "end": 661}, {**MOVE, "start": 600}])
    assert answers[3:] == [{"ok": True, "minutes": 120}, refused("taken"), {"ok": True, "minutes": 120}]


@moving.case()
def the_rules_of_a_new_booking_hold(run):
    small = {**ADD, "room": "red", "seats": 2}
    wrong = [{"start": -1}, {"end": 600}, {"start": 600.0}, {"end": None}, {"room": "red"}, {"room": " blue "},
             {"start": 1400, "end": 1500}]
    answers = run([ADD, small, {**BOOK, "people": 3}] + [{**MOVE, **w} for w in wrong])[3:]
    codes = ["bad_value"] * 4 + ["too_small", "unknown_room", "outside_hours"]
    assert answers == [refused(c) for c in codes]


@moving.case()
def only_an_existing_booking_moves(run):
    given = [{**MOVE, "booking": n} for n in (9, True, 1.0, "1", [1], None)] + [{"do": "move", "room": "blue", "start": 0, "end": 1}]
    answers = run([ADD, BOOK] + given + [{**CANCEL, "booking": [1]}, CANCEL, MOVE])
    unknown = refused("unknown_booking")
    assert answers[2:] == [unknown] * (len(given) + 1) + [OK, unknown]


minutes = standing(
    "placing_answers_minutes",
    "Every command that gives bookings a place and time (`book`, `move`, and such commands added later) answers, when "
    "accepted, with `minutes` besides its other fields (a `book` that only makes a waiting request gives no booking a place and time and has no `minutes`): the sum of `end - start` over all bookings that exist after the "
    "command, before waiting requests are tried (see `waiting_is_tried_after_every_command`), in all rooms and at all times, of the persons of the bookings it gave a place and time. A person who has "
    "several of these bookings is counted once. Persons are the same when their `person` is equal (for strings exactly, "
    "upper and lower case differ). `people` does not multiply the minutes; cancelled bookings do not count.",
)


@minutes.case("book")
def book_answers_the_minutes_of_its_person(run):
    red = {**ADD, "room": "red"}
    given = [ADD, red, BOOK, {**BOOK, "room": "red", "start": 2000, "end": 2030, "people": 4},
             {**BOOK, "start": 700, "end": 710, "person": "Ann"}, CANCEL, {**BOOK, "start": 800, "end": 805}]
    answers = run(given)
    assert [a.get("minutes") for a in answers[2:]] == [60, 90, 10, None, 35]


@minutes.case("move")
def move_answers_the_minutes_of_its_person(run):
    other = {**BOOK, "start": 700, "end": 730}
    bob = {**BOOK, "start": 800, "end": 900, "person": "bob"}
    assert run([ADD, BOOK, other, bob, {**MOVE, "end": 610}])[-1] == {"ok": True, "minutes": 40}


@minutes.case("book_series")
def a_series_answers_the_minutes_of_its_person_once(run):
    bob = {**BOOK, "start": 700, "end": 800, "person": "bob"}
    answers = run([ADD, bob, {**BOOK, "start": 900, "end": 910}, {**SERIES, "people": 4}])
    assert answers[-1] == made(1, [3, 4, 5], 190)


for command in ("add_room", "cancel", "bookings", "rooms", "set_hours", "set_gap", "free", "messages", "cancel_series", "set_quota", "waiting", "cancel_waiting"):
    minutes.exempt_command(command, "it gives no booking a place and time")

unchanged = standing("refused_changes_nothing", "A refused command changes nothing at all: no room, booking, booking number, series number, waiting request, waiting number, block, block number, opening hours, gap, quota, confirmation or time needed for it, and it sends no message.")


@unchanged.case("book")
def a_refused_book_changes_nothing(run):
    answers = run([ADD, BOOK, LIST, BOOK, LIST, {**BOOK, "start": 600, "end": 660}])
    assert answers[2] == answers[4] and answers[5] == booked(2, 120)


@unchanged.case("move")
def a_refused_move_changes_nothing(run):
    other = {**BOOK, "start": 600, "end": 660}
    answers = run([ADD, BOOK, other, LIST, MOVE, LIST])
    assert answers[4] == refused("taken") and answers[3] == answers[5]


@unchanged.case("cancel")
def a_refused_cancel_changes_nothing(run):
    answers = run([ADD, BOOK, LIST, {**CANCEL, "booking": 2}, LIST])
    assert answers[3] == refused("unknown_booking") and answers[2] == answers[4]


@unchanged.case("add_room")
def a_refused_add_room_changes_nothing(run):
    answers = run([ADD, ROOMS, {**ADD, "seats": 2}, ROOMS])
    assert answers[2] == refused("exists") and answers[1] == answers[3]


@unchanged.case("set_hours")
def a_refused_set_hours_changes_nothing(run):
    answers = run([HOURS, {**HOURS, "open": 0, "close": 0}, HOURS])
    assert answers[1] == refused("bad_value") and answers[2]["before"] == {"open": 480, "close": 1080}


@unchanged.case("set_gap")
def a_refused_set_gap_changes_nothing(run):
    answers = run([ADD, GAP, {**GAP, "minutes": -1}, {**GAP, "room": "red", "minutes": 0}, GAP])
    assert answers[2:] == [refused("bad_value"), refused("unknown_room"), {"ok": True, "before": 15}]


@unchanged.case("set_quota")
def a_refused_set_quota_changes_nothing(run):
    answers = run([QUOTA, {**QUOTA, "minutes": -1}, {"do": "set_quota", "person": "ann"}, QUOTA])
    assert answers[1:] == [refused("bad_value")] * 2 + [{"ok": True, "before": 300}]


@unchanged.case("book_series")
def a_refused_series_changes_nothing(run):
    other = {**BOOK, "start": 540 + 7 * 1440, "end": 600 + 7 * 1440}
    answers = run([ADD, other, LIST, SERIES, LIST, {**SERIES, "times": 1}])
    assert answers[3] == refused("taken") and answers[2] == answers[4]
    assert answers[5] == made(1, [2], 120)


@unchanged.case("cancel_series")
def a_refused_cancel_series_changes_nothing(run):
    answers = run([ADD, SERIES, LIST, {**CANCEL_SERIES, "series": 2}, LIST])
    assert answers[3] == refused("unknown_series") and answers[2] == answers[4]


@unchanged.case("book")
def a_refused_waiting_book_makes_no_request(run):
    answers = run([ADD, BOOK, {**WAIT, "people": 9}, {**WAIT, "end": 540}, WAITING, WAIT])
    assert answers[-2:] == [{"ok": True, "waiting": []}, waits(1)]


@unchanged.case("cancel_waiting")
def a_refused_cancel_waiting_changes_nothing(run):
    answers = run([ADD, BOOK, WAIT, WAITING, {**CANCEL_WAITING, "waiting": 2}, WAITING])
    assert answers[4] == refused("unknown_waiting") and answers[3] == answers[5]


for command in ("bookings", "rooms", "free", "messages", "waiting"):
    unchanged.exempt_command(command, "it only reads")

gap_setting = statement(
    "set_gap",
    "`set_gap` sets the gap of the room `room`, for cleaning, to `minutes`: a JSON integer of at least 0 (true, 15.0 and "
    "\"15\" are not), with no upper limit, otherwise, also when the field is missing, `bad_value`. A `room` that no room "
    "has, or a missing one, is `unknown_room`. Every room has its own gap, 0 when it is made. See `bookings_keep_the_gap` "
    "for what the gap does.",
)


@gap_setting.case()
def wrong_gaps_are_refused_and_change_nothing(run):
    wrong = [{**GAP, "minutes": n} for n in (-1, 1.5, 15.0, "15", None, True)] + [{"do": "set_gap", "room": "blue"}]
    answers = run([ADD, *wrong, GAP])
    assert answers[1:] == [refused("bad_value")] * len(wrong) + [{"ok": True, "before": 0}]


@gap_setting.case()
def only_an_existing_room_has_a_gap(run):
    given = [{**GAP, "room": "red"}, {**GAP, "room": " blue "}, {"do": "set_gap", "minutes": 0}]
    assert run([ADD, *given])[1:] == [refused("unknown_room")] * 3


@gap_setting.case()
def zero_and_large_gaps_are_accepted(run):
    answers = run([ADD, {**GAP, "minutes": 100000}, {**GAP, "minutes": 0}, GAP])
    assert [a["before"] for a in answers[1:]] == [0, 100000, 0]


gap = standing(
    "bookings_keep_the_gap",
    "No command puts a booking (a new one, or an existing one moved or copied) where fewer minutes than the gap of its "
    "room (see `set_gap`) would lie between it and another booking of that room, before or after; between it and a booking "
    "of a different room in its way (see `rooms_in_each_others_way`) the larger gap of the two rooms must lie; it is refused with "
    "`taken`. Exactly the gap is enough. The gap is kept from blocks too (see `bookings_keep_out_of_blocks`). So a booking from `start` to `end` is accepted beside another one only if "
    "`end + gap <= other start` or `other end + gap <= start`. The gap counts in plain minutes, also over the border of "
    "days, and need not lie within the opening hours: a booking may begin at `open` or end at `close`. The gaps are those "
    "valid at the time of the command; a moved booking's own old time is no obstacle. Bookings that exist already stay, "
    "unchanged, when the gap changes, also if they are closer than it; moving one of them is checked like a new booking.",
)


@gap.case("book")
def book_keeps_the_gap_before_and_after(run):
    spans = [(465, 526), (400, 526), (614, 700), (600, 660), (615, 675), (465, 525)]
    answers = run([ADD, GAP, BOOK] + [{**BOOK, "start": s, "end": e} for s, e in spans])[3:]
    assert answers == [refused("taken")] * 4 + [booked(2, 120), booked(3, 180)]


@gap.case("book")
def the_gap_counts_over_days_and_only_in_its_room(run):
    red = {**ADD, "room": "red"}
    late = {**BOOK, "start": 1380, "end": 1440}
    early = {**BOOK, "start": 1440, "end": 1500}
    answers = run([ADD, red, GAP, late, early, {**late, "room": "red"}, {**early, "room": "red"}])
    assert [a["ok"] for a in answers[3:]] == [True, False, True, True]


@gap.case("move")
def move_keeps_the_gap_of_the_new_room(run):
    red = {**ADD, "room": "red"}
    other = {**BOOK, "room": "red"}
    near = {**MOVE, "room": "red", "start": 614, "end": 700}
    answers = run([ADD, red, {**GAP, "room": "red"}, BOOK, other, near, {**near, "start": 615}, {**near, "start": 620}])
    assert answers[5:] == [refused("taken"), {"ok": True, "minutes": 145}, {"ok": True, "minutes": 140}]


@gap.case("set_gap", "move")
def close_bookings_stay_but_cannot_be_put_again(run):
    answers = run([ADD, BOOK, {**BOOK, "start": 600, "end": 660}, LIST, GAP, LIST, {**MOVE, "start": 540, "end": 600}])
    assert answers[3] == answers[5] and len(answers[5]["bookings"]) == 2
    assert answers[6] == refused("taken")


@gap.case("book_series")
def a_series_keeps_the_gap(run):
    near = {**BOOK, "start": 614 + 7 * 1440, "end": 700 + 7 * 1440}
    answers = run([ADD, GAP, near, SERIES, {**SERIES, "end": 599}])
    assert answers[3:] == [refused("taken"), made(1, [2, 3, 4], 263)]


for command in ("add_room", "cancel", "bookings", "rooms", "set_hours", "free", "messages", "cancel_series", "set_quota", "waiting", "cancel_waiting"):
    gap.exempt_command(command, "it puts no booking to a time")


free_time = statement(
    "free",
    "`free` answers with `free`, the list of `{\"start\", \"end\"}` of the longest possible stretches of time on the day `day` "
    "(see `day_and_week`) in the room `room` in which any booking would be accepted, earliest first. `start` and `end` are "
    "minutes counted from the beginning of day 0, as in `book`, not from the beginning of the day. A stretch is at least 1 "
    "minute long, lies within that one day and does not begin before the present time (see `now`); a day without any has the empty list. A `room` that no room has, or a "
    "missing one, is `unknown_room`. Seats, persons and their quotas do not matter.",
)


@free_time.case()
def an_empty_room_is_free_for_the_opening_hours(run):
    answers = run([ADD, FREE, {**FREE, "day": 2}, HOURS, {**FREE, "day": 1}])
    assert [a["free"] for a in (answers[1], answers[2], answers[4])] == [
        [{"start": 0, "end": 1440}], [{"start": 2880, "end": 4320}], [{"start": 1920, "end": 2520}]]


@free_time.case()
def bookings_of_the_room_cut_the_day(run):
    spans = [(700, 800), (480, 540), (540, 600), (601, 650), (1000, 1080)]
    made = [{**BOOK, "start": s, "end": e} for s, e in spans]
    answers = run([ADD, {**ADD, "room": "red"}, HOURS, *made, FREE, {**FREE, "room": "red"}])
    assert answers[-2] == {"ok": True, "free": [{"start": 600, "end": 601}, {"start": 650, "end": 700}, {"start": 800, "end": 1000}]}
    assert answers[-1] == {"ok": True, "free": [{"start": 480, "end": 1080}]}


@free_time.case()
def a_full_day_has_no_free_time(run):
    assert run([ADD, {**BOOK, "start": 0, "end": 1440}, FREE])[-1] == {"ok": True, "free": []}


@free_time.case()
def only_an_existing_room_has_free_time(run):
    given = [{**FREE, "room": "red"}, {**FREE, "room": " blue "}, {"do": "free", "day": 0}]
    assert run([ADD, *given])[1:] == [refused("unknown_room")] * 3


rules = standing(
    "free_follows_booking_rules",
    "All rules about when a booking is possible, also those added later, count for `free`, except rules about people (such "
    "as seats, persons and quotas): a new booking of the room that lies within a stretch of `free` is accepted, and one that "
    "reaches outside every stretch is refused. So a command that adds or changes such a rule changes what `free` answers. "
    "In the program both go by the same opening hours, taken spans and blocked spans of the store.",
)


def free_stretches(answer):
    return [(s["start"], s["end"]) for s in answer["free"]]


@rules.case("free", "book")
def exactly_the_free_stretches_can_be_booked(run):
    made = [ADD, HOURS, GAP, BOOK]
    stretches = free_stretches(run(made + [FREE])[-1])
    assert stretches == [(480, 525), (615, 1080)]
    for start, end in stretches:
        assert run(made + [{**BOOK, "start": start, "end": end}])[-1]["ok"]
        wider = [{**BOOK, "start": start - 1, "end": end}, {**BOOK, "start": start, "end": end + 1}]
        assert [a["ok"] for a in run(made + wider)[-2:]] == [False, False]


@rules.case("free", "set_quota")
def free_leaves_quotas_out(run):
    answers = run([ADD, FREE, {**QUOTA, "minutes": 0}, FREE])
    assert answers[1] == answers[3]


@rules.case("set_hours")
def free_follows_changed_hours_on_its_day_only(run):
    late = {**BOOK, "start": 1200, "end": 1260}
    answers = run([ADD, late, HOURS, FREE, {**HOURS, "open": 1230, "close": 1300}, FREE])
    assert free_stretches(answers[3]) == [(480, 1080)]
    assert free_stretches(answers[5]) == [(1260, 1300)]


@rules.case("set_gap")
def free_keeps_the_gap_also_over_days_and_between_close_bookings(run):
    close = [{**BOOK, "start": 100, "end": 200}, {**BOOK, "start": 210, "end": 300}, {**BOOK, "start": 1430, "end": 1440}]
    answers = run([ADD, *close, GAP, FREE, {**FREE, "day": 1}, {**GAP, "minutes": 3000}, {**FREE, "day": 2}])
    assert free_stretches(answers[5]) == [(0, 85), (315, 1415)]
    assert free_stretches(answers[6]) == [(1455, 2880)]
    assert free_stretches(answers[8]) == []


@rules.case("move", "cancel")
def free_follows_moved_and_cancelled_bookings(run):
    answers = run([ADD, BOOK, MOVE, FREE, CANCEL, FREE])
    assert free_stretches(answers[3]) == [(0, 600), (660, 1440)]
    assert free_stretches(answers[5]) == [(0, 1440)]


@rules.case("book_series", "cancel_series")
def free_follows_series(run):
    day = {**FREE, "day": 7}
    answers = run([ADD, SERIES, day, CANCEL_SERIES, day])
    assert free_stretches(answers[2]) == [(10080, 10620), (10680, 11520)]
    assert free_stretches(answers[4]) == [(10080, 11520)]


for command in ("add_room", "bookings", "rooms", "messages", "waiting", "cancel_waiting"):
    rules.exempt_command(command, "it changes no rule and no booking")
for command in ("block", "unblock"):
    first.exempt_command(command, "it does not only read, and its answer has no list")
for command in ("block", "unblock"):
    highest.exempt_command(command, "its answer has no list")
for command in ("block", "unblock", "blocks"):
    before.exempt_command(command, "its name does not begin with set_")
for command in ("block", "unblock", "blocks"):
    within.exempt_command(command, "it puts no booking to a time")
for command in ("block", "unblock", "blocks"):
    present.exempt_command(command, "it takes no day and no week")
for command in ("block", "unblock", "blocks"):
    minutes.exempt_command(command, "it gives no booking a place and time")
unchanged.exempt_command("blocks", "it only reads")
for command in ("block", "unblock", "blocks"):
    gap.exempt_command(command, "it puts no booking to a time")
rules.exempt_command("blocks", "it changes no rule and no booking")


@first.case("blocks")
def blocks_takes_first(run):
    one, five, full = run([ADD, BLOCK, BLOCK, {**BLOCKS, "first": 1}, {**BLOCKS, "first": 5}, BLOCKS])[-3:]
    assert one == {"ok": True, "blocks": [shut(2)]}
    assert five == full and len(full["blocks"]) == 2
    wrong = [0, -1, 1.5, 1.0, "1", None, True]
    assert run([ADD] + [{**BLOCKS, "first": n} for n in wrong])[1:] == [refused("bad_value")] * len(wrong)


@highest.case("blocks")
def blocks_lists_the_highest_number_first(run):
    early = {**BLOCK, "start": 0, "end": 10}
    assert run([ADD, BLOCK, early, BLOCKS])[-1] == {"ok": True, "blocks": [shut(2, 0, 10), shut(1)]}


@unchanged.case("block")
def a_refused_block_changes_nothing(run):
    answers = run([ADD, BOOK, LIST, {**BLOCK, "start": 550, "end": 550}, {**BLOCK, "room": "red"}, LIST, BLOCK])
    assert answers[2] == answers[5] and answers[6] == closed(1)


@unchanged.case("unblock")
def a_refused_unblock_changes_nothing(run):
    answers = run([ADD, BLOCK, BLOCKS, {**UNBLOCK, "block": 2}, BLOCKS])
    assert answers[3] == refused("unknown_block") and answers[2] == answers[4]


@rules.case("block", "unblock")
def free_leaves_out_blocks_and_the_gap_around_them(run):
    long = {**BLOCK, "start": 1400, "end": 3000}
    answers = run([ADD, GAP, BLOCK, long, FREE, {**FREE, "day": 1}, {**FREE, "day": 2}, UNBLOCK, FREE])
    assert free_stretches(answers[4]) == [(0, 585), (735, 1385)]
    assert free_stretches(answers[5]) == []
    assert free_stretches(answers[6]) == [(3015, 4320)]
    assert free_stretches(answers[8]) == [(0, 1385)]
first.exempt_command("remove_room", "it does not only read, and its answer has no list")
highest.exempt_command("remove_room", "its answer has no list")
before.exempt_command("remove_room", "its name does not begin with set_")
within.exempt_command("remove_room", "it puts no booking to a time")
present.exempt_command("remove_room", "it takes no day and no week")
minutes.exempt_command("remove_room", "it gives no booking a place and time")
gap.exempt_command("remove_room", "it puts no booking to a time")


@unchanged.case("remove_room")
def a_refused_remove_room_changes_nothing(run):
    wrong = {"do": "remove_room", "room": " blue "}
    answers = run([ADD, BOOK, BLOCK, WAIT, LIST, BLOCKS, WAITING, wrong, LIST, BLOCKS, WAITING])
    assert answers[7] == refused("unknown_room") and answers[4:7] == answers[8:]


@rules.case("remove_room")
def a_new_room_under_an_old_name_is_wholly_free(run):
    gone = {"do": "remove_room", "room": "blue"}
    answers = run([ADD, BOOK, GAP, BLOCK, gone, FREE, ADD, FREE])
    assert answers[5] == refused("unknown_room") and answers[7]["free"] == [{"start": 0, "end": 1440}]


swapping = statement(
    "swap",
    "`swap` lets the bookings with the numbers `first` and `second` exchange their rooms and times: each gets the room, "
    "`start` and `end` the other had, and keeps its number, person and people. All rules for a new booking, also those "
    "added later, hold for both new places, judged as things are after the exchange: the old places of the two are no "
    "obstacle, but each new place counts for the other (for the gap and for a quota). If either is refused, nothing "
    "changes; of several errors of the two, the one first in the order of `error_order` is answered, whichever booking it "
    "is of. When `first` and `second` are the same JSON integer it is `bad_value`, also if no booking has that number. "
    "Otherwise each is read like `booking` of `move`: a missing one, one that is not a JSON integer (true and 1.0 are not) "
    "or one that no booking has is `unknown_booking`. `swap` uses no booking number.",
)


@swapping.case()
def rooms_and_times_are_exchanged(run):
    red = {**ADD, "room": "red"}
    other = {**BOOK, "room": "red", "start": 700, "end": 730, "person": "bob", "people": 2}
    answers = run([ADD, red, {**BOOK, "people": 3}, other, SWAP, LIST, {**LIST, "room": "red"}, BOOK])
    assert answers[4:] == [
        {"ok": True, "minutes": 90},
        {"ok": True, "bookings": [{"booking": 2, "start": 540, "end": 600, "person": "bob", "people": 2}]},
        {"ok": True, "bookings": [{"booking": 1, "start": 700, "end": 730, "person": "ann", "people": 3}]},
        refused("taken")]


@swapping.case()
def only_two_different_existing_bookings_are_swapped(run):
    same = [{**SWAP, "second": 1}, {**SWAP, "first": 9, "second": 9}]
    lost = [{**SWAP, field: n} for field in ("first", "second") for n in (9, True, 1.0, 2.0, "1", [1], None)]
    bare = [{"do": "swap", "first": 1}, {"do": "swap", "second": 2}, {"do": "swap"}]
    answers = run([ADD, BOOK, {**BOOK, "start": 700, "end": 800}, *same, *lost, *bare])[3:]
    assert answers == [refused("bad_value")] * len(same) + [refused("unknown_booking")] * len(lost + bare)


@swapping.case()
def old_places_are_no_obstacle_even_when_they_touch(run):
    answers = run([ADD, BOOK, {**BOOK, "start": 600, "end": 720}, SWAP, LIST])
    assert answers[3] == {"ok": True, "minutes": 180}
    assert [(b["booking"], b["start"], b["end"]) for b in answers[4]["bookings"]] == [(2, 540, 600), (1, 600, 720)]


@unchanged.case("swap")
def a_refused_swap_changes_nothing(run):
    red = {**ADD, "room": "red", "seats": 1}
    messages = {"do": "messages", "person": "ann"}
    given = [ADD, red, {**BOOK, "people": 2}, {**BOOK, "room": "red"}, LIST, {**LIST, "room": "red"}, messages]
    answers = run(given + [SWAP, LIST, {**LIST, "room": "red"}, messages, {**BOOK, "start": 700, "end": 800}])
    assert answers[7] == refused("too_small") and answers[4:7] == answers[8:11]
    assert answers[11] == booked(3, 220)


@gap.case("swap")
def swap_keeps_the_gap_to_others_and_between_the_two(run):
    red = {**ADD, "room": "red"}
    near = {**BOOK, "start": 610, "end": 670}
    far = {**BOOK, "room": "red"}
    assert run([ADD, red, BOOK, near, GAP, SWAP])[-1] == refused("taken")
    assert run([ADD, red, BOOK, far, near, GAP, SWAP])[-1] == refused("taken")


@within.case("swap")
def swap_keeps_to_the_hours(run):
    night = {**BOOK, "start": 60, "end": 120}
    assert run([ADD, BOOK, night, HOURS, SWAP])[-1] == refused("outside_hours")


@minutes.case("swap")
def swap_answers_the_minutes_of_both_persons_once(run):
    bob = {**BOOK, "start": 700, "end": 730, "person": "bob"}
    cid = {**BOOK, "start": 800, "end": 900, "person": "cid"}
    ann = {**BOOK, "start": 900, "end": 910}
    answers = run([ADD, BOOK, bob, cid, ann, SWAP, {**SWAP, "second": 4}])
    assert answers[-2:] == [{"ok": True, "minutes": 100}, {"ok": True, "minutes": 40}]


@rules.case("swap", "free")
def a_swap_leaves_the_free_stretches_as_they_are(run):
    other = {**BOOK, "start": 700, "end": 800}
    answers = run([ADD, BOOK, other, FREE, SWAP, FREE])
    assert answers[4]["ok"] and answers[3] == answers[5]


first.exempt_command("swap", "it does not only read, and its answer has no list")
highest.exempt_command("swap", "its answer has no list")
before.exempt_command("swap", "its name does not begin with set_")
present.exempt_command("swap", "it takes no day and no week")


@present.case("find")
def find_takes_a_day_or_the_present_one(run):
    bare = {k: v for k, v in FIND.items() if k != "day"}
    assert run([ADD, bare, FIND, {**FIND, "day": 2}])[1:] == [found(0), found(0), found(2880)]
    wrong = [-1, 1.0, 1.5, "1", True, None]
    assert run([ADD] + [{**FIND, "day": d} for d in wrong])[1:] == [refused("bad_value")] * len(wrong)


first.exempt_command("find", "its answer has no list")
highest.exempt_command("find", "its answer has no list")
before.exempt_command("find", "its name does not begin with set_")
within.exempt_command("find", "it puts no booking to a time")
minutes.exempt_command("find", "it gives no booking a place and time")
unchanged.exempt_command("find", "it only reads")
gap.exempt_command("find", "it puts no booking to a time")
rules.exempt_command("find", "it changes no rule and no booking")
highest.exempt_command("join", "its answer has no list")
first.exempt_command("join", "it does not only read, and its answer has no list")
before.exempt_command("join", "its name does not begin with set_")
within.exempt_command("join", "it puts no booking to a time")
present.exempt_command("join", "it takes no day and no week")
minutes.exempt_command("join", "it gives no booking a place and time")
gap.exempt_command("join", "it puts no booking to a time")


@unchanged.case("join")
def a_refused_join_changes_nothing(run):
    answers = run(JOINED + [BOOK, ROOMS, {**JOIN, "room": "blue"}, {**JOIN, "parts": ["blue"]}, ROOMS, {**BOOK, "room": "hall", "start": 600, "end": 660}])
    assert answers[4] == answers[7] and answers[8] == booked(2, 120)


@rules.case("join", "free")
def a_joined_room_is_free_only_when_all_its_parts_are(run):
    late = {**BOOK, "room": "red", "start": 700, "end": 800}
    answers = run([ADD, RED, BOOK, late, JOIN, {**FREE, "room": "hall"}])
    assert free_stretches(answers[-1]) == [(0, 540), (600, 700), (800, 1440)]


joined_use = standing(
    "rooms_in_each_others_way",
    "Whoever uses a joined room (see `join`) uses its parts, and the other way round. Two rooms are in each other's way when "
    "they are the same, when one is a part of the other, or when they are joined rooms with a part in common; two different "
    "rooms that are only parts of one joined room are not. A booking or a block in one room, made before or after the rooms "
    "were joined, counts for all rooms in its way: nothing overlapping can be booked there, by any command, also those added "
    "later (`taken` for a booking, `blocked` for a block), `free` and `find` leave that time out, and a new block also "
    "cancels the overlapping bookings of those rooms. Between bookings of two different rooms in each other's way the larger "
    "gap of the two rooms must be kept, and so between a booking and a block of another room in its way. Lists of what a room holds (`bookings`, `waiting`, `blocks`) still list only what "
    "was booked for, or set on, exactly that room. How long a room is booked is counted otherwise, in one direction only (see `usage`). What concerns one room only, such as its seats, gap setting and numbers, "
    "stays its own.",
)

IN_HALL = {**BOOK, "room": "hall"}
IN_RED = {**BOOK, "room": "red"}
GREEN = {**ADD, "room": "green"}
WIDE = {**JOIN, "room": "wide", "parts": ["red", "green"]}
TAKEN = refused("taken")


@joined_use.case("join", "book")
def parts_and_joined_rooms_take_each_others_time(run):
    assert run(JOINED + [BOOK, IN_HALL, IN_RED, IN_HALL])[3:] == [booked(1), TAKEN, booked(2, 120), TAKEN]
    answers = run(JOINED + [IN_HALL, BOOK, IN_RED, {**BOOK, "start": 600, "end": 660}])[3:]
    assert answers == [booked(1), TAKEN, TAKEN, booked(2, 120)]


@joined_use.case("join", "book")
def joined_rooms_with_a_common_part_are_in_each_others_way(run):
    given = [ADD, RED, GREEN, JOIN, WIDE]
    assert run(given + [IN_HALL, {**BOOK, "room": "wide"}])[-1] == TAKEN
    assert run(given + [BOOK, {**BOOK, "room": "green"}])[-1] == booked(2, 120)
    assert run(given + [BOOK, {**BOOK, "room": "wide"}])[-1] == booked(2, 120)


@joined_use.case("book", "set_gap")
def the_larger_gap_of_the_two_rooms_is_kept(run):
    gap = {**GAP, "minutes": 10}
    wider = {**GAP, "room": "hall", "minutes": 30}
    near = [{**IN_HALL, "start": s, "end": s + 60} for s in (609, 629, 630)]
    assert [a["ok"] for a in run(JOINED + [gap, BOOK] + near)[-3:]] == [False, True, False]
    assert [a["ok"] for a in run(JOINED + [gap, wider, BOOK] + near)[-3:]] == [False, False, True]
    back = [{**BOOK, "start": s, "end": s + 60} for s in (629, 630)]
    assert [a["ok"] for a in run(JOINED + [wider, IN_HALL] + back)[-2:]] == [False, True]
    assert run(JOINED + [wider, BOOK, {**IN_RED, "start": 600, "end": 660}])[-1]["ok"]


@joined_use.case("block")
def a_block_counts_and_cancels_in_all_rooms_in_its_way(run):
    later = {**IN_HALL, "start": 700, "end": 800}
    block = {**BLOCK, "start": 550, "end": 750}
    answers = run(JOINED + [BOOK, IN_RED, later, block, LIST, {**LIST, "room": "red"}, {**LIST, "room": "hall"}])
    assert answers[6] == closed(1) and answers[7]["bookings"] == [] and answers[9]["bookings"] == []
    assert [b["booking"] for b in answers[8]["bookings"]] == [2]
    in_hall = {**block, "room": "hall"}
    answers = run(JOINED + [BOOK, IN_RED, in_hall, LIST, {**LIST, "room": "red"}, BOOK, IN_RED])
    assert answers[6]["bookings"] == answers[7]["bookings"] == []
    assert answers[8:] == [refused("blocked")] * 2


@joined_use.case("move", "swap")
def moves_and_swaps_keep_out_of_rooms_in_the_way(run):
    other = {**IN_RED, "start": 700, "end": 800}
    there = {**MOVE, "room": "hall", "start": 750, "end": 810}
    assert run(JOINED + [BOOK, other, there])[-1] == TAKEN
    assert run(JOINED + [BOOK, {**there, "start": 540, "end": 600}])[-1] == {"ok": True, "minutes": 60}
    away = {**BOOK, "room": "green", "start": 700, "end": 800}
    near = {**IN_RED, "start": 600, "end": 660}
    given = JOINED + [GREEN, IN_HALL, away, near]
    assert run(given + [SWAP])[-1]["ok"]
    assert run(given + [{**GAP, "room": "red"}, SWAP])[-1] == TAKEN


@joined_use.case("book_series")
def a_series_keeps_out_of_rooms_in_the_way(run):
    later = {**IN_RED, "start": 540 + 7 * 1440, "end": 600 + 7 * 1440}
    assert run(JOINED + [later, {**SERIES, "room": "hall"}])[-1] == TAKEN


@joined_use.case("free", "find", "block")
def free_and_find_leave_out_the_time_of_rooms_in_the_way(run):
    block = {**BLOCK, "room": "hall", "start": 0, "end": 100}
    answers = run(JOINED + [block, {**BOOK, "start": 100, "end": 200}, FREE, {**FIND, "people": 10}, FIND])
    assert answers[5]["free"] == [{"start": 200, "end": 1440}]
    assert answers[6:] == [found(200, "hall"), found(100, "red")]


@joined_use.case("bookings", "waiting", "blocks")
def lists_hold_only_what_is_of_exactly_that_room(run):
    block = {**BLOCK, "start": 700, "end": 800}
    lists = [{"do": d, "room": "hall"} for d in ("bookings", "waiting", "blocks")]
    answers = run(JOINED + [BOOK, WAIT, block] + lists)
    assert [a[k] for a, k in zip(answers[-3:], ("bookings", "waiting", "blocks"))] == [[], [], []]


@joined_use.case("cancel", "remove_room")
def a_request_is_booked_when_the_rooms_in_the_way_are_free(run):
    waiting = {**WAIT, "room": "hall"}
    hall = {**LIST, "room": "hall"}
    for freeing in (CANCEL, {"do": "remove_room", "room": "green"}):
        given = [ADD, RED, GREEN, JOIN, WIDE, {**BOOK, "room": "wide"}, waiting, freeing, hall]
        assert [b["booking"] for b in run(given)[-1]["bookings"]] == [2]


for command in ("add_room", "rooms", "set_hours", "set_quota", "messages", "cancel_series", "cancel_waiting", "unblock"):
    joined_use.exempt_command(command, "it puts nothing to a time in a room and does not look for free time")


first.exempt_command("now", "it does not only read, and its answer has no list")
highest.exempt_command("now", "its answer has no list")
before.exempt_command("now", "its name does not begin with set_")
within.exempt_command("now", "it puts no booking to a time")
minutes.exempt_command("now", "it gives no booking a place and time")
gap.exempt_command("now", "it puts no booking to a time")
joined_use.exempt_command("now", "it puts nothing to a time in a room and does not look for free time")


@present.case("now", "free", "find")
def without_a_day_it_is_the_day_of_now(run):
    bare = [{"do": "free", "room": "blue"}, {k: v for k, v in FIND.items() if k != "day"}]
    answers = run([ADD, at(1440 + 60), *bare])
    assert answers[2:] == [{"ok": True, "free": [{"start": 1500, "end": 2880}]}, found(1500)]


@unchanged.case("now")
def a_refused_now_changes_nothing(run):
    answers = run([ADD, at(100), at(50), {**BOOK, "start": 99, "end": 200}, {**BOOK, "start": 100, "end": 200}])
    assert answers[2:] == [refused("bad_value"), refused("past"), booked(1, 100)]


@rules.case("now", "free", "book")
def free_begins_at_now(run):
    made_ = [ADD, HOURS, at(500)]
    assert free_stretches(run(made_ + [FREE])[-1]) == [(500, 1080)]
    assert run(made_ + [{**BOOK, "start": 499}])[-1] == refused("past")
    assert run(made_ + [{**BOOK, "start": 500}])[-1]["ok"]


first.exempt_command("confirm", "it does not only read, and its answer has no list")
first.exempt_command("set_confirm", "it does not only read, and its answer has no list")
highest.exempt_command("confirm", "its answer has no list")
highest.exempt_command("set_confirm", "its answer has no list")
within.exempt_command("confirm", "it puts no booking to a time")
within.exempt_command("set_confirm", "it puts no booking to a time")
present.exempt_command("confirm", "it takes no day and no week")
present.exempt_command("set_confirm", "it takes no day and no week")
minutes.exempt_command("confirm", "it gives no booking a place and time")
minutes.exempt_command("set_confirm", "it gives no booking a place and time")
gap.exempt_command("confirm", "it puts no booking to a time")
gap.exempt_command("set_confirm", "it puts no booking to a time")
joined_use.exempt_command("confirm", "it puts nothing to a time in a room and does not look for free time")
joined_use.exempt_command("set_confirm", "it puts nothing to a time in a room and does not look for free time")
rules.exempt_command("confirm", "it changes no rule about when a booking is possible and no booking's time")
rules.exempt_command("set_confirm", "it changes no rule about when a booking is possible and no booking's time")
before.exempt_command("confirm", "its name does not begin with set_")


@before.case("set_confirm")
def set_confirm_answers_the_old_minutes(run):
    given = {"do": "set_confirm", "minutes": 120}
    answers = run([given, {**given, "minutes": None}, given])
    assert [a["before"] for a in answers] == [None, 120, None]


@unchanged.case("confirm", "set_confirm", "now")
def refused_confirming_changes_nothing(run):
    given = {"do": "set_confirm", "minutes": 120}
    refusals = [{**given, "minutes": 0}, {"do": "confirm", "booking": 9}, {"do": "now", "time": 500.0}]
    answers = run([ADD, BOOK, given, {"do": "now", "time": 100}, *refusals, LIST, {**given, "minutes": None}])
    assert answers[-1] == {"ok": True, "before": 120} and len(answers[-2]["bookings"]) == 1
    answers = run([ADD, BOOK, {"do": "now", "time": 541}, {"do": "confirm", "booking": 1}, LIST])
    assert answers[3] == {"ok": False, "error": "past"} and answers[2:3] == [{"ok": True}]


@first.case("usage")
def usage_takes_first(run):
    made_ = [ADD, {**ADD, "room": "red", "seats": 20}, BOOK]
    one, five, full = run(made_ + [{**USAGE, "first": 1}, {**USAGE, "first": 5}, USAGE])[-3:]
    assert one == used(("red", 0))
    assert five == full == used(("red", 0), ("blue", 60))
    wrong = [0, -1, 1.5, 1.0, "1", None, True]
    assert run([{**USAGE, "first": n} for n in wrong]) == [refused("bad_value")] * len(wrong)


@present.case("usage", "now")
def usage_takes_a_week_or_the_present_one(run):
    bare = {"do": "usage"}
    later = at(7 * 1440 + 600)
    answers = run([ADD, BOOK, bare, later, bare, USAGE])
    assert [answers[2], answers[4], answers[5]] == [used(("blue", 60)), used(("blue", 0)), used(("blue", 60))]
    wrong = [-1, 1.0, 1.5, "1", True, None]
    assert run([{**USAGE, "week": w} for w in wrong]) == [refused("bad_value")] * len(wrong)


@joined_use.case("usage")
def usage_counts_a_joined_booking_for_its_parts_only(run):
    answers = run(JOINED + [BOOK, USAGE])
    assert answers[-1] == used(("hall", 0), ("blue", 60), ("red", 0))


highest.exempt_command("usage", "rooms have no number, and their order is named: by seats, the most first, then by name")
before.exempt_command("usage", "its name does not begin with set_")
within.exempt_command("usage", "it puts no booking to a time")
minutes.exempt_command("usage", "it gives no booking a place and time")
unchanged.exempt_command("usage", "it only reads")
gap.exempt_command("usage", "it puts no booking to a time")
rules.exempt_command("usage", "it changes no rule and no booking")


present.exempt_command("rename_person", "it takes no day and no week")


first.exempt_command("rename_person", "it answers with no list")


highest.exempt_command("rename_person", "it answers with no list")


before.exempt_command("rename_person", "its name does not begin with set_")


within.exempt_command("rename_person", "it puts no booking to a place or time")


gap.exempt_command("rename_person", "it puts no booking to a place or time")


minutes.exempt_command("rename_person", "it puts no booking to a place or time")


rules.exempt_command("rename_person", "it changes only whose bookings are whose, and rules about persons do not count")


joined_use.exempt_command("rename_person", "it changes no room")


@unchanged.case("rename_person")
def a_refused_renaming_keeps_the_name(run):
    answers = run([{"do": "add_room", "room": "blue", "seats": 8},
                   {"do": "book", "room": "blue", "start": 540, "end": 600, "person": "ann"},
                   {"do": "rename_person", "person": "ann"}, {"do": "messages", "person": "ann"}])
    assert len(answers[-1]["messages"]) == 1


@first.case("plan")
def plan_takes_first(run):
    early = {**BOOK, "start": 60, "end": 120}
    one, five, full = run([ADD, BOOK, early, {**PLAN, "first": 1}, {**PLAN, "first": 5}, PLAN])[-3:]
    assert one == {"ok": True, "bookings": full["bookings"][:1]} and one["bookings"][0]["booking"] == 2
    assert five == full and len(full["bookings"]) == 2
    wrong = [0, -1, 1.5, 1.0, "1", None, True]
    assert run([{**PLAN, "first": n} for n in wrong]) == [refused("bad_value")] * len(wrong)


@present.case("plan", "now")
def plan_takes_a_day_or_the_present_one(run):
    bare = {"do": "plan"}
    later = {**BOOK, "start": 1980, "end": 2040}
    answers = run([ADD, BOOK, later, bare, PLAN, at(1440), bare, {**PLAN, "day": 1}])
    assert answers[3] == answers[4] != answers[6] == answers[7]
    wrong = [-1, 1.0, 1.5, "1", True, None]
    assert run([{**PLAN, "day": d} for d in wrong]) == [refused("bad_value")] * len(wrong)


@joined_use.case("plan")
def plan_lists_a_joined_booking_once_under_its_own_room(run):
    answers = run([*JOINED, {**BOOK, "room": "hall"}, PLAN])
    assert answers[-1] == {"ok": True, "bookings": [planned(1, "hall")]}


highest.exempt_command("plan", "its requirement names another order: by start, then by the order of rooms")
before.exempt_command("plan", "its name does not begin with set_")
within.exempt_command("plan", "it puts no booking to a time")
minutes.exempt_command("plan", "it gives no booking a place and time")
unchanged.exempt_command("plan", "it only reads")
gap.exempt_command("plan", "it puts no booking to a time")
rules.exempt_command("plan", "it changes no rule and no booking")
