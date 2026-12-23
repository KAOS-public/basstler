"""The messages people get about their bookings."""

from kit import standing, statement

BLUE = {"do": "add_room", "room": "blue", "seats": 8}
RED = {"do": "add_room", "room": "red", "seats": 8}
BOOK = {"do": "book", "room": "blue", "start": 540, "end": 600, "person": "ann"}
MOVE = {"do": "move", "booking": 1, "room": "red", "start": 700, "end": 760}
CANCEL = {"do": "cancel", "booking": 1}


def inbox(person="ann"):
    return {"do": "messages", "person": person}


def message(kind, number, room="blue", start=540, end=600):
    return {"kind": kind, "booking": number, "room": room, "start": start, "end": end}


listing = statement(
    "messages",
    "`messages` with `person` answers with `messages`, the list of `{kind, booking, room, start, end}` sent to that "
    "person, oldest first. A person nobody heard of has an empty list. Reading does not remove messages.",
)


@listing.case()
def each_person_gets_their_own_oldest_first(run):
    bob = {**BOOK, "person": "bob", "start": 0, "end": 60}
    answers = run([BLUE, RED, BOOK, bob, MOVE, inbox(), inbox(), inbox("bob"), inbox("eve")])
    anns = {"ok": True, "messages": [message("booked", 1), message("moved", 1, "red", 700, 760)]}
    assert answers[-4:] == [
        anns,
        anns,
        {"ok": True, "messages": [message("booked", 2, start=0, end=60)]},
        {"ok": True, "messages": []},
    ]


sent = standing(
    "messages_sent",
    "Whenever a command creates, moves or ends a booking, the person of that booking gets one message, with the kind "
    "`booked`, `moved` or `cancelled`, the booking number, and the room and time that the booking has afterwards (for "
    "`cancelled`: had last). Every accepted `move` counts, also one to the old room and time. Nothing else sends a "
    "message, also no refused command. When one command affects several bookings, the messages are sent in the order "
    "of the booking numbers, "
    "together with those of the waiting requests that become bookings after it (`waiting_served`). Design: `Schedule` notes a message wherever it stores or removes a booking (`_store`, "
    "`cancel`), and `commands.answer` has them delivered, sorted, after each command and the waiting requests.",
)


@sent.case("book")
def a_booking_sends_booked(run):
    answers = run([BLUE, BOOK, {**BOOK, "person": "bob"}, inbox(), inbox("bob")])
    assert [a["messages"] for a in answers[-2:]] == [[message("booked", 1)], []]


@sent.case("move")
def a_move_sends_moved_with_the_new_place(run):
    stay = {**MOVE, "room": "blue", "start": 540, "end": 600}
    answers = run([BLUE, RED, BOOK, stay, MOVE, {**MOVE, "room": "green"}, {**MOVE, "booking": 2}, inbox()])
    assert answers[-1]["messages"] == [message("booked", 1), message("moved", 1), message("moved", 1, "red", 700, 760)]


@sent.case("cancel")
def a_cancel_sends_cancelled_with_the_last_place(run):
    answers = run([BLUE, RED, BOOK, MOVE, CANCEL, CANCEL, inbox()])
    assert answers[-1]["messages"] == [
        message("booked", 1),
        message("moved", 1, "red", 700, 760),
        message("cancelled", 1, "red", 700, 760),
    ]


@sent.case("book_series", "cancel_series")
def series_commands_send_one_message_per_booking_by_number(run):
    series = {**BOOK, "do": "book_series", "every": 1, "times": 2}
    later = {**MOVE, "room": "blue", "start": 5000, "end": 5060}
    answers = run([BLUE, series, later, {"do": "cancel_series", "series": 1}, inbox()])
    assert answers[-1]["messages"] == [
        message("booked", 1),
        message("booked", 2, start=1980, end=2040),
        message("moved", 1, start=5000, end=5060),
        message("cancelled", 1, start=5000, end=5060),
        message("cancelled", 2, start=1980, end=2040),
    ]


@sent.case("set_hours", "set_gap", "add_room", "bookings", "rooms", "free", "messages")
def other_commands_send_nothing(run):
    others = [
        {"do": "set_hours", "open": 0, "close": 100},
        {"do": "set_gap", "room": "blue", "minutes": 500},
        RED,
        {"do": "bookings", "room": "blue"},
        {"do": "rooms"},
        {"do": "free", "room": "blue", "day": 0},
        inbox(),
    ]
    assert run([BLUE, BOOK, *others, inbox()])[-1]["messages"] == [message("booked", 1)]


@sent.case("set_quota")
def a_quota_sends_nothing(run):
    quota = {"do": "set_quota", "person": "ann", "minutes": 0}
    answers = run([BLUE, BOOK, quota, inbox()])
    assert answers[-1]["messages"] == [message("booked", 1)]


@sent.case("waiting", "cancel_waiting")
def waiting_requests_send_nothing_by_themselves(run):
    wait = {**BOOK, "person": "bob", "wait": True}
    others = [wait, {"do": "waiting", "room": "blue"}, {"do": "cancel_waiting", "waiting": 1}]
    answers = run([BLUE, BOOK, *others, inbox("bob")])
    assert answers[-1]["messages"] == []


@sent.case("block")
def a_block_sends_cancelled_by_booking_number(run):
    later = {**BOOK, "start": 700, "end": 760}
    block = {"do": "block", "room": "blue", "start": 0, "end": 1000}
    answers = run([BLUE, later, BOOK, block, inbox()])
    assert answers[-1]["messages"][2:] == [message("cancelled", 1, start=700, end=760), message("cancelled", 2)]


@sent.case("unblock")
def an_unblock_sends_nothing_by_itself(run):
    block = {"do": "block", "room": "blue", "start": 0, "end": 100}
    answers = run([BLUE, BOOK, block, {"do": "unblock", "block": 1}, inbox()])
    assert answers[-1]["messages"] == [message("booked", 1)]


@sent.case("remove_room")
def removing_a_room_sends_cancelled_by_booking_number(run):
    later = {**BOOK, "start": 700, "end": 760}
    waiting = {**BOOK, "person": "bob", "wait": True}
    answers = run([BLUE, later, BOOK, waiting, {"do": "remove_room", "room": "blue"}, inbox(), inbox("bob")])
    assert answers[-2]["messages"][2:] == [message("cancelled", 1, start=700, end=760), message("cancelled", 2)]
    assert answers[-1]["messages"] == []
