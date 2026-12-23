"""Blocks: rooms closed for some time, for repairs."""

from kit import standing, statement

OK = {"ok": True}
BLUE = {"do": "add_room", "room": "blue", "seats": 8}
RED = {"do": "add_room", "room": "red", "seats": 8}
LIST = {"do": "bookings", "room": "blue"}


def refused(code):
    return {"ok": False, "error": code}


def book(start, end, room="blue"):
    return {"do": "book", "room": room, "start": start, "end": end, "person": "ann"}


def block(start, end, room="blue"):
    return {"do": "block", "room": room, "start": start, "end": end}


def unblock(number):
    return {"do": "unblock", "block": number}


def blocked(number):
    return {"ok": True, "block": number}


blocking = statement(
    "block",
    "`block` with `room`, `start` and `end` closes the room from `start` up to, not including, `end` and answers with "
    "`block`, the number of the block. The times follow `book_times`; the opening hours do not matter, so a block may "
    "span several days. Every booking of that room that shares a minute with this time is cancelled as a whole, as by "
    "`cancel` (its person gets `cancelled`); a booking that only touches it, however large the gap, stays, and so do "
    "other rooms. Blocks of one room may overlap each other. Waiting requests are not cancelled. Blocks are numbered "
    "1, 2, 3, ... across all rooms together, apart from other numbers; a refused `block` uses up no number and a number "
    "is never given again.",
)


@blocking.case()
def cancels_only_the_overlapping_bookings_of_its_room(run):
    spans = [(0, 100), (100, 200), (300, 400), (500, 600), (600, 700)]
    start = [BLUE, RED, {"do": "set_gap", "room": "blue", "minutes": 0}, *[book(*span) for span in spans], book(100, 600, "red")]
    gap = {"do": "set_gap", "room": "blue", "minutes": 1000}
    answers = run(start + [gap, block(199, 501), LIST, {**LIST, "room": "red"}])
    assert answers[-3] == blocked(1)
    assert [b["booking"] for b in answers[-2]["bookings"]] == [1, 5]
    assert [b["booking"] for b in answers[-1]["bookings"]] == [6]


@blocking.case()
def spans_days_outside_the_hours_and_counts_over_all_rooms(run):
    hours = {"do": "set_hours", "open": 480, "close": 1080}
    answers = run([BLUE, RED, hours, block(0, 5000), block(0, 0), block(0, 10, "green"), block(0, 10), block(0, 10, "red")])
    assert answers[3:] == [blocked(1), refused("bad_value"), refused("unknown_room"), blocked(2), blocked(3)]


ending = statement(
    "unblock",
    "`unblock` with `block` ends the block of that number; the answer has no further fields. Its time is closed no more "
    "(unless another block holds it); the bookings it cancelled do not come back. A number that no block has, one of an "
    "ended block, a `block` that is not a JSON integer (such as `null`, `true` or `1.0`) and a missing `block` are "
    "refused with `unknown_block`.",
)


@ending.case()
def ends_one_block_and_brings_no_booking_back(run):
    answers = run([BLUE, book(0, 10), block(0, 100), block(50, 200), unblock(1), LIST, book(0, 10), book(50, 60), unblock(2), book(50, 60)])
    assert answers[4] == OK
    assert answers[5]["bookings"] == []
    assert answers[7] == refused("blocked")
    assert answers[9]["ok"]


@ending.case()
def refuses_a_block_that_is_not_there(run):
    bad = [0, 2, None, True, 1.0, "1", [1]]
    commands = [unblock(value) for value in bad] + [{"do": "unblock"}]
    answers = run([BLUE, block(0, 10), *commands, unblock(1), unblock(1)])
    assert answers[2:-2] == [refused("unknown_block")] * len(commands)
    assert answers[-2:] == [OK, refused("unknown_block")]


kept = standing(
    "blocks_kept",
    "No booking shares a minute with a block of its room: a `book`, a booking of a `book_series` or a `move` to such a "
    "time is refused with `blocked` (also a `book` with `wait`, which then makes no waiting request), a waiting request "
    "for such a time keeps waiting, and `block` cancels the bookings that are there. A booking may touch a block; the "
    "room's gap does not count towards blocks. Design: `Schedule._check_place` makes the check.",
)


@kept.case("book", "block")
def a_book_may_touch_a_block_but_not_overlap_it_even_with_wait(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 30}
    spans = [(99, 101), (199, 201), (120, 130), (50, 250)]
    commands = [{**book(*span), "wait": True} for span in spans]
    answers = run([BLUE, RED, gap, block(100, 200), *commands, book(50, 100), book(200, 250), book(100, 200, "red"), {"do": "waiting", "room": "blue"}])
    assert answers[4:8] == [refused("blocked")] * len(spans)
    assert all(a["ok"] for a in answers[8:11])
    assert answers[11]["waiting"] == []


@kept.case("move")
def a_move_keeps_out_of_blocks(run):
    move = {"do": "move", "booking": 1, "room": "red", "start": 150, "end": 160}
    answers = run([BLUE, RED, book(0, 10), block(100, 200, "red"), move, {**move, "start": 90, "end": 100}])
    assert answers[-2:] == [refused("blocked"), OK]


@kept.case("book_series")
def a_series_with_one_blocked_booking_books_nothing(run):
    series = {**book(0, 10), "do": "book_series", "every": 1, "times": 3}
    answers = run([BLUE, block(2880, 2881), series, LIST])
    assert answers[2] == refused("blocked")
    assert answers[3]["bookings"] == []


@kept.case("cancel", "set_hours", "set_gap", "set_quota", "unblock")
def a_waiting_request_stays_out_of_a_block(run):
    waiting = {**book(0, 100), "wait": True}
    others = [
        {"do": "set_hours", "open": 0, "close": 1440},
        {"do": "set_gap", "room": "blue", "minutes": 0},
        {"do": "set_quota", "person": "ann", "minutes": None},
    ]
    start = [BLUE, book(0, 40), waiting, block(50, 60), block(70, 80)]
    answers = run(start + [{"do": "cancel", "booking": 1}, *others, unblock(1), LIST, {"do": "waiting", "room": "blue"}])
    assert answers[-2]["bookings"] == []
    assert len(answers[-1]["waiting"]) == 1


for command in ("add_room", "bookings", "rooms", "free", "messages", "waiting", "cancel_waiting", "cancel_series"):
    kept.exempt_command(command, "it gives no booking a time and no room a block")
kept.exempt_command("remove_room", "it only removes bookings and blocks; those it lets waiting requests make go through `book`")
