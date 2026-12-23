from kit import standing, statement

ADD = {"do": "add_room", "room": "blue", "seats": 8}
RED = {"do": "add_room", "room": "red", "seats": 8}


def book(start, end, person="ann", room="blue"):
    return {"do": "book", "room": room, "start": start, "end": end, "person": person}


def move(number, start, end, room="blue"):
    return {"do": "move", "booking": number, "room": room, "start": start, "end": end}


def cancel(number):
    return {"do": "cancel", "booking": number}


def messages(person="ann"):
    return {"do": "messages", "person": person}


def message(kind, number, start, end, room="blue"):
    return {"kind": kind, "booking": number, "room": room, "start": start, "end": end}


listing = statement("messages", (
    "`messages` with `person` only reads and answers with `messages`, the list of `{\"kind\", \"booking\", \"room\", \"start\", "
    "\"end\"}` sent to that person (see `messages_about_bookings`), oldest first. `person` is compared exactly as it was given "
    "to `book`; messages sent under an earlier name of the person are among them (see `rename_person`). A person nobody heard of has the empty list."))


@listing.case()
def each_person_gets_their_own_oldest_first(run):
    got = run([ADD, book(540, 600), book(0, 10, "bo"), book(100, 200), messages(), messages("bo")])
    assert got[-2] == {"ok": True, "messages": [message("booked", 1, 540, 600), message("booked", 3, 100, 200)]}
    assert got[-1] == {"ok": True, "messages": [message("booked", 2, 0, 10)]}


@listing.case()
def unheard_persons_have_none(run):
    got = run([messages(), ADD, book(0, 10), messages("bo"), messages("Ann"), messages(" ann")])
    assert [got[i] for i in (0, 3, 4, 5)] == [{"ok": True, "messages": []}] * 4


told = standing("messages_about_bookings", (
    "Whenever a command creates, moves or ends a booking, the person of that booking gets one message about it, with the "
    "booking's number as `booking` and the `kind` `booked`, `moved` or `cancelled`. `room`, `start` and `end` are those the "
    "booking has after the command, for `cancelled` those it had last. A `move` to the room and time the booking already has "
    "is a move too. When one command affects several bookings, their messages are sent in the order of the booking numbers, "
    "lowest first. The one exception: `remove_room` sends nothing about a booking that started before now. Refused commands send nothing. Messages stay: later changes do not alter or remove them."))


@told.case("book", "messages")
def a_new_booking_is_told(run):
    got = run([ADD, book(540, 600), book(540, 600), messages()])
    assert got[-1]["messages"] == [message("booked", 1, 540, 600)]


@told.case("move", "messages")
def a_move_is_told_with_the_new_room_and_time(run):
    got = run([ADD, RED, book(0, 10), move(1, 20, 30, "red"), move(1, 20, 30, "red"), move(1, 0, 10, "green"), messages()])
    moved = message("moved", 1, 20, 30, "red")
    assert got[-1]["messages"] == [message("booked", 1, 0, 10), moved, moved]


@told.case("cancel", "messages")
def a_cancelled_booking_is_told_as_it_was_last(run):
    got = run([ADD, RED, book(0, 10), move(1, 20, 30, "red"), cancel(1), cancel(1), messages()])
    assert got[-1]["messages"] == [message("booked", 1, 0, 10), message("moved", 1, 20, 30, "red"),
                                   message("cancelled", 1, 20, 30, "red")]


@told.case("book_series", "messages")
def each_booking_of_a_series_is_told(run):
    series = {**book(0, 10), "do": "book_series", "every": 1, "times": 2}
    got = run([ADD, series, {**series, "times": 3}, messages()])
    assert got[-1]["messages"] == [message("booked", 1, 0, 10), message("booked", 2, 1440, 1450)]


@told.case("cancel_series", "messages")
def each_cancelled_booking_of_a_series_is_told_in_the_order_of_numbers(run):
    series = {**book(0, 10), "do": "book_series", "every": 1, "times": 3}
    got = run([ADD, series, move(1, 9000, 9010), cancel(2), {"do": "cancel_series", "series": 1}, messages()])
    assert got[-1]["messages"][-2:] == [message("cancelled", 1, 9000, 9010), message("cancelled", 3, 2880, 2890)]


for command in ("add_room", "bookings", "rooms", "free", "set_hours", "set_gap", "set_quota"):
    told.exempt_command(command, "it creates, moves and ends no booking")

told.exempt_command("waiting", "it creates, moves and ends no booking")
told.exempt_command("cancel_waiting", "it creates, moves and ends no booking")


@told.case("block", "messages")
def bookings_cancelled_by_a_block_are_told_in_the_order_of_numbers(run):
    block = {"do": "block", "room": "blue", "start": 0, "end": 100}
    got = run([ADD, book(50, 60), book(10, 20), book(200, 210), block, messages()])
    assert got[-1]["messages"][3:] == [message("cancelled", 1, 50, 60), message("cancelled", 2, 10, 20)]


told.exempt_command("unblock", "it creates, moves and ends no booking")
told.exempt_command("blocks", "it creates, moves and ends no booking")


@told.case("remove_room", "messages")
def bookings_cancelled_with_their_room_are_told_in_the_order_of_numbers(run):
    remove = {"do": "remove_room", "room": "blue"}
    got = run([ADD, book(50, 60), book(10, 20), book(0, 10, "bo"), {**book(0, 10), "wait": True}, remove, ADD, messages(),
               messages("bo")])
    assert got[-2]["messages"] == [message("booked", 1, 50, 60), message("booked", 2, 10, 20),
                                   message("cancelled", 1, 50, 60), message("cancelled", 2, 10, 20)]
    assert got[-1]["messages"] == [message("booked", 3, 0, 10), message("cancelled", 3, 0, 10)]


@told.case("swap", "messages")
def both_swapped_bookings_are_told_in_the_order_of_numbers(run):
    swap = {"do": "swap", "first": 2, "second": 1}
    got = run([ADD, RED, book(0, 10), book(20, 30, room="red"), swap, messages()])
    assert got[-1]["messages"][2:] == [message("moved", 1, 20, 30, "red"), message("moved", 2, 0, 10)]


told.exempt_command("find", "it creates, moves and ends no booking")


told.exempt_command("join", "it creates, moves and ends no booking")


@told.case("now", "set_confirm", "messages")
def bookings_cancelled_for_lack_of_confirming_are_told_in_the_order_of_numbers(run):
    given = [book(50, 60), book(10, 20), {"do": "set_confirm", "minutes": 100}]
    got = run([ADD, *given, messages(), {"do": "now", "time": 0}, messages()])
    assert got[-3]["messages"] == [message("booked", 1, 50, 60), message("booked", 2, 10, 20)]
    assert got[-1]["messages"][2:] == [message("cancelled", 1, 50, 60), message("cancelled", 2, 10, 20)]


@told.case("confirm", "messages")
def confirming_sends_nothing(run):
    confirm = {"do": "confirm", "booking": 1}
    got = run([ADD, book(0, 10), confirm, confirm, messages()])
    assert got[-1]["messages"] == [message("booked", 1, 0, 10)]


told.exempt_command("set_confirm", "it creates, moves and ends no booking")

told.exempt_command("usage", "it creates, moves and ends no booking")


@told.case("rename_person", "messages")
def renaming_sends_nothing(run):
    rename = {"do": "rename_person", "person": "ann", "name": "anna"}
    got = run([ADD, book(0, 10), rename, messages("anna")])
    assert got[-1]["messages"] == [message("booked", 1, 0, 10)]


told.exempt_command("plan", "it creates, moves and ends no booking")
