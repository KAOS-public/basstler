from kit import standing, statement

from shared import SWAP
from shared import (ADD, BLOCK, BOOK, CANCEL, CANCEL_SERIES, CANCEL_WAITING, GAP, HOURS, LIST, MOVE, OK, QUOTA, SERIES, WAIT, WAITING,
                    UNBLOCK, booked, closed, refused, request, waits)

MESSAGES = {"do": "messages", "person": "ann"}
NONE_WAITING = {"ok": True, "waiting": []}
BOB = {**WAIT, "person": "bob"}


def listed(*requests):
    return {"ok": True, "waiting": list(requests)}


def booked_as(answer):
    return [(b["booking"], b["person"]) for b in answer["bookings"]]


making = statement(
    "waiting_requests",
    "`book` can carry `wait`, a JSON boolean (1, \"true\" and null are not), otherwise `bad_value`; without the field it is "
    "false. When a booking with `wait` true would be refused with `taken`, it is instead accepted as a waiting request for "
    "that room, start, end, person and people, and the answer is `{\"ok\": true, \"waiting\": n}` with its number: 1, 2, 3, "
    "... over all rooms, a number never given again. Every other error refuses it as without `wait`. A booking that can be "
    "made is made as without `wait`. A waiting request is no booking: it takes no booking number, blocks no time, counts "
    "for no quota and no minutes, is not listed by `bookings` and sends no message. Only `book` makes waiting requests; "
    "`book_series` and `move` do not read `wait`.",
)


@making.case()
def only_taken_makes_a_request(run):
    given = [ADD, WAIT, WAIT, WAIT, {**WAIT, "people": 9}, {**WAIT, "room": "red"}, HOURS, {**WAIT, "start": 60, "end": 120},
             {**QUOTA, "minutes": 0}, WAIT, LIST, MESSAGES]
    answers = run(given)
    assert answers[1:6] == [booked(1), waits(1), waits(2), refused("too_small"), refused("unknown_room")]
    assert answers[7] == refused("outside_hours") and answers[9] == refused("over_quota")
    assert booked_as(answers[10]) == [(1, "ann")] and len(answers[11]["messages"]) == 1


@making.case()
def wait_must_be_true_or_false(run):
    wrong = [1, 0, "true", None, [True]]
    answers = run([ADD, BOOK] + [{**BOOK, "wait": w} for w in wrong] + [{**BOOK, "wait": False}, WAITING])
    assert answers[2:] == [refused("bad_value")] * len(wrong) + [refused("taken"), NONE_WAITING]


@making.case()
def a_series_and_a_move_never_wait(run):
    later = {**BOOK, "start": 600, "end": 660}
    answers = run([ADD, BOOK, later, {**SERIES, "wait": True}, {**MOVE, "wait": True}, WAITING])
    assert answers[3:] == [refused("taken"), refused("taken"), NONE_WAITING]


listing = statement(
    "waiting_list",
    "`waiting` answers with `waiting`, the list of `{\"waiting\", \"start\", \"end\", \"person\", \"people\"}` of the waiting "
    "requests for the room `room` that have not ended, the highest number first. A `room` that no room has, or a missing "
    "one, is `unknown_room`.",
)


@listing.case()
def lists_the_requests_of_one_room(run):
    red = {**ADD, "room": "red"}
    early = {**BOB, "start": 500, "end": 550, "people": 3}
    answers = run([ADD, red, BOOK, {**BOOK, "room": "red"}, WAIT, {**WAIT, "room": "red"}, early, WAITING])
    assert answers[-1] == listed(request(3, 500, 550, "bob", 3), request(1))


@listing.case()
def only_an_existing_room_has_a_list(run):
    given = [{**WAITING, "room": "red"}, {**WAITING, "room": " blue "}, {"do": "waiting"}]
    assert run([ADD, *given])[1:] == [refused("unknown_room")] * 3


cancelling = statement(
    "cancel_waiting",
    "`cancel_waiting` ends the waiting request with the number `waiting`. A number that no request has, or whose request "
    "has ended (cancelled, booked, started, see `waiting_requests_end_when_started`, or its room removed, see `remove_room`), is `unknown_waiting`, as is a `waiting` that is not a JSON integer (true and 1.0 are "
    "not) or is missing.",
)


@cancelling.case()
def a_cancelled_request_is_never_booked(run):
    answers = run([ADD, BOOK, WAIT, CANCEL_WAITING, CANCEL, WAITING, LIST, WAIT, WAIT])
    assert answers[3:7] == [OK, OK, NONE_WAITING, {"ok": True, "bookings": []}]
    assert answers[7:] == [booked(2), waits(2)]


@cancelling.case()
def only_a_waiting_request_is_cancelled(run):
    given = [{**CANCEL_WAITING, "waiting": n} for n in (9, 0, True, 1.0, "1", [1], None)] + [{"do": "cancel_waiting"}]
    answers = run([ADD, BOOK, WAIT, *given, CANCEL, CANCEL_WAITING])
    assert answers[3:-2] == [refused("unknown_waiting")] * len(given)
    assert answers[-1] == refused("unknown_waiting")


retrying = standing(
    "waiting_is_tried_after_every_command",
    "After every accepted command, whatever command it is, also one added later, all waiting requests are tried once, in "
    "the order of their numbers, the lowest first. Each that can now be booked under all rules for a new booking, also "
    "those added later, given the bookings made before it in this round, becomes a normal booking with the next booking "
    "number, sends its person the message `booked`, and ends as a waiting request. The others keep waiting. The answer of "
    "the command does not mention this: it is what it would be before the round. A refused command starts no round. In the "
    "program `answer` calls `try_waiting` for every accepted command.",
)


@retrying.case("cancel")
def requests_are_booked_in_the_order_of_their_numbers(run):
    long = {**WAIT, "end": 660, "person": "cid"}
    short = {**WAIT, "start": 600, "end": 660, "person": "dee"}
    other = {**BOOK, "start": 600, "end": 660, "person": "eve"}
    answers = run([ADD, BOOK, other, BOB, long, short, CANCEL, LIST, WAITING, {**CANCEL, "booking": 2}, LIST, WAITING])
    assert answers[6] == OK
    assert booked_as(answers[7]) == [(3, "bob"), (2, "eve")]
    assert answers[8] == listed(request(3, 600, 660, "dee"), request(2, 540, 660, "cid"))
    assert booked_as(answers[10]) == [(3, "bob"), (4, "dee")]
    assert answers[11] == listed(request(2, 540, 660, "cid"))


@retrying.case("move")
def a_move_frees_time_and_answers_without_the_new_booking(run):
    away = {**MOVE, "start": 700, "end": 760}
    answers = run([ADD, BOOK, WAIT, away, LIST, MESSAGES, CANCEL_WAITING])
    assert answers[3] == {"ok": True, "minutes": 60}
    assert booked_as(answers[4]) == [(2, "ann"), (1, "ann")]
    assert [(m["kind"], m["booking"]) for m in answers[5]["messages"]] == [("booked", 1), ("moved", 1), ("booked", 2)]
    assert answers[6] == refused("unknown_waiting")


@retrying.case("cancel_series")
def a_cancelled_series_frees_time(run):
    answers = run([ADD, SERIES, BOB, CANCEL_SERIES, LIST])
    assert answers[3] == {"ok": True, "cancelled": 3} and booked_as(answers[4]) == [(4, "bob")]


@retrying.case("set_gap")
def a_smaller_gap_lets_a_request_in(run):
    near = {**WAIT, "start": 600, "end": 660, "person": "bob"}
    answers = run([ADD, GAP, BOOK, near, WAITING, {**GAP, "minutes": 0}, LIST])
    assert answers[4] == listed(request(1, 600, 660, "bob"))
    assert answers[5] == {"ok": True, "before": 15} and booked_as(answers[6]) == [(1, "ann"), (2, "bob")]


@retrying.case("set_hours")
def wider_hours_let_a_request_in(run):
    closed = {**HOURS, "open": 0, "close": 60}
    answers = run([ADD, BOOK, BOB, closed, CANCEL, WAITING, {**closed, "close": 1440}, LIST])
    assert answers[5] == listed(request(1, person="bob"))
    assert booked_as(answers[7]) == [(2, "bob")]


@retrying.case("set_quota")
def a_larger_quota_lets_a_request_in(run):
    quota = {**QUOTA, "person": "bob", "minutes": 0}
    answers = run([ADD, BOOK, BOB, quota, CANCEL, WAITING, {**quota, "minutes": 60}, LIST])
    assert answers[5] == listed(request(1, person="bob"))
    assert answers[6] == {"ok": True, "before": 0} and booked_as(answers[7]) == [(2, "bob")]


for command in ("add_room", "book", "book_series", "bookings", "rooms", "free", "messages", "waiting", "cancel_waiting"):
    retrying.exempt_command(command, "it frees no time and relaxes no rule, so it cannot make a waiting request bookable")
retrying.exempt_command("blocks", "it frees no time and relaxes no rule, so it cannot make a waiting request bookable")


@retrying.case("block")
def a_block_frees_the_time_outside_it(run):
    long = {**BOOK, "end": 660}
    answers = run([ADD, long, BOB, {**BLOCK, "start": 630}, LIST])
    assert answers[3] == closed(1) and booked_as(answers[4]) == [(2, "bob")]


@retrying.case("unblock")
def an_ended_block_lets_a_request_in(run):
    both = {**BLOCK, "start": 570, "end": 580}
    hold = {**QUOTA, "person": "bob", "minutes": 0}
    answers = run([ADD, BOOK, BOB, both, hold, {**hold, "minutes": None}, WAITING, UNBLOCK, LIST])
    assert answers[6] == listed(request(1, person="bob"))
    assert answers[7] == OK and booked_as(answers[8]) == [(2, "bob")]


@retrying.case("remove_room")
def quota_freed_by_a_removed_room_lets_a_request_in(run):
    red = {**ADD, "room": "red"}
    there = {**BOOK, "room": "red", "person": "bob"}
    waiting_there = {**WAIT, "room": "red"}
    gone = {"do": "remove_room", "room": "blue"}
    hold = {**QUOTA, "minutes": 60}
    given = [ADD, red, there, waiting_there, BOOK, hold, {**CANCEL, "booking": 1}, {**WAITING, "room": "red"}, gone,
             {**LIST, "room": "red"}]
    answers = run(given)
    assert answers[7] == listed(request(1))
    assert answers[8] == OK and booked_as(answers[9]) == [(3, "ann")]


@retrying.case("swap")
def a_swap_that_lowers_a_persons_minutes_lets_a_request_in(run):
    long = {**BOOK, "start": 700, "end": 820, "person": "bob"}
    short = {**BOOK, "start": 900, "end": 930}
    in_the_way = {**BOOK, "person": "cid"}
    hold = {**QUOTA, "person": "bob", "minutes": 100}
    answers = run([ADD, long, short, in_the_way, BOB, hold, {**CANCEL, "booking": 3}, WAITING, SWAP, LIST])
    assert answers[7] == listed(request(1, person="bob"))
    assert answers[8] == {"ok": True, "minutes": 150}
    assert booked_as(answers[9]) == [(4, "bob"), (2, "ann"), (1, "bob")]
retrying.exempt_command("find", "it frees no time and relaxes no rule, so it cannot make a waiting request bookable")
retrying.exempt_command("join", "it only adds an empty room, which frees no time and relaxes no rule")


retrying.exempt_command("confirm", "it frees no time and relaxes no rule, so it cannot make a waiting request bookable")
retrying.exempt_command("set_confirm", "it frees no time and relaxes no rule, so it cannot make a waiting request bookable")


@retrying.case("now")
def a_cancelled_unconfirmed_booking_lets_a_request_in(run):
    given = [ADD, BOOK, BOB, {"do": "set_confirm", "minutes": 120}, {"do": "now", "time": 500}, LIST, WAITING]
    answers = run(given)
    assert booked_as(answers[5]) == [(2, "bob")] and answers[6] == NONE_WAITING


retrying.exempt_command("usage", "it frees no time and relaxes no rule, so it cannot make a waiting request bookable")


@retrying.case("rename_person")
def a_renaming_to_a_larger_quota_lets_a_request_in(run):
    hold = {**QUOTA, "person": "bob", "minutes": 0}
    given = [ADD, BOOK, BOB, hold, {**QUOTA, "person": "rob"}, CANCEL, WAITING,
             {"do": "rename_person", "person": "bob", "name": "rob"}, LIST]
    answers = run(given)
    assert answers[6] == listed(request(1, person="bob"))
    assert answers[7] == OK and booked_as(answers[8]) == [(2, "rob")]


retrying.exempt_command("plan", "it frees no time and relaxes no rule, so it cannot make a waiting request bookable")
