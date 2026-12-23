from kit import standing, statement

ADD = {"do": "add_room", "room": "blue", "seats": 8}
LIST = {"do": "bookings", "room": "blue"}


def book(start, end, room="blue", person="ann"):
    return {"do": "book", "room": room, "start": start, "end": end, "person": person}


def cancel(number):
    return {"do": "cancel", "booking": number}


def outcomes(run, *commands):
    return [a.get("error", a.get("booking", "ok")) for a in run(list(commands))]


booking = statement("book", (
    "`book` with `room`, `start`, `end`, `person` and optionally `people` books the room from `start` up to, not including, `end` and answers with "
    "`booking`, its number, and `minutes` (see `minutes_of_placed_persons`): accepted bookings of all rooms are numbered 1, 2, 3, ... Refused ones take no number and numbers "
    "are never used again. A room that does not exist is `unknown_room`. With `\"wait\": true` a booking that is `taken` is not refused "
    "but waits, and the answer is another (see `waiting_requests`)."))


@booking.case()
def numbers_count_the_accepted_bookings(run):
    got = outcomes(run, ADD, {"do": "add_room", "room": "red", "seats": 8}, book(0, 10), book(0, 10), book(0, 10, "red"),
                   cancel(2), book(0, 10, "red"), book(0, 10, "green"))
    assert got == ["ok", "ok", 1, "taken", 2, "ok", 3, "unknown_room"]


times = statement("booking_times", (
    "Times are whole minutes counted from the beginning of day 0 (a day has 1440). `start` and `end` must be whole numbers, "
    "written as JSON integers (`540.0` and `\"540\"` are not), with `start` at least 0 and `end` greater than `start`, "
    "otherwise `bad_value`. These checks set no upper limit; how late in its day a booking may lie is said by `opening_hours`."))


@times.case()
def bad_times_are_refused(run):
    bad = [book(-1, 10), book(10, 10), book(10, 9), book(1.5, 10), book(0, 10.0), book("0", 10), book(0, None)]
    assert outcomes(run, ADD, *bad)[1:] == ["bad_value"] * len(bad)


@times.case()
def whole_days_and_late_days_are_fine(run):
    assert outcomes(run, ADD, book(0, 1), book(1440, 2880), book(1440000, 1440060))[1:] == [1, 2, 3]


taken = statement("no_overlap", (
    "Two bookings in one room, or in two rooms that are in each other's way (see `rooms_in_each_others_way`), may not overlap, "
    "otherwise `taken`. They may touch when the gap is 0, as every room's is at the start; a larger gap asks for more room "
    "between them (see `gap_between_bookings`)."))


@taken.case()
def touching_is_fine_overlapping_is_not(run):
    got = outcomes(run, ADD, book(100, 200), book(200, 300), book(50, 100), book(199, 201), book(120, 130), book(0, 400),
                   book(100, 200))
    assert got[1:] == [1, 2, 3, "taken", "taken", "taken", "taken"]


cancelling = statement("cancel", (
    "`cancel` with `booking` cancels the booking of that number, which frees its time. A booking that does not exist or was "
    "cancelled is `unknown_booking`. One that started before now is `past` (see `past_bookings_stay`)."))


@cancelling.case()
def a_booking_can_be_cancelled_once(run):
    got = outcomes(run, ADD, book(0, 10), cancel(1), cancel(1), cancel(2), cancel(0), book(0, 10))
    assert got[1:] == [1, "ok", "unknown_booking", "unknown_booking", "unknown_booking", 2]


listing = statement("bookings", (
    "`bookings` with `room` only reads and answers with `bookings`, the list of `{\"booking\", \"start\", \"end\", \"person\", \"people\"}` "
    "of the bookings in that room that are not cancelled, sorted by `start`, lowest first. A room that does not exist is "
    "`unknown_room`."))


@listing.case()
def lists_the_room_by_start(run):
    got = run([ADD, {"do": "add_room", "room": "red", "seats": 8}, book(300, 400, person="bo"), book(0, 9, "red"), book(100, 200),
               book(500, 600), cancel(4), LIST])[-1]
    assert got == {"ok": True, "bookings": [{"booking": 3, "start": 100, "end": 200, "person": "ann", "people": 1},
                                            {"booking": 1, "start": 300, "end": 400, "person": "bo", "people": 1}]}


@listing.case()
def empty_and_unknown_rooms(run):
    assert run([ADD, LIST, {**LIST, "room": "red"}])[1:] == [{"ok": True, "bookings": []}, {"ok": False, "error": "unknown_room"}]


party = statement("booking_people", (
    "`book` can carry `people`, how many come: a whole number (JSON integer) of at least 1, otherwise `bad_value`. Without "
    "the field it is 1. `bookings` lists it as `people`."))


@party.case()
def people_are_kept_and_default_to_one(run):
    got = run([ADD, book(0, 10), {**book(10, 20), "people": 8}, LIST])[-1]
    assert [b["people"] for b in got["bookings"]] == [1, 8]


@party.case()
def other_values_of_people_are_bad(run):
    bad = [{**book(0, 10), "people": value} for value in (0, -1, 1.5, 2.0, "2", None, True)]
    assert outcomes(run, ADD, *bad)[1:] == ["bad_value"] * len(bad)


small = statement("too_small", (
    "`book` with more `people` than the room has `seats` is refused with `too_small`; as many as the seats are accepted. "
    "The refused booking takes no number and no time."))


@small.case()
def more_people_than_seats_are_refused(run):
    got = outcomes(run, ADD, {**book(0, 10), "people": 9}, {**book(0, 10), "people": 8})
    assert got[1:] == ["too_small", 1]


def set_hours(open_, close):
    return {"do": "set_hours", "open": open_, "close": close}


opening = statement("opening_hours", (
    "Day number d runs from minute d*1440 up to (d+1)*1440. `book` is accepted only when the booking lies within one day, the "
    "one it starts in, and within the opening hours of that day: `start` is at least d*1440 + `open` and `end` is at most "
    "d*1440 + `close`. So a booking may begin at opening and end at closing time, and one that ends exactly at the end of its day "
    "lies within that day. Otherwise it is refused with `outside_hours`, takes no number and no time."))


@opening.case()
def a_booking_stays_within_one_day(run):
    got = outcomes(run, ADD, book(1400, 1441), book(0, 2880), book(1380, 1440), book(1440, 1500))
    assert got[1:] == ["outside_hours", "outside_hours", 1, 2]


@opening.case()
def a_booking_stays_within_the_hours_of_its_day(run):
    got = outcomes(run, ADD, set_hours(480, 1080), book(479, 500), book(1000, 1081), book(1919, 1940), book(2440, 2521),
                   book(480, 1080), book(1920, 2520))
    assert got[2:] == ["outside_hours"] * 4 + [1, 2]


hours = statement("set_hours", (
    "`set_hours` with `open` and `close` sets the opening hours of every day, in minutes from the beginning of the day. Both "
    "must be there and be whole numbers (JSON integers) with `open` at least 0, `close` greater than `open` and at most 1440, "
    "otherwise `bad_value`, which leaves the hours as they were. At the start they are 0 and 1440. It answers with `before`, "
    "`{\"open\", \"close\"}` as valid until then. Bookings that already exist stay as they are when the hours change, also "
    "those that then lie outside them: they are listed, keep their time taken and can be cancelled (unless `past`)."))


@hours.case()
def before_is_the_hours_valid_until_then(run):
    got = run([set_hours(480, 1080), set_hours(0, 1), set_hours(1439, 1440), set_hours(0, 1440)])
    assert [a["before"] for a in got] == [{"open": o, "close": c} for o, c in ((0, 1440), (480, 1080), (0, 1), (1439, 1440))]


@hours.case()
def bad_hours_are_refused_and_change_nothing(run):
    pairs = ((-1, 10), (10, 10), (10, 9), (0, 1441), (1440, 1441), (1.0, 10), (0, 10.0), ("0", 10), (0, "10"), (None, 10),
             (0, None), (False, 10), (0, True))
    bad = [set_hours(*pair) for pair in pairs] + [{"do": "set_hours", "open": 0}, {"do": "set_hours", "close": 10}]
    got = run([*bad, set_hours(0, 1440)])
    assert got[:-1] == [{"ok": False, "error": "bad_value"}] * len(bad)
    assert got[-1]["before"] == {"open": 0, "close": 1440}


@hours.case()
def existing_bookings_stay(run):
    got = run([ADD, book(0, 100), set_hours(480, 1080), LIST, book(0, 100), cancel(1)])
    assert [b["start"] for b in got[3]["bookings"]] == [0]
    assert [got[4]["error"], got[5]] == ["outside_hours", {"ok": True}]


placed = standing("bookings_put_only_within_hours", (
    "No command puts a booking to a time outside the opening hours valid at that moment or across the end of a day (see "
    "`opening_hours`): a command that makes or moves a booking refuses such a time with `outside_hours`. Bookings that only "
    "stay where they are are not touched."))


@placed.case("book")
def book_puts_nothing_outside_the_hours(run):
    got = run([ADD, set_hours(480, 1080), book(0, 10), LIST])
    assert [got[2]["error"], got[3]["bookings"]] == ["outside_hours", []]


for command in ("add_room", "bookings", "rooms", "free", "messages"):
    placed.exempt_command(command, "it makes and moves no booking")
placed.exempt_command("cancel", "it only removes a booking")
placed.exempt_command("cancel_series", "it only removes bookings")
placed.exempt_command("set_hours", "it changes the hours and moves no booking")
placed.exempt_command("set_gap", "it changes a gap and moves no booking")
placed.exempt_command("set_quota", "it changes a quota and moves no booking")


def move(number, start, end, room="blue"):
    return {"do": "move", "booking": number, "room": room, "start": start, "end": end}


RED = {"do": "add_room", "room": "red", "seats": 2}

moving = statement("move", (
    "`move` with `booking`, `room`, `start` and `end` gives the booking of that number a new room and time and answers with "
    "`minutes` (see `minutes_of_placed_persons`). The booking keeps its number, `person` and `people`, and no new number is "
    "used up; its old room and time become free. All rules of `book` for the new room and time hold, with its errors: "
    "`bad_value` for `start` and `end` (see `booking_times`), `unknown_room`, `too_small` for its `people` in the new room, "
    "`outside_hours` (see `opening_hours`), `blocked` (see `bookings_put_only_outside_blocks`) and `taken`, and `past` for a new `start` before now or a booking that started before now "
    "(see `nothing_put_into_the_past` and `past_bookings_stay`). The booking's own old time is no obstacle: the new time may overlap "
    "it or be the same. The old room and time need not satisfy the rules any more. A booking that does not exist or was "
    "cancelled is `unknown_booking`."))


@moving.case()
def a_moved_booking_keeps_number_person_and_people(run):
    got = run([ADD, RED, {**book(0, 60, person="bo"), "people": 2}, move(1, 600, 660, "red"), LIST, {**LIST, "room": "red"},
               book(0, 60)])
    assert got[4]["bookings"] == []
    assert got[5]["bookings"] == [{"booking": 1, "start": 600, "end": 660, "person": "bo", "people": 2}]
    assert got[6]["booking"] == 2


@moving.case()
def its_own_old_time_is_no_obstacle_but_others_are(run):
    got = outcomes(run, ADD, book(100, 200), book(300, 400), move(1, 100, 200), move(1, 150, 250), move(1, 250, 301),
                   move(1, 200, 300))
    assert got[3:] == ["ok", "ok", "taken", "ok"]


@moving.case()
def the_rules_of_a_new_booking_hold(run):
    got = outcomes(run, ADD, RED, {**book(0, 60), "people": 3}, move(1, 0, 60, "red"), move(1, 0, 60, "green"),
                   move(1, 1400, 1441), move(1, -1, 60), move(1, 60, 60), move(1, 0, 60.0))
    assert got[3:] == ["too_small", "unknown_room", "outside_hours", "bad_value", "bad_value", "bad_value"]


@moving.case()
def only_existing_bookings_can_be_moved(run):
    got = outcomes(run, ADD, move(1, 0, 10), book(0, 10), cancel(1), move(1, 20, 30), move(0, 20, 30))
    assert [got[1], *got[4:]] == ["unknown_booking"] * 3


@moving.case()
def a_booking_outside_new_hours_can_be_moved_into_them(run):
    got = outcomes(run, ADD, book(0, 60), set_hours(480, 1080), move(1, 0, 60), move(1, 480, 540))
    assert got[3:] == ["outside_hours", "ok"]


@placed.case("move")
def move_puts_nothing_outside_the_hours(run):
    got = run([ADD, book(480, 500), set_hours(480, 1080), move(1, 0, 10), LIST])
    assert [got[3]["error"], got[4]["bookings"][0]["start"]] == ["outside_hours", 480]


minutes = standing("minutes_of_placed_persons", (
    "Every command that gives bookings a place and time answers, when accepted, with `minutes` in addition to its other "
    "fields: the sum of `end` - `start` over all bookings, in all rooms and at all times, not cancelled, whose `person` is "
    "the `person` of one of the bookings the command placed, as they are after the command. It is one number, also when "
    "several bookings are placed: each of their persons is counted once, so no booking is added twice. `people` does not "
    "multiply it. \"After the command\" means before the waiting requests are tried (see `waiting_requests_are_tried`), so what "
    "they book is not counted. A `book` that becomes a waiting request places no booking and answers no `minutes`."))


@minutes.case("book")
def book_answers_all_minutes_of_the_person(run):
    got = run([ADD, RED, book(0, 10), book(5000, 5030, "red"), book(100, 200, person="bo"), {**book(20, 25), "people": 8},
               cancel(1), book(30, 31)])
    assert [got[i]["minutes"] for i in (2, 3, 4, 5, 7)] == [10, 40, 100, 45, 36]


@minutes.case("move")
def move_answers_all_minutes_of_the_person_after_it(run):
    got = run([ADD, RED, book(0, 10), book(20, 40), book(100, 200, person="bo"), move(1, 600, 660, "red")])
    assert got[-1] == {"ok": True, "minutes": 80}


for command in ("add_room", "cancel", "cancel_series", "bookings", "rooms", "free", "set_hours", "set_gap", "set_quota",
                "messages"):
    minutes.exempt_command(command, "it gives no booking a place and time")


unchanged = standing("refused_changes_nothing", (
    "A refused command changes nothing at all: rooms, bookings, waiting requests, blocks, opening hours, quotas, the time within which to confirm, which bookings are confirmed, the present time and the numbers the next "
    "booking, the next waiting request and the next block get stay as they were, and no waiting request is tried."))


def state_stays(run, refused):
    """Whether everything that can be seen is the same after the refused commands as without them."""
    start = [ADD, RED, set_hours(0, 1000), book(0, 10), book(20, 30)]
    look = [{"do": "rooms"}, LIST, {**LIST, "room": "red"}, {"do": "messages", "person": "ann"}, book(40, 50), set_hours(0, 1440)]
    got = run([*start, *refused, *look])
    assert all(not a["ok"] for a in got[len(start):-len(look)])
    assert got[-len(look):] == run([*start, *look])[-len(look):]


@unchanged.case("add_room")
def refused_add_room_changes_nothing(run):
    state_stays(run, [{**ADD, "seats": 1}, {**RED, "room": "green", "seats": 0}])


@unchanged.case("book")
def refused_book_changes_nothing(run):
    state_stays(run, [book(5, 15), {**book(60, 70), "people": 9}, book(990, 1001), book(60, 70, "green")])


@unchanged.case("move")
def refused_move_changes_nothing(run):
    state_stays(run, [move(1, 25, 35), move(1, 60, 70, "green"), move(1, 990, 1001), move(9, 60, 70), move(1, 60, 60)])


@unchanged.case("cancel")
def refused_cancel_changes_nothing(run):
    state_stays(run, [cancel(9)])


@unchanged.case("set_hours")
def refused_set_hours_changes_nothing(run):
    state_stays(run, [set_hours(100, 100)])


for command in ("bookings", "rooms", "free", "messages"):
    unchanged.exempt_command(command, "it only reads, also when accepted")



def set_gap(minutes, room="blue"):
    return {"do": "set_gap", "room": room, "minutes": minutes}


setting_gap = statement("set_gap", (
    "`set_gap` with `room` and `minutes` sets the gap of that room: the minutes, for cleaning, that must lie between two of its "
    "bookings, and between one of its bookings and one of a room in its way (see `gap_between_bookings`), and between its bookings and blocks (see `bookings_put_only_outside_blocks`). Every room has its own gap, 0 when it is made. `minutes` must be there and be a "
    "whole number (JSON integer) of at least 0, with no upper limit, otherwise `bad_value`; a room that does not exist is "
    "`unknown_room`. It answers with `before`, `{\"minutes\"}`, the gap of the room until then. Bookings that already exist "
    "stay as they are, also those closer together than the new gap: they are listed, keep their time taken and can be "
    "cancelled (unless `past`)."))


@setting_gap.case()
def each_room_has_its_own_gap(run):
    got = run([ADD, RED, set_gap(15), set_gap(30, "red"), set_gap(100000), set_gap(0)])
    assert [a["before"]["minutes"] for a in got[2:]] == [0, 0, 15, 100000]


@setting_gap.case()
def bad_gaps_and_unknown_rooms_are_refused(run):
    bad = [set_gap(value) for value in (-1, 1.5, 15.0, "15", None, True)] + [{"do": "set_gap", "room": "blue"}]
    got = run([ADD, *bad, set_gap(5, "red"), set_gap(5, " blue"), set_gap(0)])
    assert [a["error"] for a in got[1:-1]] == ["bad_value"] * len(bad) + ["unknown_room"] * 2
    assert got[-1]["before"] == {"minutes": 0}


@setting_gap.case()
def existing_bookings_stay(run):
    got = run([ADD, book(0, 10), book(10, 20), set_gap(15), LIST, cancel(1)])
    assert [b["start"] for b in got[4]["bookings"]] == [0, 10]
    assert got[5] == {"ok": True}


gap = statement("gap_between_bookings", (
    "A booking put to a room is refused with `taken` when fewer minutes than the gap would lie between it and another booking "
    "of that room or of a room in its way (see `rooms_in_each_others_way`), before or after it: it needs `start` at least the "
    "other's `end` + gap, or `end` at most the other's `start` - gap. The gap is the room's own (see `set_gap`) towards a "
    "booking of the same room, and the larger of the two rooms' gaps towards a booking of another room in its way. Exactly the "
    "gap is enough. This also holds between bookings of different days. Gaps to opening, closing or bookings of rooms not in "
    "its way are not asked for, and a cancelled booking needs none. The same gap is kept from blocks, which is refused with `blocked` (see `bookings_put_only_outside_blocks`)."))


@gap.case()
def the_gap_is_needed_before_and_after(run):
    got = outcomes(run, ADD, set_gap(15), book(100, 200), book(214, 250), book(50, 86), book(200, 210), book(215, 250),
                   book(50, 85))
    assert got[2:] == [1, "taken", "taken", "taken", 2, 3]


@gap.case()
def the_gap_holds_across_days_but_not_across_rooms_or_hours(run):
    got = outcomes(run, ADD, RED, set_gap(60), book(1380, 1440), book(1440, 1500), book(1440, 1500, "red"), book(0, 10),
                   cancel(1), book(1440, 1500))
    assert got[3:] == [1, "taken", 2, 3, "ok", 4]


kept_gap = standing("bookings_put_only_with_the_gap", (
    "No command puts a booking closer to another booking of its room, or of a room in its way, than the gap valid at that "
    "moment (see `gap_between_bookings`): a command that makes or moves a booking refuses such a time with `taken`, by the gaps "
    "of the room it is put to and of the other booking's room. Bookings that only stay where they are are not touched."))


@kept_gap.case("book")
def book_leaves_the_gap(run):
    assert outcomes(run, ADD, book(0, 10), set_gap(5), book(14, 20), book(15, 20))[3:] == ["taken", 2]


@kept_gap.case("move")
def move_leaves_the_gap_of_the_new_room_but_none_to_itself(run):
    got = outcomes(run, ADD, RED, set_gap(30, "red"), book(0, 60, "red"), book(200, 260), move(2, 89, 100, "red"),
                   move(2, 90, 100, "red"), move(2, 101, 111, "red"))
    assert got[5:] == ["taken", "ok", "ok"]


for command in ("add_room", "bookings", "rooms", "free", "messages"):
    kept_gap.exempt_command(command, "it makes and moves no booking")
kept_gap.exempt_command("cancel", "it only removes a booking")
kept_gap.exempt_command("cancel_series", "it only removes bookings")
kept_gap.exempt_command("set_hours", "it changes the hours and moves no booking")
kept_gap.exempt_command("set_gap", "it changes a gap and moves no booking")
kept_gap.exempt_command("set_quota", "it changes a quota and moves no booking")


@unchanged.case("set_gap")
def refused_set_gap_changes_nothing(run):
    state_stays(run, [set_gap(-1), set_gap(20, "green")])
    assert run([ADD, set_gap(7), set_gap(-1), set_gap(0)])[-1]["before"] == {"minutes": 7}


def set_quota(minutes, person="ann"):
    return {"do": "set_quota", "person": person, "minutes": minutes}


@unchanged.case("set_quota")
def refused_set_quota_changes_nothing(run):
    state_stays(run, [set_quota(-1), set_quota("0")])
    assert run([set_quota(7), set_quota(-1), set_quota(None)])[-1]["before"] == {"minutes": 7}


def free(day=None, room="blue"):
    return {"do": "free", "room": room, **({} if day is None else {"day": day})}


def stretches(answer):
    return [(s["start"], s["end"]) for s in answer["free"]]


free_list = statement("free", (
    "`free` with `room` and optionally `day` (see `day_and_week`) only reads and answers with `free`, the list of "
    "`{\"start\", \"end\"}` of the longest possible stretches of that day in which any booking of the room would be accepted, "
    "earliest first. `start` and `end` are minutes counted from the beginning of day 0, as in `book`, and `end` is not part of "
    "the stretch. A stretch is never empty and never reaches into another day; stretches that could be one are one. A day "
    "with no free minute has the empty list. A room that does not exist is `unknown_room`."))


@free_list.case()
def the_times_between_the_bookings_are_free(run):
    got = run([ADD, RED, book(600, 660), book(480, 540), book(660, 700), book(0, 1440, "red"), free(0), free(0, "red")])
    assert got[-2] == {"ok": True, "free": [{"start": 0, "end": 480}, {"start": 540, "end": 600}, {"start": 700, "end": 1440}]}
    assert got[-1] == {"ok": True, "free": []}


@free_list.case()
def every_day_has_its_own_minutes(run):
    got = run([ADD, book(1500, 1560), free(1), free(2), free()])
    assert [stretches(a) for a in got[2:]] == [[(1440, 1500), (1560, 2880)], [(2880, 4320)], [(0, 1440)]]


@free_list.case()
def only_existing_rooms_are_asked_about(run):
    assert outcomes(run, ADD, free(0, "red"), free(0, " blue")) == ["ok", "unknown_room", "unknown_room"]


true_free = standing("free_follows_the_rules_of_time", (
    "Every rule about when a booking is possible counts for `free`, also rules added later, except rules about people (how "
    "many come, who books): a booking of any `start` and `end` within a listed stretch is accepted when its people allow it, "
    "and no booking reaching outside the stretches is. So far these rules are `booking_times`, `opening_hours`, `no_overlap`, "
    "`gap_between_bookings`, `bookings_put_only_outside_blocks`, `rooms_in_each_others_way` and `nothing_put_into_the_past` (so no stretch begins before now). A booking that exists keeps its time and gap taken also when it lies outside the hours; "
    "gaps count from bookings of other days too, and from blocks (see `bookings_put_only_outside_blocks`). Whatever a command changes about bookings or rules, `free` shows it."))


@true_free.case("book", "set_hours", "set_gap")
def free_keeps_hours_and_gaps(run):
    got = run([ADD, set_hours(480, 1080), set_gap(15), book(600, 660), book(1000, 1080), free(0)])
    assert stretches(got[-1]) == [(480, 585), (675, 985)]


@true_free.case("book", "set_hours", "set_gap")
def the_whole_stretch_and_no_minute_more_can_be_booked(run):
    start = [ADD, set_hours(480, 1080), set_gap(15), book(600, 660)]
    got = outcomes(run, *start, book(479, 585), book(480, 586), book(674, 1080), book(675, 1081), book(480, 585), book(675, 1080))
    assert got[4:] == ["outside_hours", "taken", "taken", "outside_hours", 2, 3]


@true_free.case("book", "set_gap")
def gaps_reach_into_the_next_and_previous_day(run):
    got = run([ADD, set_gap(60), book(1380, 1440), book(2890, 2900), free(1)])
    assert stretches(got[-1]) == [(1500, 2830)]


@true_free.case("book", "set_hours", "set_gap")
def bookings_outside_new_hours_still_count(run):
    got = run([ADD, book(400, 470), book(1100, 1200), set_hours(480, 1080), set_gap(30), free(0)])
    assert stretches(got[-1]) == [(500, 1070)]


@true_free.case("move", "cancel")
def moved_and_cancelled_bookings_free_their_time(run):
    got = run([ADD, book(0, 60), book(100, 200), move(1, 300, 400), cancel(2), free(0)])
    assert stretches(got[-1]) == [(0, 300), (400, 1440)]


@true_free.case("add_room")
def a_new_room_is_free_all_day(run):
    assert stretches(run([ADD, free(0)])[-1]) == [(0, 1440)]


@true_free.case("free")
def people_and_seats_do_not_matter(run):
    got = run([RED, {**free(0, "red"), "people": 99, "person": "bo"}])
    assert stretches(got[-1]) == [(0, 1440)]


@true_free.case("set_quota", "free")
def quotas_are_about_who_books_and_leave_free_alone(run):
    assert stretches(run([ADD, set_quota(0), {**free(0), "person": "ann"}])[-1]) == [(0, 1440)]


for command in ("bookings", "rooms", "messages"):
    true_free.exempt_command(command, "it changes no booking and no rule of time")


def series(start, end, times=2):
    return {**book(start, end), "do": "book_series", "every": 1, "times": times}


@placed.case("book_series")
def book_series_puts_nothing_outside_the_hours(run):
    got = run([ADD, set_hours(480, 1080), series(0, 10), LIST])
    assert [got[2]["error"], got[3]["bookings"]] == ["outside_hours", []]


@kept_gap.case("book_series")
def book_series_leaves_the_gap(run):
    got = outcomes(run, ADD, book(1440, 1450), set_gap(5), series(1454, 1460, times=1), series(14, 20), series(1455, 1460, times=1))
    assert got[3:5] == ["taken", "taken"]
    assert got[5] == "ok"


@minutes.case("book_series")
def book_series_counts_each_person_once(run):
    got = run([ADD, book(0, 10), series(100, 130, times=3)])
    assert got[-1]["minutes"] == 100


@unchanged.case("book_series")
def refused_book_series_changes_nothing(run):
    state_stays(run, [series(5, 15), series(990, 1001), {**series(60, 70), "people": 9}, series(60, 70, times=0)])


@unchanged.case("cancel_series")
def refused_cancel_series_changes_nothing(run):
    state_stays(run, [{"do": "cancel_series", "series": 1}])


@true_free.case("book_series", "cancel_series")
def series_take_and_free_their_times(run):
    got = run([ADD, series(0, 60), free(1), {"do": "cancel_series", "series": 1}, free(1)])
    assert [stretches(got[i]) for i in (2, 4)] == [[(1500, 2880)], [(1440, 2880)]]

placed.exempt_command("waiting", "it makes and moves no booking of its own")
placed.exempt_command("cancel_waiting", "it makes and moves no booking of its own")
minutes.exempt_command("waiting", "it gives no booking a place and time")
minutes.exempt_command("cancel_waiting", "it gives no booking a place and time")
true_free.exempt_command("waiting", "it changes no booking and no rule of time")
true_free.exempt_command("cancel_waiting", "it changes no booking and no rule of time")
kept_gap.exempt_command("waiting", "it makes and moves no booking of its own")
kept_gap.exempt_command("cancel_waiting", "it makes and moves no booking of its own")
unchanged.exempt_command("waiting", "it only reads, also when accepted")


@unchanged.case("cancel_waiting", "book")
def refused_commands_leave_the_waiting_requests(run):
    ask = {"do": "waiting", "room": "blue"}
    wait = {**book(0, 10), "wait": True}
    refused = [{"do": "cancel_waiting", "waiting": 9}, {**wait, "people": 9}, {**wait, "wait": 1}]
    got = run([ADD, book(0, 10), wait, *refused, ask, wait])
    assert not any(a["ok"] for a in got[3:6])
    assert [w["waiting"] for w in got[6]["waiting"]] == [1]
    assert got[7] == {"ok": True, "waiting": 2}


def block(start, end, room="blue"):
    return {"do": "block", "room": room, "start": start, "end": end}


@unchanged.case("block", "unblock")
def refused_block_commands_change_nothing(run):
    look = [{"do": "blocks", "room": "blue"}, LIST, block(500, 600)]
    refused = [block(0, 100, "green"), block(10, 10), {"do": "unblock", "block": 9}]
    start = [ADD, book(0, 10), block(100, 200)]
    got = run([*start, *refused, *look])
    assert not any(a["ok"] for a in got[3:6])
    assert got[6:] == run([*start, *look])[3:]


@true_free.case("block", "unblock", "set_gap")
def blocks_and_the_gap_around_them_are_not_free(run):
    got = run([ADD, set_gap(30), block(600, 700), block(650, 720), block(1400, 1500), free(0), free(1),
               {"do": "unblock", "block": 1}, free(0)])
    assert stretches(got[5]) == [(0, 570), (750, 1370)]
    assert stretches(got[6]) == [(1530, 2880)]
    assert stretches(got[8]) == [(0, 620), (750, 1370)]


@true_free.case("block", "book")
def blocks_and_bookings_together_leave_the_rest_free(run):
    got = run([ADD, set_gap(10), block(100, 200), book(210, 300), book(50, 90), free(0)])
    assert stretches(got[-1]) == [(0, 40), (310, 1440)]


placed.exempt_command("block", "it makes and moves no booking of its own")
placed.exempt_command("unblock", "it makes and moves no booking of its own")
placed.exempt_command("blocks", "it makes and moves no booking of its own")
minutes.exempt_command("block", "it gives no booking a place and time")
minutes.exempt_command("unblock", "it gives no booking a place and time")
minutes.exempt_command("blocks", "it gives no booking a place and time")
kept_gap.exempt_command("block", "it makes and moves no booking of its own")
kept_gap.exempt_command("unblock", "it makes and moves no booking of its own")
kept_gap.exempt_command("blocks", "it makes and moves no booking of its own")
unchanged.exempt_command("blocks", "it only reads, also when accepted")
true_free.exempt_command("blocks", "it changes no booking and no rule of time")


@unchanged.case("remove_room")
def refused_remove_room_changes_nothing(run):
    state_stays(run, [{"do": "remove_room", "room": "green"}, {"do": "remove_room", "room": " blue"}])


@true_free.case("remove_room")
def a_room_made_again_is_free_all_day(run):
    got = run([ADD, set_gap(30), book(600, 660), block(0, 10), {"do": "remove_room", "room": "blue"}, ADD, free(0)])
    assert stretches(got[-1]) == [(0, 1440)]


for rule in (placed, kept_gap):
    rule.exempt_command("remove_room", "it only removes bookings and a room")
minutes.exempt_command("remove_room", "it gives no booking a place and time")


def swap(first, second):
    return {"do": "swap", "first": first, "second": second}


@placed.case("swap")
def swap_puts_nothing_outside_the_hours(run):
    got = run([ADD, book(0, 10), book(500, 510), set_hours(480, 1080), swap(1, 2), LIST])
    assert [got[4]["error"], [b["booking"] for b in got[5]["bookings"]]] == ["outside_hours", [1, 2]]


@kept_gap.case("swap")
def swap_leaves_the_gap_between_the_two(run):
    got = outcomes(run, ADD, book(0, 10), book(12, 30), set_gap(5), swap(1, 2), set_gap(2), swap(1, 2))
    assert [got[4], got[6]] == ["taken", "ok"]


@minutes.case("swap")
def swap_counts_each_person_once(run):
    got = run([ADD, book(0, 10), book(20, 50), book(100, 105), book(200, 300, person="bo"), swap(1, 2), swap(1, 4)])
    assert [got[5]["minutes"], got[6]["minutes"]] == [45, 145]


@unchanged.case("swap")
def refused_swap_changes_nothing(run):
    state_stays(run, [swap(1, 1), swap(1, 9)])
    start = [ADD, RED, book(0, 10), {**book(0, 10, "red"), "person": "bo"}, {"do": "set_quota", "person": "ann", "minutes": 0}]
    look = [LIST, {**LIST, "room": "red"}, {"do": "messages", "person": "ann"}, {"do": "messages", "person": "bo"}]
    got = run([*start, swap(1, 2), *look])
    assert got[len(start)] == {"ok": False, "error": "over_quota"}
    assert got[len(start) + 1:] == run([*start, *look])[len(start):]


@true_free.case("swap")
def swapped_bookings_leave_the_same_times_taken(run):
    got = run([ADD, {**RED, "seats": 8}, book(0, 60), book(100, 130, "red"), swap(1, 2), free(0), free(0, "red")])
    assert stretches(got[5]) == [(60, 1440)]
    assert stretches(got[6]) == [(0, 100), (130, 1440)]


placed.exempt_command("find", "it makes and moves no booking")
kept_gap.exempt_command("find", "it makes and moves no booking")
minutes.exempt_command("find", "it gives no booking a place and time")
true_free.exempt_command("find", "it changes no booking and no rule of time")


@unchanged.case("find")
def refused_find_changes_nothing(run):
    look = {"do": "find", "people": 9, "minutes": 1}
    state_stays(run, [look, {**look, "people": 0}])


placed.exempt_command("join", "it makes and moves no booking")
kept_gap.exempt_command("join", "it makes and moves no booking")
minutes.exempt_command("join", "it gives no booking a place and time")


JOIN = {"do": "join", "room": "hall", "parts": ["blue", "red"]}


@unchanged.case("join")
def refused_join_changes_nothing(run):
    bad = [{**JOIN, "room": "red"}, {**JOIN, "parts": ["blue", "green"]}, {**JOIN, "parts": ["blue"]}]
    state_stays(run, bad)
    assert run([ADD, *bad, {"do": "bookings", "room": "hall"}])[-1] == {"ok": False, "error": "unknown_room"}


@true_free.case("join", "block")
def a_joined_room_is_free_only_when_all_its_parts_are(run):
    got = run([ADD, RED, set_gap(10, "red"), book(100, 200), {**book(300, 400), "room": "red"}, block(600, 700, "red"), JOIN,
               free(0, "hall"), free(0)])
    assert stretches(got[-2]) == [(0, 100), (200, 290), (410, 590), (710, 1440)]
    assert stretches(got[-1]) == [(0, 100), (200, 1440)]


@true_free.case("now", "free", "find")
def no_time_before_now_is_free(run):
    hours = set_hours(480, 1080)
    look = {"do": "find", "people": 1, "minutes": 60}
    got = run([ADD, hours, book(500, 700), {"do": "now", "time": 600}, free(0), look, {"do": "now", "time": 800}, free(0),
               {"do": "now", "time": 1100}, free(0), look])
    assert [stretches(got[i]) for i in (4, 7, 9)] == [[(700, 1080)], [(800, 1080)], []]
    assert [got[5]["start"], got[10]["error"]] == [700, "nothing_free"]


@unchanged.case("now")
def refused_now_changes_nothing(run):
    state_stays(run, [{"do": "now", "time": -1}, {"do": "now", "time": "100"}])
    got = run([ADD, {"do": "now", "time": 100}, {"do": "now", "time": 50}, book(99, 110), book(100, 110)])
    assert [got[3]["error"], got[4]["ok"]] == ["past", True]


placed.exempt_command("now", "it makes and moves no booking")
kept_gap.exempt_command("now", "it makes and moves no booking")
minutes.exempt_command("now", "it gives no booking a place and time")


@unchanged.case("confirm", "set_confirm", "now")
def refused_confirm_commands_change_nothing(run):
    def confirm(number):
        return {"do": "confirm", "booking": number}

    def set_confirm(minutes):
        return {"do": "set_confirm", "minutes": minutes}

    got = run([ADD, book(50, 60), book(70, 80), set_confirm(100), confirm(1), confirm(9), set_confirm(0),
               {"do": "now", "time": -1}, LIST, {"do": "now", "time": 0}, LIST])
    assert [a["ok"] for a in got[5:8]] == [False] * 3
    assert [[b["booking"] for b in got[i]["bookings"]] for i in (8, 10)] == [[1, 2], [1]]


for statement_about_placing in (placed, kept_gap):
    statement_about_placing.exempt_command("confirm", "it makes and moves no booking")
    statement_about_placing.exempt_command("set_confirm", "it makes and moves no booking")
minutes.exempt_command("confirm", "it gives no booking a place and time")
minutes.exempt_command("set_confirm", "it gives no booking a place and time")
true_free.exempt_command("confirm", "it changes no booking's time and no rule about when a booking is possible")
true_free.exempt_command("set_confirm", "it changes no booking and no rule about when a booking is possible")

placed.exempt_command("usage", "it only reads and puts no booking anywhere")

minutes.exempt_command("usage", "it gives no booking a place and time; its `minutes` are those of a room, not of a person")

unchanged.exempt_command("usage", "it only reads, also when accepted")

kept_gap.exempt_command("usage", "it only reads and puts no booking anywhere")

true_free.exempt_command("usage", "it changes no booking and no rule of time")


placed.exempt_command("rename_person", "it puts no booking to a time")
minutes.exempt_command("rename_person", "it gives no booking a place or time")
kept_gap.exempt_command("rename_person", "it puts no booking to a time")
true_free.exempt_command("rename_person", "it changes no rule of time and no room or time of a booking")


@unchanged.case("rename_person", "book", "bookings")
def a_refused_rename_changes_nothing(run):
    book = {"do": "book", "room": "blue", "start": 0, "end": 10, "person": "ann"}
    got = run([{"do": "add_room", "room": "blue", "seats": 8}, book, {"do": "rename_person", "person": "ann"},
               {"do": "bookings", "room": "blue"}])
    assert [got[2]["error"], got[3]["bookings"][0]["person"]] == ["bad_value", "ann"]


placed.exempt_command("plan", "it only reads and puts no booking anywhere")
minutes.exempt_command("plan", "it gives no booking a place and time")
unchanged.exempt_command("plan", "it only reads, also when accepted")
kept_gap.exempt_command("plan", "it only reads and puts no booking anywhere")
true_free.exempt_command("plan", "it changes no booking and no rule of time")
