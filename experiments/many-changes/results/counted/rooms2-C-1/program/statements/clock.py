from kit import standing, statement

ADD = {"do": "add_room", "room": "blue", "seats": 8}
RED = {"do": "add_room", "room": "red", "seats": 8}
LIST = {"do": "bookings", "room": "blue"}
WAITING = {"do": "waiting", "room": "blue"}
MESSAGES = {"do": "messages", "person": "ann"}


def now(time):
    return {"do": "now", "time": time}


def book(start, end, room="blue", **more):
    return {"do": "book", "room": room, "start": start, "end": end, "person": "ann", **more}


def series(start, end, times=2):
    return {**book(start, end), "do": "book_series", "every": 1, "times": times}


def move(number, start, end, room="blue"):
    return {"do": "move", "booking": number, "room": room, "start": start, "end": end}


def cancel(number):
    return {"do": "cancel", "booking": number}


def block(start, end):
    return {"do": "block", "room": "blue", "start": start, "end": end}


def swap(first, second):
    return {"do": "swap", "first": first, "second": second}


def outcomes(run, *commands):
    return [a.get("error", "ok") for a in run(list(commands))]


def numbers(answer):
    return [b["booking"] for b in answer["bookings"]]


clock = statement("clock", (
    "`now` with `time` tells the program the present time, in minutes counted from the beginning of day 0; it answers with "
    "nothing but `ok`. `time` must be there and be a whole number (JSON integer) not smaller than the present time until then, "
    "which is 0 at the start, otherwise `bad_value`, which leaves the time as it was. The same time again is accepted. The "
    "time changes only by `now`. A booking, block or request \'started before now\' when its `start` is smaller than the "
    "present time; one that starts exactly now has not."))


@clock.case()
def time_only_goes_forward(run):
    bad = [now(value) for value in (-1, 1.5, 700.0, "700", None, True, 599)] + [{"do": "now"}]
    got = run([now(0), now(600), *bad, now(600), now(601)])
    assert got == [{"ok": True}] * 2 + [{"ok": False, "error": "bad_value"}] * len(bad) + [{"ok": True}] * 2


ahead = standing("nothing_put_into_the_past", (
    "No command, also none added later, books, moves or blocks to a time that starts before now (see `clock`): it is refused "
    "with `past`, which stands directly before `too_small` in `error_order`. A time that starts exactly now is accepted. A "
    "`book` with `wait` true is refused too and does not wait."))


@ahead.case("book", "now")
def book_may_start_now_but_not_before(run):
    large = book(599, 700, people=9)
    got = outcomes(run, ADD, book(700, 800), now(600), large, book(599, 700, wait=True), book(599, 750), book(600, 700),
                   book(599, 700, "red"))
    assert got[3:] == ["past", "past", "past", "ok", "unknown_room"]


@ahead.case("book_series")
def a_series_starting_in_the_past_books_nothing(run):
    got = run([ADD, now(600), series(599, 610), LIST, series(600, 610)])
    assert [got[2]["error"], got[3]["bookings"], got[4]["bookings"]] == ["past", [], [1, 2]]


@ahead.case("move")
def move_cannot_go_into_the_past(run):
    got = outcomes(run, ADD, book(700, 800), now(600), move(1, 599, 650), move(1, 600, 650))
    assert got[3:] == ["past", "ok"]


@ahead.case("block")
def a_block_cannot_start_in_the_past(run):
    got = run([ADD, now(600), block(599, 700), block(600, 700)])
    assert [got[2]["error"], got[3]["block"]] == ["past", 1]


@ahead.case("swap")
def swap_of_bookings_ahead_puts_nothing_into_the_past(run):
    got = run([ADD, book(600, 610), book(700, 710), now(600), swap(1, 2), LIST])
    assert [got[4]["ok"], numbers(got[5])] == [True, [2, 1]]


stay = standing("past_bookings_stay", (
    "A booking that started before now (see `clock`), also one that has not ended, can no longer be cancelled, moved, "
    "swapped or confirmed, by any command, also none added later. A command that names such a booking to do so (`cancel`, `move`, "
    "`swap` with it as either one, `confirm`) refuses with `past`, after `unknown_room` and `unknown_booking` (see `error_order`). A "
    "command that cancels several bookings (`cancel_series`, `block`, `now`, see `unconfirmed_bookings_are_cancelled`) leaves them as they are and does not count them. The "
    "one exception is `remove_room`, which removes them without a message. They are still listed and count for quotas, "
    "`minutes`, gaps and overlaps as before."))


@stay.case("cancel", "now")
def a_started_booking_cannot_be_cancelled(run):
    got = run([ADD, book(500, 590), book(600, 610), now(600), cancel(1), cancel(9), cancel(2), LIST])
    assert [got[4]["error"], got[5]["error"], got[6]["ok"], numbers(got[7])] == ["past", "unknown_booking", True, [1]]


@stay.case("move")
def a_started_booking_cannot_be_moved(run):
    got = outcomes(run, ADD, book(500, 510), now(600), move(1, 700, 710), move(1, 700, 710, "red"), move(9, 0, 10))
    assert got[3:] == ["past", "unknown_room", "unknown_booking"]


@stay.case("swap")
def a_started_booking_cannot_be_swapped(run):
    got = outcomes(run, ADD, book(500, 510), book(700, 710), now(600), swap(1, 2), swap(2, 1), swap(1, 9))
    assert got[4:] == ["past", "past", "unknown_booking"]


@stay.case("cancel_series", "messages")
def a_series_loses_only_what_has_not_started(run):
    cancel_series = {"do": "cancel_series", "series": 1}
    got = run([ADD, series(500, 510, 3), now(600), cancel_series, cancel_series, LIST, MESSAGES])
    assert [got[3], got[4]["error"], numbers(got[5])] == [{"ok": True, "cancelled": 2}, "unknown_series", [1]]
    assert [m["booking"] for m in got[6]["messages"] if m["kind"] == "cancelled"] == [2, 3]


@stay.case("block")
def a_block_leaves_started_bookings(run):
    got = run([ADD, book(500, 700), book(700, 800), now(600), block(600, 900), LIST])
    assert numbers(got[5]) == [1]


@stay.case("remove_room", "messages")
def removing_a_room_drops_started_bookings_silently(run):
    got = run([ADD, book(500, 700), book(700, 800), now(600), {"do": "remove_room", "room": "blue"}, MESSAGES, ADD, LIST,
               cancel(1)])
    assert [(m["kind"], m["booking"]) for m in got[5]["messages"]] == [("booked", 1), ("booked", 2), ("cancelled", 2)]
    assert [got[7]["bookings"], got[8]["error"]] == [[], "unknown_booking"]


expired = standing("past_waiting_requests_end", (
    "A waiting request whose `start` is before now (see `clock`) ends, without a message and without taking a booking "
    "number, whatever brought the time there; it is no longer listed, never booked, and `unknown_waiting` where named. One "
    "that starts exactly now keeps waiting."))


@expired.case("now", "waiting", "cancel_waiting", "messages")
def requests_that_start_before_now_end(run):
    got = run([ADD, book(500, 700), book(500, 510, wait=True), book(600, 610, wait=True), now(600), WAITING,
               {"do": "cancel_waiting", "waiting": 1}, MESSAGES])
    assert [w["waiting"] for w in got[5]["waiting"]] == [2]
    assert [got[6]["error"], len(got[7]["messages"])] == ["unknown_waiting", 1]


OTHERS = ("add_room", "join", "remove_room", "rooms", "bookings", "free", "find", "set_hours", "set_gap", "set_quota",
          "messages", "waiting", "cancel_waiting", "unblock", "blocks")
for command in (*OTHERS, "cancel", "cancel_series", "now"):
    ahead.exempt_command(command, "it books, moves and blocks nothing")
for command in OTHERS:
    if command not in ("remove_room", "messages"):
        stay.exempt_command(command, "it cancels, moves and swaps no booking")
for command in ("book", "book_series"):
    stay.exempt_command(command, "it only makes new bookings")
for command in (*OTHERS, "book", "cancel", "book_series", "cancel_series", "move", "swap", "block"):
    if command not in ("messages", "waiting", "cancel_waiting"):
        expired.exempt_command(command, "it does not change the time, and no request can be made to start before now")


@stay.case("confirm")
def a_started_booking_cannot_be_confirmed(run):
    confirm = {"do": "confirm", "booking": 1}
    got = outcomes(run, ADD, book(500, 510), now(500), confirm, now(501), confirm)
    assert [got[3], got[5]] == ["ok", "past"]


@stay.case("now", "set_confirm")
def a_new_time_cancels_no_started_booking(run):
    got = run([ADD, book(500, 700), book(700, 800), {"do": "set_confirm", "minutes": 1000}, now(600), LIST])
    assert numbers(got[5]) == [1]


stay.exempt_command("set_confirm", "it only changes a setting; bookings are cancelled by `now`")
ahead.exempt_command("confirm", "it books, moves and blocks nothing")
ahead.exempt_command("set_confirm", "it books, moves and blocks nothing")
expired.exempt_command("confirm", "it does not change the time, and no request can be made to start before now")
expired.exempt_command("set_confirm", "it does not change the time, and no request can be made to start before now")

ahead.exempt_command("usage", "it books, moves and blocks nothing")

stay.exempt_command("usage", "it cancels, moves and swaps no booking")

expired.exempt_command("usage", "it does not change the time, and no request can be made to start before now")


ahead.exempt_command("rename_person", "it books, moves and blocks nothing")


@stay.case("rename_person", "now", "book", "bookings", "cancel")
def a_started_booking_is_renamed_and_still_stays(run):
    book = {"do": "book", "room": "blue", "start": 0, "end": 10, "person": "ann"}
    got = run([{"do": "add_room", "room": "blue", "seats": 8}, book, {"do": "now", "time": 5},
               {"do": "rename_person", "person": "ann", "name": "anna"}, {"do": "bookings", "room": "blue"},
               {"do": "cancel", "booking": 1}])
    assert [got[4]["bookings"][0]["person"], got[5]["error"]] == ["anna", "past"]


expired.exempt_command("rename_person", "it changes neither the time nor when a waiting request starts")


ahead.exempt_command("plan", "it books, moves and blocks nothing")
stay.exempt_command("plan", "it cancels, moves and swaps no booking")
expired.exempt_command("plan", "it does not change the time, and no request can be made to start before now")
