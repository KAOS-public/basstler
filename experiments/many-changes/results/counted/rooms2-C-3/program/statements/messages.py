from kit import standing, statement

from shared import SWAP
from shared import ADD, BLOCK, BOOK, CANCEL, CANCEL_SERIES, MOVE, SERIES, refused

MESSAGES = {"do": "messages", "person": "ann"}


def message(kind, number=1, room="blue", start=540, end=600):
    return {"kind": kind, "booking": number, "room": room, "start": start, "end": end}


def sent(*messages):
    return {"ok": True, "messages": list(messages)}


reading = statement(
    "messages",
    "`messages` answers with `messages`, the list of `{\"kind\", \"booking\", \"room\", \"start\", \"end\"}` of the messages sent "
    "to the person `person`, oldest first (see `bookings_send_messages`). Persons are the same when their `person` is equal "
    "(for strings exactly, upper and lower case differ, blanks count). A person nobody heard of has the empty list; this is "
    "no error. A missing `person` is taken as null. Reading removes no message.",
)


@reading.case()
def each_person_reads_their_own_messages(run):
    bob = {**BOOK, "start": 700, "end": 800, "person": "bob"}
    others = [{**MESSAGES, "person": p} for p in ("bob", "Ann", " ann ", "eve")] + [{"do": "messages"}]
    answers = run([MESSAGES, ADD, BOOK, bob, MESSAGES, MESSAGES, *others])
    assert answers[0] == sent()
    assert answers[4] == answers[5] == sent(message("booked"))
    assert answers[6:] == [sent(message("booked", 2, start=700, end=800))] + [sent()] * 4


sending = standing(
    "bookings_send_messages",
    "Whenever a command creates, moves or ends a booking, the person of the booking gets one message for that booking (only "
    "`remove_room` of a booking that has started sends none, see `started_bookings_stay`): "
    "`kind` is `booked`, `moved` or `cancelled`, `booking` is its number, and `room`, `start` and `end` are those the booking "
    "has afterwards (for `cancelled`: had last). A move to the place and time the booking already has is a move too. A "
    "message stays as it was sent when its booking changes later. A refused command sends none. In the program the store "
    "makes, moves and removes bookings only through `_put` and `_end`, which note the message; `confirm` marks a booking and `rename_person` renames bookings without one.",
)


@sending.case("book")
def book_tells_the_person(run):
    answers = run([ADD, BOOK, BOOK, MESSAGES])
    assert answers[2] == refused("taken") and answers[3] == sent(message("booked"))


@sending.case("move")
def move_tells_the_new_place_and_time(run):
    red = {**ADD, "room": "red"}
    there = {**MOVE, "room": "red"}
    answers = run([ADD, red, BOOK, there, there, {**MOVE, "booking": 2}, MESSAGES])
    moved = message("moved", room="red", start=600, end=660)
    assert answers[-1] == sent(message("booked"), moved, moved)


@sending.case("cancel")
def cancel_tells_what_the_booking_had_last(run):
    answers = run([ADD, BOOK, MOVE, CANCEL, CANCEL, MESSAGES])
    last = {"start": 600, "end": 660}
    assert answers[-1] == sent(message("booked"), message("moved", **last), message("cancelled", **last))


def weekly(kind, numbers):
    return [message(kind, n, start=540 + (n - 1) * 10080, end=600 + (n - 1) * 10080) for n in numbers]


@sending.case("book_series")
def a_series_tells_of_every_booking(run):
    answers = run([ADD, SERIES, SERIES, MESSAGES])
    assert answers[2] == refused("taken") and answers[3] == sent(*weekly("booked", [1, 2, 3]))


@sending.case("cancel_series")
def a_cancelled_series_tells_of_every_booking_left(run):
    answers = run([ADD, SERIES, CANCEL, CANCEL_SERIES, CANCEL_SERIES, MESSAGES])
    assert answers[-1] == sent(*weekly("booked", [1, 2, 3]), *weekly("cancelled", [1, 2, 3]))


for command in ("add_room", "bookings", "rooms", "set_hours", "set_gap", "set_quota", "free", "messages", "waiting", "cancel_waiting"):
    sending.exempt_command(command, "it creates, moves and ends no booking")

ordering = standing(
    "messages_in_booking_order",
    "When one command creates, moves or ends several bookings, their messages are sent in the order of the booking numbers, "
    "the lowest first, so `messages` lists them in that order. In the program the store holds the messages of a command back "
    "until it is done, and `send_messages` sorts them.",
)

@ordering.case("book_series")
def a_series_is_told_by_number(run):
    answers = run([ADD, SERIES, MESSAGES])
    assert [m["booking"] for m in answers[-1]["messages"]] == [1, 2, 3]


@ordering.case("cancel_series")
def a_cancelled_series_is_told_by_number_not_by_time(run):
    last = {**MOVE, "start": 40000, "end": 40060}
    answers = run([ADD, SERIES, last, CANCEL_SERIES, MESSAGES])
    assert [m["booking"] for m in answers[-1]["messages"][-3:]] == [1, 2, 3]


for command in ("add_room", "bookings", "rooms", "set_hours", "set_gap", "set_quota", "free", "messages", "waiting", "cancel_waiting"):
    ordering.exempt_command(command, "it creates, moves and ends no booking")
for command in ("book", "move", "cancel"):
    ordering.exempt_command(command, "it affects only one booking")
for command in ("unblock", "blocks"):
    sending.exempt_command(command, "it creates, moves and ends no booking")
for command in ("unblock", "blocks"):
    ordering.exempt_command(command, "it creates, moves and ends no booking")


@sending.case("block")
def a_block_tells_of_the_cancelled_booking(run):
    answers = run([ADD, BOOK, {**BLOCK, "start": 599}, MESSAGES])
    assert answers[-1] == sent(message("booked"), message("cancelled"))


@ordering.case("block")
def a_block_is_told_by_number_not_by_time(run):
    late = {**BOOK, "start": 700, "end": 800}
    answers = run([ADD, late, BOOK, {**BLOCK, "start": 0, "end": 1000}, MESSAGES])
    assert [(m["kind"], m["booking"]) for m in answers[-1]["messages"][-2:]] == [("cancelled", 1), ("cancelled", 2)]


@sending.case("remove_room")
def a_removed_room_tells_of_its_bookings(run):
    red = {**ADD, "room": "red"}
    given = [ADD, red, BOOK, {**BOOK, "room": "red"}, {"do": "remove_room", "room": "blue"}, MESSAGES]
    assert run(given)[-1] == sent(message("booked"), message("booked", 2, room="red"), message("cancelled"))


@ordering.case("remove_room")
def a_removed_room_is_told_by_number_not_by_time(run):
    late = {**BOOK, "start": 700, "end": 800}
    answers = run([ADD, late, BOOK, {"do": "remove_room", "room": "blue"}, MESSAGES])
    assert [(m["kind"], m["booking"]) for m in answers[-1]["messages"][-2:]] == [("cancelled", 1), ("cancelled", 2)]


@sending.case("swap")
def a_swap_tells_of_both_moves(run):
    other = {**BOOK, "start": 700, "end": 800}
    answers = run([ADD, BOOK, other, SWAP, {**SWAP, "second": 9}, MESSAGES])
    assert answers[-1]["messages"][2:] == [message("moved", start=700, end=800), message("moved", 2)]


@ordering.case("swap")
def a_swap_is_told_by_number_not_as_named(run):
    other = {**BOOK, "start": 700, "end": 800}
    answers = run([ADD, BOOK, other, {**SWAP, "first": 2, "second": 1}, MESSAGES])
    assert [m["booking"] for m in answers[-1]["messages"][-2:]] == [1, 2]
sending.exempt_command("find", "it creates, moves and ends no booking")
ordering.exempt_command("find", "it creates, moves and ends no booking")
sending.exempt_command("join", "it creates, moves and ends no booking")
ordering.exempt_command("join", "it creates, moves and ends no booking")


@sending.case("now")
def the_clock_sends_no_message(run):
    answers = run([ADD, BOOK, {**BOOK, "wait": True}, {"do": "now", "time": 900}, MESSAGES])
    assert answers[-1] == sent(message("booked"))


sending.exempt_command("confirm", "it creates, moves and ends no booking")
sending.exempt_command("set_confirm", "it creates, moves and ends no booking")
ordering.exempt_command("confirm", "it creates, moves and ends no booking")
ordering.exempt_command("set_confirm", "it creates, moves and ends no booking")


@sending.case("now")
def a_booking_not_confirmed_in_time_is_told(run):
    answers = run([ADD, BOOK, {"do": "set_confirm", "minutes": 120}, {"do": "now", "time": 500}, MESSAGES])
    assert answers[-1] == sent(message("booked"), message("cancelled"))


@ordering.case("now")
def unconfirmed_bookings_are_told_by_number_not_by_time(run):
    late = {**BOOK, "start": 700, "end": 800}
    answers = run([ADD, late, BOOK, {"do": "set_confirm", "minutes": 900}, {"do": "now", "time": 0}, MESSAGES])
    assert [(m["kind"], m["booking"]) for m in answers[-1]["messages"][-2:]] == [("cancelled", 1), ("cancelled", 2)]


sending.exempt_command("usage", "it creates, moves and ends no booking")
ordering.exempt_command("usage", "it creates, moves and ends no booking")


ordering.exempt_command("rename_person", "it creates, moves and ends no booking")


@sending.case("rename_person")
def a_renaming_sends_no_message(run):
    given = [ADD, BOOK, {"do": "rename_person", "person": "ann", "name": "anna"}, {**MESSAGES, "person": "anna"}]
    assert run(given)[-1] == sent(message("booked"))


sending.exempt_command("plan", "it creates, moves and ends no booking")
ordering.exempt_command("plan", "it creates, moves and ends no booking")
