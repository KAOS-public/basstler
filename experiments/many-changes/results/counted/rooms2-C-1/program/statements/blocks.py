from kit import standing, statement

ADD = {"do": "add_room", "room": "blue", "seats": 8}
RED = {"do": "add_room", "room": "red", "seats": 8}
LIST = {"do": "bookings", "room": "blue"}
BLOCKS = {"do": "blocks", "room": "blue"}


def block(start, end, room="blue"):
    return {"do": "block", "room": room, "start": start, "end": end}


def unblock(number):
    return {"do": "unblock", "block": number}


def book(start, end, room="blue", **more):
    return {"do": "book", "room": room, "start": start, "end": end, "person": "ann", **more}


def move(number, start, end, room="blue"):
    return {"do": "move", "booking": number, "room": room, "start": start, "end": end}


def outcomes(run, *commands):
    return [a.get("error", "ok") for a in run(list(commands))]


closing = statement("block", (
    "`block` with `room`, `start` and `end` closes the room from `start` up to, not including, `end`, for repairs, and answers "
    "with `block`, its number: accepted blocks of all rooms are numbered 1, 2, 3, ..., apart from all other numbers; refused "
    "ones take no number and a number is never used again. `start` and `end` are checked as in `booking_times` (`bad_value`); "
    "a block may span several days and the opening hours do not matter to it. A room that does not exist is `unknown_room`. "
    "Blocks of one room may overlap each other. Every booking in the room, or in a room in its way (see "
    "`rooms_in_each_others_way`), that overlaps this time (shares at least one minute with it; gaps do not matter) is "
    "cancelled, so its person is told (see `messages_about_bookings`); those that started before now stay (see `past_bookings_stay`). A `start` before "
    "now is `past`. Bookings that only touch it, and those of rooms not in "
    "its way, stay. Waiting requests are not ended by a block; they keep waiting while "
    "they cannot be booked."))


@closing.case()
def blocks_are_numbered_over_all_rooms_and_never_again(run):
    got = run([ADD, RED, block(0, 10), block(5, 5), block(0, 10, "green"), block(0, 10, "red"), unblock(2), block(0, 10)])
    assert [a.get("block", a.get("error")) for a in got[2:6]] == [1, "bad_value", "unknown_room", 2]
    assert got[7] == {"ok": True, "block": 3}


@closing.case()
def times_are_checked_but_not_the_hours(run):
    hours = {"do": "set_hours", "open": 480, "close": 1080}
    bad = [block(-1, 10), block(10, 10), block(10, 9), block(1.0, 10), block(0, "10"), block(None, 10), block(0, True)]
    got = outcomes(run, ADD, hours, *bad, block(0, 10000))
    assert got[2:] == ["bad_value"] * len(bad) + ["ok"]


@closing.case()
def exactly_the_overlapping_bookings_of_the_room_are_cancelled(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 5}
    given = [book(500, 600), book(720, 800), book(590, 601), book(650, 660), book(710, 730, "red"), book(1500, 1600)]
    got = run([ADD, RED, *given[:2], *given[3:], gap, block(600, 720), LIST, {**LIST, "room": "red"}])
    assert [b["start"] for b in got[-2]["bookings"]] == [500, 720, 1500]
    assert [b["start"] for b in got[-1]["bookings"]] == [710]
    got = run([ADD, given[2], block(600, 2000), LIST])
    assert got[-1]["bookings"] == []


ending = standing("unknown_block", (
    "`unblock` with `block` ends the block of that number, so its time can be booked again; bookings it cancelled do not come "
    "back. A command that names a block refuses one that does not exist or has ended with `unknown_block`; so is any value that "
    "is not a JSON integer."))


@ending.case("unblock")
def a_block_can_be_ended_once(run):
    end = [unblock(value) for value in (True, 1.0, "1", None, [1], 0, 2)]
    got = run([ADD, book(0, 10), block(0, 10), *end, unblock(1), unblock(1), LIST, book(0, 10)])
    assert [a.get("error") for a in got[3:10]] == ["unknown_block"] * 7
    assert [got[10], got[11]["error"], got[12]["bookings"], got[13]["booking"]] == [{"ok": True}, "unknown_block", [], 2]


listing = statement("blocks", (
    "`blocks` with `room` only reads and answers with `blocks`, the list of `{\"block\", \"start\", \"end\"}` of the blocks "
    "of that room that have not ended (by `unblock` or `remove_room`), highest number first (see `numbered_lists_highest_first`). A room that "
    "does not exist is `unknown_room`."))


@listing.case()
def lists_the_blocks_of_the_room_that_have_not_ended(run):
    got = run([ADD, RED, block(0, 10), block(0, 10, "red"), block(20, 30), block(40, 50), unblock(3), BLOCKS,
               {**BLOCKS, "room": "green"}])
    assert got[-2] == {"ok": True, "blocks": [{"block": 4, "start": 40, "end": 50}, {"block": 1, "start": 0, "end": 10}]}
    assert got[-1] == {"ok": False, "error": "unknown_room"}


shut = standing("bookings_put_only_outside_blocks", (
    "No command puts a booking to a time that overlaps a block, not ended, of its room or of a room in its way (see "
    "`rooms_in_each_others_way`): a command that makes or moves a booking refuses such a time with `blocked`, by the blocks "
    "that count for the room it is put to. A booking must also keep from such a block the gap "
    "it must keep from other bookings, otherwise it is refused with `blocked` too: the room's own gap (see `set_gap`) towards a "
    "block of the same room, the larger of the two rooms' gaps towards a block of another room in its way, by the gaps valid at "
    "that moment. Exactly the gap is enough, before and after the block; with gap 0 a booking may touch it. Bookings that already "
    "exist closer to a block stay, also when the block is newer than them or the gap was made larger. A `book` with `wait` true is refused with `blocked` too and does not wait, "
    "also when the time is `taken` as well; a waiting request whose time is blocked keeps waiting."))


@shut.case("book", "block", "set_gap")
def book_keeps_the_gap_from_a_block(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 60}
    got = outcomes(run, ADD, RED, gap, block(100, 200), book(30, 41), book(259, 270), book(120, 130), book(0, 400),
                   book(30, 40), book(260, 270), book(100, 200, "red"))
    assert got[4:] == ["blocked"] * 4 + ["ok"] * 3


@shut.case("block", "set_gap", "bookings")
def bookings_closer_to_a_block_than_the_gap_stay(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 30}
    got = run([ADD, book(0, 100), gap, block(100, 200), book(300, 400), {**gap, "minutes": 500}, LIST])
    assert [b["start"] for b in got[-1]["bookings"]] == [0, 300]


@shut.case("book", "set_gap")
def the_gap_to_a_block_of_a_room_in_the_way_is_the_larger_one(run):
    join = {"do": "join", "room": "hall", "parts": ["blue", "red"]}
    for wide, narrow in (("blue", "hall"), ("hall", "blue")):
        gaps = [{"do": "set_gap", "room": wide, "minutes": 20}, {"do": "set_gap", "room": narrow, "minutes": 5}]
        got = outcomes(run, ADD, RED, join, *gaps, block(100, 200), book(219, 230, "hall"), book(70, 81, "hall"),
                       book(220, 230, "hall"), book(70, 80, "hall"))
        assert got[6:] == ["blocked", "blocked", "ok", "ok"]


@shut.case("book")
def a_blocked_booking_does_not_wait(run):
    got = run([ADD, book(0, 10), block(10, 20), book(5, 15, wait=True), {"do": "waiting", "room": "blue"}])
    assert [got[3]["error"], got[4]["waiting"]] == ["blocked", []]


@shut.case("move")
def move_keeps_the_gap_from_a_block_also_to_the_old_place(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 10}
    got = outcomes(run, ADD, book(0, 100), block(100, 200), gap, move(1, 0, 100), move(1, 0, 91), move(1, 0, 90))
    assert got[4:] == ["blocked", "blocked", "ok"]


@shut.case("book_series")
def a_series_too_close_to_a_block_books_nothing(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 10}
    series = {**book(0, 10), "do": "book_series", "every": 1, "times": 2}
    got = run([ADD, gap, block(1459, 1500), series, LIST])
    assert [got[3]["error"], got[4]["bookings"]] == ["blocked", []]


@shut.case("move")
def move_is_refused_by_the_blocks_of_the_new_room(run):
    got = outcomes(run, ADD, RED, book(0, 10), block(100, 200, "red"), move(1, 150, 160, "red"), move(1, 150, 160))
    assert got[4:] == ["blocked", "ok"]


@shut.case("book_series")
def a_series_with_a_blocked_booking_books_nothing(run):
    series = {**book(0, 10), "do": "book_series", "every": 1, "times": 3}
    got = run([ADD, block(2880, 2881), series, LIST])
    assert [got[2]["error"], got[3]["bookings"]] == ["blocked", []]


ending.exempt_command("add_room", "it names no block")
ending.exempt_command("book", "it names no block")
ending.exempt_command("cancel", "it names no block")
ending.exempt_command("book_series", "it names no block")
ending.exempt_command("cancel_series", "it names no block")
ending.exempt_command("move", "it names no block")
ending.exempt_command("bookings", "it names no block")
ending.exempt_command("rooms", "it names no block")
ending.exempt_command("free", "it names no block")
ending.exempt_command("set_hours", "it names no block")
ending.exempt_command("set_gap", "it names no block")
ending.exempt_command("set_quota", "it names no block")
ending.exempt_command("messages", "it names no block")
ending.exempt_command("waiting", "it names no block")
ending.exempt_command("cancel_waiting", "it names no block")
ending.exempt_command("block", "it names no block")
ending.exempt_command("blocks", "it names no block")
shut.exempt_command("add_room", "it makes and moves no booking of its own")
shut.exempt_command("cancel", "it makes and moves no booking of its own")
shut.exempt_command("cancel_series", "it makes and moves no booking of its own")
shut.exempt_command("bookings", "it makes and moves no booking of its own")
shut.exempt_command("rooms", "it makes and moves no booking of its own")
shut.exempt_command("free", "it makes and moves no booking of its own")
shut.exempt_command("set_hours", "it makes and moves no booking of its own")
shut.exempt_command("set_quota", "it makes and moves no booking of its own")
shut.exempt_command("messages", "it makes and moves no booking of its own")
shut.exempt_command("waiting", "it makes and moves no booking of its own")
shut.exempt_command("cancel_waiting", "it makes and moves no booking of its own")
shut.exempt_command("unblock", "it makes and moves no booking of its own")
shut.exempt_command("blocks", "it makes and moves no booking of its own")


@ending.case("remove_room", "unblock")
def the_blocks_of_a_removed_room_have_ended(run):
    remove = {"do": "remove_room", "room": "blue"}
    got = run([ADD, block(0, 10), remove, unblock(1), ADD, unblock(1), block(0, 10)])
    assert [got[3]["error"], got[5]["error"], got[6]["block"]] == ["unknown_block"] * 2 + [2]


shut.exempt_command("remove_room", "it makes and moves no booking of its own")


ending.exempt_command("swap", "it names no block")
@shut.case("swap")
def swap_keeps_the_gap_from_a_block(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 30}
    swap = {"do": "swap", "first": 1, "second": 2}
    got = run([ADD, book(0, 100), book(300, 310), block(100, 200), gap, swap, LIST])
    assert got[5]["error"] == "blocked"
    assert [b["booking"] for b in got[6]["bookings"]] == [1, 2]


ending.exempt_command("find", "it names no block")
shut.exempt_command("find", "it makes and moves no booking of its own")


ending.exempt_command("join", "it names no block")
shut.exempt_command("join", "it makes and moves no booking of its own")


ending.exempt_command("now", "it names no block")
shut.exempt_command("now", "it makes and moves no booking of its own")


ending.exempt_command("confirm", "it names no block")
ending.exempt_command("set_confirm", "it names no block")


shut.exempt_command("confirm", "it makes and moves no booking of its own")
shut.exempt_command("set_confirm", "it makes and moves no booking of its own")

ending.exempt_command("usage", "it names no block")

shut.exempt_command("usage", "it only reads and puts no booking anywhere")


ending.exempt_command("rename_person", "it names no block")
shut.exempt_command("rename_person", "it puts no booking to a time")


ending.exempt_command("plan", "it names no block")
shut.exempt_command("plan", "it only reads and puts no booking anywhere")
