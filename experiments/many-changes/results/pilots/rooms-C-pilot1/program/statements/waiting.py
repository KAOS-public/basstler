"""Waiting requests: bookings that wait for their time to become free."""

from kit import standing, statement

OK = {"ok": True}
BLUE = {"do": "add_room", "room": "blue", "seats": 8}
RED = {"do": "add_room", "room": "red", "seats": 8}
LIST = {"do": "bookings", "room": "blue"}
WAITING = {"do": "waiting", "room": "blue"}


def book(start, end, room="blue", person="ann", **more):
    return {"do": "book", "room": room, "start": start, "end": end, "person": person, **more}


def wait(start, end, room="blue", person="bob", **more):
    return book(start, end, room, person, wait=True, **more)


def cancel(number):
    return {"do": "cancel", "booking": number}


def cancel_waiting(number):
    return {"do": "cancel_waiting", "waiting": number}


def entry(number, start, end, person="bob", people=1):
    return {"waiting": number, "start": start, "end": end, "person": person, "people": people}


def waits(answer):
    return [w["waiting"] for w in answer["waiting"]]


def booked(answer):
    return [(b["booking"], b["person"]) for b in answer["bookings"]]


request = statement(
    "waiting_request",
    "`book` can carry `wait`. With `\"wait\": true`, a `book` that would be refused with `taken` is instead accepted as a "
    "waiting request and answers with `waiting`, its number, and no `booking`. Every other error refuses it as without "
    "`wait`, and a booking that is not taken is made at once and answers with `booking`. Any other value of `wait` "
    "(such as `false`, `1` or `\"true\"`) is the same as none. Waiting requests are numbered 1, 2, 3, ... across all "
    "rooms, apart from booking and series numbers; a number is never given again. A waiting request blocks no time, "
    "counts for no quota and sends no message. Only `book` can wait; `book_series` and `move` ignore `wait`.",
)


@request.case()
def waits_only_when_taken(run):
    answers = run([BLUE, RED, wait(0, 10), wait(0, 10), wait(0, 10, "red"), wait(5, 15, "red"), wait(5, 15)])
    assert answers[2:] == [
        {"ok": True, "booking": 1},
        {"ok": True, "waiting": 1},
        {"ok": True, "booking": 2},
        {"ok": True, "waiting": 2},
        {"ok": True, "waiting": 3},
    ]


@request.case()
def other_errors_refuse_it_as_before(run):
    quota = {"do": "set_quota", "person": "bob", "minutes": 5}
    hours = {"do": "set_hours", "open": 0, "close": 100}
    commands = [wait(0, 0), wait(0, 10, "red"), wait(0, 10, people=9), wait(100, 110), wait(0, 10)]
    answers = run([BLUE, book(0, 10), hours, quota, *commands, WAITING])
    errors = [a["error"] for a in answers[4:-1]]
    assert errors == ["bad_value", "unknown_room", "too_small", "outside_hours", "over_quota"]
    assert answers[-1]["waiting"] == []


@request.case()
def only_true_makes_a_book_wait(run):
    commands = [book(0, 10, wait=value) for value in (False, None, 1, "true", [True])]
    series = {**wait(0, 10), "do": "book_series", "every": 1, "times": 2}
    move = {"do": "move", "booking": 2, "room": "blue", "start": 0, "end": 10, "wait": True}
    answers = run([BLUE, book(0, 10), book(20, 30), *commands, series, move, WAITING])
    assert [a["error"] for a in answers[3:-1]] == ["taken"] * 7
    assert answers[-1]["waiting"] == []


listing = statement(
    "waiting",
    "`waiting` with `room` answers with `waiting`, one `{waiting, start, end, person, people}` for each waiting request "
    "for that room that has not ended, sorted by number.",
)


@listing.case()
def lists_one_room_by_number(run):
    start = [BLUE, RED, book(0, 100), book(0, 100, "red")]
    answers = run(start + [wait(50, 60, people=3), wait(0, 10, "red"), wait(10, 20, person="eve"), WAITING])
    assert answers[-1] == {"ok": True, "waiting": [entry(1, 50, 60, people=3), entry(3, 10, 20, "eve")]}


ending = statement(
    "cancel_waiting",
    "`cancel_waiting` with `waiting` ends the waiting request of that number; the answer has no further fields. A request "
    "ends by this, by becoming a booking or by `remove_room` of its room. A number that no request has, one of an ended request, a `waiting` that is "
    "not a JSON integer (such as `null`, `true` or `1.0`) and a missing `waiting` are refused with `unknown_waiting`.",
)


@ending.case()
def ends_a_request(run):
    answers = run([BLUE, book(0, 10), wait(0, 10), cancel_waiting(1), WAITING, cancel(1), LIST])
    assert answers[3] == OK
    assert answers[4]["waiting"] == []
    assert answers[6]["bookings"] == []


@ending.case()
def refuses_a_request_that_is_not_there(run):
    bad = [0, 2, None, True, 1.0, "1", [1]]
    commands = [cancel_waiting(value) for value in bad] + [{"do": "cancel_waiting"}]
    answers = run([BLUE, book(0, 10), wait(0, 10), *commands, cancel(1), cancel_waiting(1)])
    assert [a.get("error") for a in answers[3:-2]] == ["unknown_waiting"] * len(commands)
    assert answers[-1] == {"ok": False, "error": "unknown_waiting"}


served = standing(
    "waiting_served",
    "After every accepted command, whatever it was, all waiting requests are tried once, in the order of their numbers. "
    "Each that a `book` without `wait` would now accept (all rules, with the ones booked before it already there) "
    "becomes a normal booking with the next booking number, in no series, with its room, time, person and people, sends "
    "`booked`, and ends as a waiting request. The others keep waiting. The answer of the command does not mention this. "
    "Design: `commands.answer` calls `Schedule.serve_waiting`, which books through `Schedule.book`.",
)


@served.case("cancel")
def a_cancel_serves_the_lowest_number_first(run):
    inbox = {"do": "messages", "person": "bob"}
    start = [BLUE, book(0, 100), wait(0, 50), wait(40, 60, person="eve"), wait(50, 100)]
    answers = run(start + [cancel(1), LIST, WAITING, inbox, cancel(2), LIST, WAITING])
    assert answers[5] == OK
    assert booked(answers[6]) == [(2, "bob"), (3, "bob")]
    assert waits(answers[7]) == [2]
    assert [(m["kind"], m["booking"]) for m in answers[8]["messages"]] == [("booked", 2), ("booked", 3)]
    assert booked(answers[10]) == [(3, "bob")]
    assert waits(answers[11]) == [2]


@served.case("cancel_series")
def cancelling_a_series_serves(run):
    series = {**book(0, 100), "do": "book_series", "every": 1, "times": 2}
    answers = run([BLUE, series, wait(1440, 1500), {"do": "cancel_series", "series": 1}, LIST])
    assert answers[3] == {"ok": True, "cancelled": 2}
    assert booked(answers[4]) == [(3, "bob")]


@served.case("move")
def a_move_serves_and_messages_come_by_number(run):
    move = {"do": "move", "booking": 1, "room": "blue", "start": 200, "end": 300}
    inbox = {"do": "messages", "person": "ann"}
    answers = run([BLUE, book(0, 100), wait(0, 100, person="ann"), move, LIST, inbox])
    assert answers[3] == OK
    assert booked(answers[4]) == [(2, "ann"), (1, "ann")]
    assert [(m["kind"], m["booking"]) for m in answers[5]["messages"]] == [("booked", 1), ("moved", 1), ("booked", 2)]


@served.case("set_gap")
def a_smaller_gap_serves(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 10}
    answers = run([BLUE, gap, book(0, 100), wait(100, 200), {**gap, "minutes": 0}, LIST])
    assert answers[3] == {"ok": True, "waiting": 1}
    assert booked(answers[5]) == [(1, "ann"), (2, "bob")]


@served.case("set_hours", "set_quota")
def a_request_waits_until_hours_and_quota_allow_it(run):
    hours = {"do": "set_hours", "open": 500, "close": 600}
    quota = {"do": "set_quota", "person": "bob", "minutes": 0}
    start = [BLUE, book(0, 100), wait(0, 100), hours, quota, cancel(1), LIST]
    answers = run(start + [{**hours, "open": 0}, LIST, {**quota, "minutes": None}, LIST, WAITING])
    assert [answers[i]["bookings"] for i in (6, 8)] == [[], []]
    assert booked(answers[10]) == [(2, "bob")]
    assert answers[11]["waiting"] == []


@served.case("block")
def a_block_serves_the_time_it_frees_outside_itself(run):
    block = {"do": "block", "room": "blue", "start": 0, "end": 50}
    answers = run([BLUE, book(0, 100), wait(40, 60), wait(60, 100), block, LIST, WAITING])
    assert booked(answers[5]) == [(2, "bob")]
    assert waits(answers[6]) == [1]


@served.case("unblock")
def an_unblock_serves_requests_that_the_block_kept_waiting(run):
    block = {"do": "block", "room": "blue", "start": 50, "end": 60}
    start = [BLUE, book(0, 100), wait(0, 100), block, LIST, WAITING]
    answers = run(start + [{"do": "unblock", "block": 1}, LIST, WAITING])
    assert answers[4]["bookings"] == []
    assert waits(answers[5]) == [1]
    assert booked(answers[7]) == [(2, "bob")]
    assert answers[8]["waiting"] == []


@served.case("remove_room")
def removing_a_room_serves_what_its_quota_time_allows_elsewhere(run):
    quota = {"do": "set_quota", "person": "bob", "minutes": 100}
    taken = book(0, 100, "red")
    start = [BLUE, RED, book(0, 100, person="bob"), taken, wait(0, 100, "red"), quota, cancel(2), {**LIST, "room": "red"}]
    answers = run(start + [{"do": "remove_room", "room": "blue"}, {**LIST, "room": "red"}, {**WAITING, "room": "red"}])
    assert answers[4] == {"ok": True, "waiting": 1}
    assert answers[7]["bookings"] == []
    assert booked(answers[-2]) == [(3, "bob")]
    assert answers[-1]["waiting"] == []


for command in ("add_room", "book", "book_series"):
    served.exempt_command(command, "it frees no time and loosens no rule, so no request can become bookable")
for command in ("bookings", "rooms", "free", "messages", "waiting"):
    served.exempt_command(command, "it only reads, so no request can have become bookable")
served.exempt_command("cancel_waiting", "it only ends a request, so no other can become bookable")
