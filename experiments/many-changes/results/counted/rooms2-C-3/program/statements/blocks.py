from kit import standing, statement

from shared import JOINED, SWAP
from shared import (ADD, BLOCK, BLOCKS, BOOK, CANCEL, GAP, LIST, MOVE, OK, SERIES, UNBLOCK, WAIT, WAITING, booked, closed,
                    made, refused, request, shut)

DAY = 1440


def numbers(answer):
    return [b["booking"] for b in answer["bookings"]]


closing = statement(
    "block",
    "`block` closes the room `room` from `start` up to, not including, `end`, for repairs. `start` and `end` are both needed, "
    "JSON integers (600.0 and \"600\" are not) counted in minutes from the beginning of day 0, with `start` at least 0 and "
    "`end` greater than `start`, otherwise `bad_value`; a block may span several days and need not lie within the opening "
    "hours. A `room` that no room has, or a missing one, is `unknown_room`. It answers with `block`, the number of the "
    "block: 1, 2, 3, ... over all rooms, a number never given again; a refused command uses none. Blocks of a room may "
    "overlap each other. Every booking of the room, or of a room in its way (see `rooms_in_each_others_way`), that overlaps this time (booking start < `end` and `start` < booking "
    "end; touching is no overlap, and gaps do not count) is cancelled as a whole, with its message (see "
    "`bookings_send_messages`), unless it has started (see `started_bookings_stay`). A block cannot start before the present time "
    "(see `nothing_starts_in_the_past`). A block does not end by the passing of time: it stays until `unblock` or `remove_room`. Bookings of rooms that are not in its way and waiting requests stay.",
)


@closing.case()
def cancels_exactly_the_overlapping_bookings_of_the_room(run):
    spans = [(500, 600), (599, 601), (650, 660), (719, 800), (720, 800)]
    made_ = [{**BOOK, "start": s, "end": e} for s, e in spans]
    red = [{**ADD, "room": "red"}, {**BOOK, "room": "red", "start": 600, "end": 720}]
    answers = run([ADD, *made_[:1], *made_[2:3], made_[4], *red, BLOCK, LIST, {**LIST, "room": "red"}])
    assert answers[-3] == closed(1) and numbers(answers[-2]) == [1, 3] and numbers(answers[-1]) == [4]
    answers = run([ADD, made_[1], made_[3], BLOCK, LIST])
    assert numbers(answers[-1]) == []


@closing.case()
def may_span_days_and_overlap_other_blocks(run):
    long = {**BLOCK, "start": 0, "end": 3 * DAY}
    answers = run([ADD, SERIES, long, long, BLOCK, LIST])
    assert answers[2:5] == [closed(1), closed(2), closed(3)] and numbers(answers[5]) == [2, 3]


@closing.case()
def wrong_times_and_rooms_are_refused_and_use_no_number(run):
    wrong = [{"start": -1}, {"end": 600}, {"start": 600.0}, {"end": "720"}, {"start": True}, {"end": None}]
    given = [{**BLOCK, **w} for w in wrong] + [{"do": "block", "room": "blue", "start": 0}]
    rooms = [{**BLOCK, "room": " blue "}, {"do": "block", "start": 0, "end": 1}]
    answers = run([ADD, *given, *rooms, BLOCK])
    assert answers[1:] == [refused("bad_value")] * len(given) + [refused("unknown_room")] * 2 + [closed(1)]


@closing.case()
def waiting_requests_stay_while_blocked(run):
    answers = run([ADD, BOOK, WAIT, {**BLOCK, "start": 570}, WAITING, LIST])
    assert answers[4] == {"ok": True, "waiting": [request(1)]} and numbers(answers[5]) == []


ending = statement(
    "unblock",
    "`unblock` ends the block with the number `block` (see `block_lookup`), which frees its time unless another block or "
    "booking holds it. The bookings that the block cancelled stay cancelled.",
)


@ending.case()
def frees_the_time_and_restores_nothing(run):
    later = {**BOOK, "start": 600, "end": 660}
    answers = run([ADD, later, BLOCK, BLOCK, UNBLOCK, later, {**UNBLOCK, "block": 2}, LIST, later])
    assert answers[4:7] == [OK, refused("blocked"), OK]
    assert numbers(answers[7]) == [] and answers[8] == booked(2)


listing = statement(
    "blocks_list",
    "`blocks` answers with `blocks`, the list of `{\"block\", \"start\", \"end\"}` of the blocks of the room `room` that have "
    "not ended, the highest number first. A `room` that no room has, or a missing one, is `unknown_room`.",
)


@listing.case()
def lists_the_blocks_of_one_room_that_have_not_ended(run):
    red = {**ADD, "room": "red"}
    early = {**BLOCK, "start": 0, "end": 5000}
    answers = run([ADD, red, BLOCK, {**BLOCK, "room": "red"}, early, BLOCK, {**UNBLOCK, "block": 4}, BLOCKS])
    assert answers[-1] == {"ok": True, "blocks": [shut(3, 0, 5000), shut(1)]}


@listing.case()
def only_an_existing_room_has_blocks(run):
    given = [{**BLOCKS, "room": "red"}, {**BLOCKS, "room": " blue "}, {"do": "blocks"}]
    assert run([ADD, *given])[1:] == [refused("unknown_room")] * 3


lookup = standing(
    "block_lookup",
    "A command that names a block by its number in `block` refuses a block that does not exist, or has ended, with "
    "`unknown_block`. So does a `block` that is not a JSON integer (true and 1.0 are not) or is missing.",
)


@lookup.case("unblock")
def only_a_block_that_has_not_ended_is_found(run):
    given = [{**UNBLOCK, "block": n} for n in (9, 0, True, 1.0, "1", [1], None)] + [{"do": "unblock"}]
    answers = run([ADD, BLOCK, *given, UNBLOCK, UNBLOCK])
    unknown = refused("unknown_block")
    assert answers[2:] == [unknown] * len(given) + [OK, unknown]


for command in ("add_room", "book", "move", "cancel", "bookings", "rooms", "set_hours", "set_gap", "set_quota", "free", "messages",
                "book_series", "cancel_series", "waiting", "cancel_waiting", "blocks"):
    lookup.exempt_command(command, "it names no block")
lookup.exempt_command("block", "it makes a new block and names none")

blocked = standing(
    "bookings_keep_out_of_blocks",
    "No booking that has not started (see `started_bookings_stay`) overlaps a block, not ended, of its room or of a room in its way (see `rooms_in_each_others_way`). No command puts a booking (a new one, also one made from a "
    "waiting request, or an existing one moved or copied) where it would; it is refused with `blocked`, which makes no "
    "waiting request. A booking overlaps a block when booking start < block end and block start < booking end. "
    "A booking that is put to a time must also keep the gap from every such block, before and after it, as from another booking "
    "(see `bookings_keep_the_gap`): the gap of its room, or for a block of a different room in its way the larger gap of the "
    "two rooms, as `set_gap` has them at the time of the command. Exactly the gap is enough, so with a gap of 0 it may touch "
    "the block; fewer minutes are refused with `blocked` too. Bookings that exist already stay when they are closer to a block "
    "than the gap, because the gap changed or the block was put beside them: a block cancels only the bookings that overlap it "
    "and have not started (see `block`).",
)


@blocked.case("book", "block")
def book_may_touch_a_block_but_not_overlap_it(run):
    spans = [(599, 601), (719, 721), (650, 660), (500, 800), (540, 600), (720, 780)]
    answers = run([ADD, BLOCK] + [{**BOOK, "start": s, "end": e} for s, e in spans] + [{**WAIT, "start": 650, "end": 660}, WAITING])
    assert answers[2:6] == [refused("blocked")] * 4
    assert answers[6:8] == [booked(1), booked(2, 120)]
    assert answers[8:] == [refused("blocked"), {"ok": True, "waiting": []}]


@blocked.case("book", "set_gap", "block")
def book_keeps_the_gap_before_and_after_a_block(run):
    spans = [(500, 586), (734, 800), (540, 600), (720, 780), (500, 585), (735, 800)]
    given = [{**WAIT, "start": s, "end": e} for s, e in spans]
    answers = run([ADD, GAP, BLOCK, *given, WAITING])
    assert answers[3:7] == [refused("blocked")] * 4
    assert answers[7:9] == [booked(1, 85), booked(2, 150)]
    assert answers[9] == {"ok": True, "waiting": []}


@blocked.case("block", "set_gap", "move")
def bookings_close_to_a_block_stay_but_cannot_be_put_again(run):
    near = {**BOOK, "start": 720, "end": 780}
    again = {**MOVE, "start": 540, "end": 600}
    answers = run([ADD, BOOK, GAP, BLOCK, near, {**GAP, "minutes": 0}, near, GAP, again, LIST])
    assert answers[4] == refused("blocked") and answers[6] == booked(2, 120)
    assert answers[8] == refused("blocked") and numbers(answers[9]) == [1, 2]
    assert numbers(run([ADD, GAP, BOOK, BLOCK, LIST])[-1]) == [1]


@blocked.case("book", "join", "set_gap", "block")
def the_larger_gap_is_kept_from_a_block_of_another_room(run):
    in_hall = [{**BOOK, "room": "hall", "start": s, "end": s + 60} for s in (729, 730)]
    wide = {**GAP, "minutes": 10}
    assert [a["ok"] for a in run(JOINED + [wide, BLOCK] + in_hall)[-2:]] == [False, True]
    in_blue = [{**BOOK, "start": s, "end": s + 60} for s in (729, 730)]
    block = {**BLOCK, "room": "hall"}
    assert [a["ok"] for a in run(JOINED + [wide, block] + in_blue)[-2:]] == [False, True]


@blocked.case("move", "block")
def move_keeps_out_of_blocks_of_the_new_room(run):
    red = {**ADD, "room": "red"}
    there = {**MOVE, "room": "red"}
    answers = run([ADD, red, BOOK, {**BLOCK, "room": "red"}, there, {**MOVE, "start": 660, "end": 720}])
    assert answers[4:] == [refused("blocked"), {"ok": True, "minutes": 60}]
    gap = {**GAP, "room": "red"}
    near = [{**there, "start": s, "end": s + 60} for s in (734, 735)]
    answers = run([ADD, red, gap, BOOK, {**BLOCK, "room": "red"}, *near])
    assert answers[5:] == [refused("blocked"), {"ok": True, "minutes": 60}]


@blocked.case("book_series", "block")
def a_series_with_a_blocked_booking_books_nothing(run):
    week = {**BLOCK, "start": 7 * DAY, "end": 8 * DAY}
    answers = run([ADD, week, SERIES, LIST, {**SERIES, "times": 1}])
    assert answers[2] == refused("blocked") and numbers(answers[3]) == []
    assert answers[4] == made(1, [1], 60)
    near = {**week, "start": 7 * DAY + 610}
    assert run([ADD, GAP, near, SERIES])[-1] == refused("blocked")


@blocked.case("cancel", "block")
def a_waiting_request_is_not_booked_into_a_block(run):
    answers = run([ADD, BOOK, WAIT, {**BLOCK, "start": 0, "end": 1}, {**BLOCK, "start": 590}, WAITING, LIST])
    assert answers[5] == {"ok": True, "waiting": [request(1)]} and numbers(answers[6]) == []
    answers = run([ADD, BOOK, {**BOOK, "start": 600, "end": 660}, WAIT, BLOCK, CANCEL, LIST])
    assert numbers(answers[-1]) == [3]
    beside = {**BLOCK, "start": 605}
    answers = run([ADD, BOOK, WAIT, GAP, beside, CANCEL, WAITING, {**GAP, "minutes": 5}, LIST])
    assert answers[6] == {"ok": True, "waiting": [request(1)]} and numbers(answers[8]) == [2]


for command in ("add_room", "cancel_series", "bookings", "rooms", "set_hours", "set_gap", "set_quota", "free", "messages",
                "waiting", "cancel_waiting", "unblock", "blocks"):
    blocked.exempt_command(command, "it puts no booking to a time")
lookup.exempt_command("remove_room", "it names no block")
blocked.exempt_command("remove_room", "it puts no booking to a time")
lookup.exempt_command("swap", "it names no block")


@blocked.case("swap", "block")
def swapped_bookings_may_touch_a_block(run):
    other = {**BOOK, "start": 720, "end": 780}
    answers = run([ADD, BOOK, other, BLOCK, SWAP])
    assert answers[-1] == {"ok": True, "minutes": 120}
    assert run([ADD, BOOK, other, BLOCK, GAP, SWAP])[-1] == refused("blocked")
lookup.exempt_command("find", "it names no block")
blocked.exempt_command("find", "it puts no booking to a time")

lookup.exempt_command("join", "it names no block")
blocked.exempt_command("join", "it puts no booking to a time")
lookup.exempt_command("now", "it names no block")
blocked.exempt_command("now", "it puts no booking to a time")


lookup.exempt_command("confirm", "it names no block")
lookup.exempt_command("set_confirm", "it names no block")
blocked.exempt_command("confirm", "it puts no booking to a time")
blocked.exempt_command("set_confirm", "it puts no booking to a time")


lookup.exempt_command("usage", "it names no block")
blocked.exempt_command("usage", "it puts no booking to a time")


lookup.exempt_command("rename_person", "it names no block")


blocked.exempt_command("rename_person", "it puts no booking to a place or time")


lookup.exempt_command("plan", "it names no block")
blocked.exempt_command("plan", "it puts no booking to a time")
