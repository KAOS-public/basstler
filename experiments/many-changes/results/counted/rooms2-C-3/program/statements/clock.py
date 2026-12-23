from kit import standing, statement

from shared import PLAN
from shared import (ADD, BLOCK, BLOCKS, BOOK, CANCEL, CANCEL_SERIES, CANCEL_WAITING, FIND, FREE, GAP, HOURS, JOINED, LIST, MOVE,
                    OK, QUOTA, ROOMS, SERIES, SWAP, UNBLOCK, USAGE, WAIT, WAITING, at, booked, closed, found, made, refused, request, shut,
                    used, waits)

DAY = 1440
PAST = refused("past")
MESSAGES = {"do": "messages", "person": "ann"}
REMOVE = {"do": "remove_room", "room": "blue"}
EARLY = {**BOOK, "start": 100, "end": 200}
LATE = {**BOOK, "start": 700, "end": 800}


def numbers(answer):
    return [b["booking"] for b in answer["bookings"]]


def told(answer):
    return [(m["kind"], m["booking"]) for m in answer["messages"]]


clock = statement(
    "now",
    "`now` tells the program the present time, `time`, counted in minutes from the beginning of day 0: a JSON integer (true, "
    "600.0 and \"600\" are not) not smaller than the present time it has, otherwise, also when the field is missing, "
    "`bad_value`, and the time stays. At the start the present time is 0. The same time can be told again.",
)


@clock.case()
def the_time_only_goes_forward(run):
    wrong = [at(n) for n in (599, 0, -1, 600.0, 700.5, "700", True, None)] + [{"do": "now"}]
    answers = run([at(0), at(600), at(600), *wrong, at(601)])
    assert answers == [OK] * 3 + [refused("bad_value")] * len(wrong) + [OK]


@clock.case()
def at_the_start_it_is_zero(run):
    assert run([at(-1), ADD, {**BOOK, "start": 0, "end": 1}]) == [refused("bad_value"), OK, booked(1, 1)]


ahead = standing(
    "nothing_starts_in_the_past",
    "No command books, moves or blocks anything to a time whose start is before the present time (see `now`), also no "
    "command added later; it is refused with `past`. A start equal to the present time is allowed, also when the time of "
    "day is all that differs from a later day. A refused command makes no waiting request.",
)


@ahead.case("book")
def book_starts_now_or_later(run):
    answers = run([ADD, at(600), {**WAIT, "start": 599, "end": 700}, WAITING, {**BOOK, "start": 600, "end": 660}])
    assert answers[2:] == [PAST, {"ok": True, "waiting": []}, booked(1)]


@ahead.case("book_series")
def a_series_that_begins_in_the_past_books_nothing(run):
    answers = run([ADD, at(541), SERIES, LIST, {**SERIES, "start": 541}])
    assert answers[2] == PAST and answers[3]["bookings"] == []
    assert answers[4] == made(1, [1, 2, 3], 177)


@ahead.case("move")
def move_does_not_go_into_the_past(run):
    answers = run([ADD, LATE, at(600), {**MOVE, "start": 599}, MOVE])
    assert answers[3:] == [PAST, {"ok": True, "minutes": 60}]


@ahead.case("swap")
def swap_does_not_put_a_booking_into_the_past(run):
    answers = run([ADD, EARLY, LATE, at(150), SWAP, {**SWAP, "first": 2, "second": 1}, LIST])
    assert answers[4:6] == [PAST, PAST]
    assert [(b["booking"], b["start"]) for b in answers[6]["bookings"]] == [(1, 100), (2, 700)]


@ahead.case("block")
def block_starts_now_or_later(run):
    answers = run([ADD, at(601), BLOCK, BLOCKS, {**BLOCK, "start": 601}])
    assert answers[2:] == [PAST, {"ok": True, "blocks": []}, closed(1)]


@ahead.case("now", "free", "find")
def free_and_find_offer_no_time_before_now(run):
    answers = run([ADD, at(600), FREE, FIND, at(DAY), FREE, FIND])
    assert answers[2:4] == [{"ok": True, "free": [{"start": 600, "end": DAY}]}, found(600)]
    assert answers[5:] == [{"ok": True, "free": []}, refused("nothing_free")]


for command in ("add_room", "join", "remove_room"):
    ahead.exempt_command(command, "it puts nothing to a time")
for command in ("cancel", "cancel_series", "cancel_waiting", "unblock"):
    ahead.exempt_command(command, "it only ends things")
for command in ("set_hours", "set_gap", "set_quota"):
    ahead.exempt_command(command, "it sets a rule and puts nothing to a time")
for command in ("bookings", "rooms", "waiting", "blocks", "messages"):
    ahead.exempt_command(command, "it only reads")


started = standing(
    "started_bookings_stay",
    "A booking that has started, that is whose start is before the present time (see `now`; a start equal to it has not), "
    "can no longer be cancelled, moved, swapped or confirmed, also by commands added later: `past`, also when it has long ended. A "
    "`swap` is refused when either of the two has started. `cancel_series` and `block` leave such bookings as they are and "
    "do not count them, and `now` does not cancel them for lack of a confirmation. `remove_room` removes them, without a message. Otherwise they stay bookings like others: listed by "
    "`bookings`, holding their time and gap, and counting for quotas and minutes.",
)


@started.case("cancel")
def a_started_booking_is_not_cancelled(run):
    assert run([ADD, BOOK, at(540), CANCEL])[-1] == OK
    assert run([ADD, BOOK, at(541), CANCEL])[-1] == PAST
    answers = run([ADD, BOOK, at(5000), CANCEL, {**CANCEL, "booking": 9}, LIST])
    assert answers[3:5] == [PAST, refused("unknown_booking")] and numbers(answers[5]) == [1]


@started.case("move")
def a_started_booking_is_not_moved(run):
    later = {**MOVE, "start": 900, "end": 960}
    answers = run([ADD, BOOK, at(541), later, {**later, "room": "red"}, {**later, "booking": 9}, LIST])
    assert answers[3:6] == [PAST, refused("unknown_room"), refused("unknown_booking")]
    assert [(b["start"], b["end"]) for b in answers[6]["bookings"]] == [(540, 600)]


@started.case("swap")
def a_started_booking_is_not_swapped(run):
    answers = run([ADD, EARLY, LATE, at(101), SWAP, {**SWAP, "second": 9}])
    assert answers[4:] == [PAST, refused("unknown_booking")]


@started.case("cancel_series")
def cancel_series_leaves_and_does_not_count_them(run):
    answers = run([ADD, SERIES, at(541), CANCEL_SERIES, LIST, CANCEL_SERIES, MESSAGES])
    assert answers[3] == {"ok": True, "cancelled": 2} and numbers(answers[4]) == [1]
    assert answers[5] == refused("unknown_series")
    assert told(answers[6])[3:] == [("cancelled", 2), ("cancelled", 3)]


@started.case("block")
def block_leaves_them(run):
    soon = {**BOOK, "start": 620, "end": 660}
    answers = run([ADD, BOOK, soon, at(550), {**BLOCK, "start": 550, "end": 700}, LIST, MESSAGES])
    assert answers[4] == closed(1) and numbers(answers[5]) == [1]
    assert told(answers[6])[2:] == [("cancelled", 2)]


@started.case("remove_room")
def remove_room_drops_them_silently(run):
    answers = run([ADD, EARLY, LATE, at(101), REMOVE, MESSAGES, CANCEL, ADD, LIST])
    assert told(answers[5]) == [("booked", 1), ("booked", 2), ("cancelled", 2)]
    assert answers[6] == refused("unknown_booking") and answers[8]["bookings"] == []


@started.case("book", "set_quota", "bookings", "free")
def they_still_hold_their_time_and_count(run):
    answers = run([ADD, BOOK, at(550), LIST, {**BOOK, "start": 550}, FREE, {**QUOTA, "minutes": 60}, LATE, LIST])
    assert numbers(answers[3]) == [1] and answers[4] == refused("taken")
    assert answers[5]["free"] == [{"start": 600, "end": DAY}]
    assert answers[7] == refused("over_quota")


for command in ("add_room", "join", "rooms", "set_hours", "set_gap", "find", "cancel_waiting", "unblock", "blocks", "waiting",
                "messages"):
    started.exempt_command(command, "it neither changes nor ends a booking")
started.exempt_command("book_series", "it only makes new bookings")


expiring = statement(
    "waiting_requests_end_when_started",
    "A waiting request whose start is before the present time (see `now`; a start equal to it is not) ends, without a "
    "message: it is never booked, `waiting` lists it no more and `cancel_waiting` answers `unknown_waiting`.",
)


@expiring.case()
def a_request_ends_when_its_start_has_passed(run):
    given = [ADD, BOOK, WAIT, at(540), WAITING, at(541), WAITING, CANCEL_WAITING, MESSAGES]
    answers = run(given)
    assert answers[4] == {"ok": True, "waiting": [request(1)]}
    assert answers[6] == {"ok": True, "waiting": []} and answers[7] == refused("unknown_waiting")
    assert told(answers[8]) == [("booked", 1)]


@expiring.case()
def an_ended_request_is_never_booked_and_its_number_not_reused(run):
    over = {**WAIT, "start": 550, "end": 700}
    later = {**WAIT, "start": 560, "end": 570}
    answers = run([ADD, BOOK, over, at(551), REMOVE, ADD, LIST, {**BOOK, "start": 600, "end": 660}, later])
    assert answers[6]["bookings"] == []
    assert answers[7:] == [booked(2), booked(3, 70)]
    answers = run([ADD, BOOK, over, at(551), {**BOOK, "start": 600, "end": 660}, {**WAIT, "start": 600, "end": 660}])
    assert answers[-1] == waits(2)




ahead.exempt_command("confirm", "it puts nothing to a time")
ahead.exempt_command("set_confirm", "it puts nothing to a time")
started.exempt_command("set_confirm", "it neither changes nor ends a booking")


@started.case("confirm", "now")
def a_started_booking_is_neither_confirmed_nor_cancelled_for_it(run):
    given = [ADD, BOOK, {"do": "set_confirm", "minutes": 120}, at(541), {"do": "confirm", "booking": 1}, at(600), LIST]
    answers = run(given)
    assert answers[4] == PAST and numbers(answers[6]) == [1]


@started.case("usage")
def started_bookings_count_for_usage(run):
    assert run([ADD, BOOK, at(5000), USAGE])[-1] == used(("blue", 60))


ahead.exempt_command("usage", "it only reads")


ahead.exempt_command("rename_person", "it puts no booking to a place or time")


@started.case("rename_person")
def a_started_booking_is_renamed_too(run):
    answers = run([{"do": "add_room", "room": "blue", "seats": 8},
                   {"do": "book", "room": "blue", "start": 540, "end": 600, "person": "ann"},
                   {"do": "now", "time": 900}, {"do": "rename_person", "person": "ann", "name": "anna"},
                   {"do": "bookings", "room": "blue"}])
    assert [b["person"] for b in answers[-1]["bookings"]] == ["anna"]


@started.case("plan")
def plan_lists_started_bookings(run):
    answers = run([ADD, BOOK, at(1000), PLAN])
    assert [b["booking"] for b in answers[-1]["bookings"]] == [1]


ahead.exempt_command("plan", "it only reads")
