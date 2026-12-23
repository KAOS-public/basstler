from kit import standing, statement

from shared import SWAP
from shared import ADD, BLOCK, BOOK, CANCEL, CANCEL_SERIES, GAP, HOURS, LIST, MOVE, OK, SERIES, booked, made, refused

DAY = 1440


def spans(answer):
    return [(b["booking"], b["start"], b["end"]) for b in answer["bookings"]]


booking = statement(
    "book_series",
    "`book_series` books the same time of day several times in the room `room` for `person`: for i = 0 up to `times` - 1 "
    "from `start` + i * `every` * 1440 to `end` + i * `every` * 1440, so `every` counts days. `room`, `start`, `end`, "
    "`person` and `people` are as in `book` (`people` can be left out, then 1). `every` and `times` are both needed, JSON "
    "integers of at least 1 (true, 2.0 and \"2\" are not), otherwise `bad_value`. It answers with `series`, the number "
    "of the series (1, 2, 3, ... over all rooms; a refused command uses none), `bookings`, the list of the booking "
    "numbers in the order of time, and `minutes` (see `placing_answers_minutes`). Each booking of a series is an ordinary "
    "booking with its own number from the same count as those of `book`, and its own message.",
)


@booking.case()
def books_every_so_many_days(run):
    answers = run([ADD, {**SERIES, "people": 2}, LIST])
    assert answers[1] == made(1, [1, 2, 3], 180)
    assert answers[2]["bookings"] == [
        {"booking": n + 1, "start": 540 + n * 7 * DAY, "end": 600 + n * 7 * DAY, "person": "ann", "people": 2} for n in range(3)]


@booking.case()
def numbers_of_series_and_bookings_only_grow(run):
    once = {**SERIES, "start": 700, "end": 800, "every": 1, "times": 1}
    answers = run([ADD, BOOK, SERIES, {**once, "start": 900, "end": 960}, CANCEL_SERIES, once, LIST])
    assert answers[2] == refused("taken")
    assert answers[3] == made(1, [2], 120)
    assert answers[5] == made(2, [3], 160)


@booking.case()
def every_and_times_must_be_whole_numbers(run):
    wrong = [{field: value} for field in ("every", "times") for value in (0, -1, 1.5, 2.0, "2", None, True)]
    bare = [{k: v for k, v in SERIES.items() if k != field} for field in ("every", "times")]
    given = [{**SERIES, **w} for w in wrong] + bare + [{**SERIES, "people": 0}, {**SERIES, "end": 540}]
    assert run([ADD, *given])[1:] == [refused("bad_value")] * len(given)


whole = statement(
    "series_all_or_nothing",
    "The bookings of `book_series` are made in the order of time, and each must meet all rules for a new booking, also "
    "those added later, given the bookings that exist and the earlier ones of the series. When one is refused, the whole "
    "command is refused with the error of the first one that is refused, and nothing is booked: no booking, booking "
    "number, series number or message.",
)


@whole.case()
def a_later_refusal_books_nothing(run):
    in_the_way = {**BOOK, "start": 540 + 14 * DAY, "end": 600 + 14 * DAY, "person": "bob"}
    answers = run([ADD, in_the_way, SERIES, LIST, {"do": "messages", "person": "ann"}, {**SERIES, "times": 2}])
    assert answers[2] == refused("taken")
    assert spans(answers[3]) == [(1, 540 + 14 * DAY, 600 + 14 * DAY)]
    assert answers[4] == {"ok": True, "messages": []}
    assert answers[5] == made(1, [2, 3], 120)


@whole.case()
def the_bookings_of_the_series_are_in_each_others_way(run):
    answers = run([ADD, {**GAP, "minutes": DAY}, {**SERIES, "every": 1, "times": 2}, {**SERIES, "every": 2, "times": 2}])
    assert answers[2:] == [refused("taken"), made(1, [1, 2], 120)]


cancelling = statement(
    "cancel_series",
    "`cancel_series` cancels all bookings of the series with the number `series` that still exist and have not started (see "
    "`started_bookings_stay`), wherever they were moved to, and answers with `cancelled`, how many it cancelled. Other bookings stay.",
)


@cancelling.case()
def cancels_what_is_left_of_the_series(run):
    red = {**ADD, "room": "red"}
    other = {**SERIES, "start": 700, "end": 800}
    away = {**MOVE, "booking": 2, "room": "red"}
    answers = run([ADD, red, SERIES, other, CANCEL, away, CANCEL_SERIES, LIST, {**LIST, "room": "red"}])
    assert answers[6] == {"ok": True, "cancelled": 2}
    assert [b["booking"] for b in answers[7]["bookings"]] == [4, 5, 6]
    assert answers[8] == {"ok": True, "bookings": []}


lookup = standing(
    "series_lookup",
    "A command that names a series by its number in `series` refuses a series that does not exist, or has no booking "
    "left, with `unknown_series`. So does a `series` that is not a JSON integer (true and 1.0 are not) or is missing. A "
    "series has a booking left as long as one of its bookings exists, in any room, that has not started (see "
    "`started_bookings_stay`).",
)


@lookup.case("cancel_series")
def only_a_series_with_bookings_is_cancelled(run):
    given = [{**CANCEL_SERIES, "series": n} for n in (9, 0, True, 1.0, "1", [1], None)] + [{"do": "cancel_series"}]
    once = {**SERIES, "start": 700, "end": 800, "times": 1}
    answers = run([ADD, CANCEL_SERIES, BOOK, SERIES, once, *given, CANCEL_SERIES, CANCEL_SERIES])
    unknown = refused("unknown_series")
    assert answers[1] == unknown and answers[3] == refused("taken")
    assert answers[5:-2] == [unknown] * len(given)
    assert answers[-2:] == [{"ok": True, "cancelled": 1}, unknown]


@lookup.case("cancel_series")
def a_series_emptied_one_by_one_is_unknown(run):
    once = {**SERIES, "times": 1}
    assert run([ADD, once, CANCEL, CANCEL_SERIES])[-2:] == [OK, refused("unknown_series")]


for command in ("add_room", "book", "move", "cancel", "bookings", "rooms", "set_hours", "set_gap", "set_quota", "free", "messages", "waiting", "cancel_waiting"):
    lookup.exempt_command(command, "it names no series")
lookup.exempt_command("book_series", "it makes a new series and names none")

membership = standing(
    "bookings_stay_in_their_series",
    "A booking made by `book_series` stays in that series, with every change to it, until it is cancelled. No other "
    "booking is ever in that series.",
)


@membership.case("move", "cancel_series")
def a_moved_booking_stays_in_its_series(run):
    answers = run([ADD, SERIES, {**MOVE, "start": 100, "end": 130}, CANCEL_SERIES, LIST])
    assert answers[3:] == [{"ok": True, "cancelled": 3}, {"ok": True, "bookings": []}]


@membership.case("book", "book_series")
def other_bookings_are_not_in_the_series(run):
    later = {**SERIES, "start": 700, "end": 800}
    answers = run([ADD, SERIES, later, {**BOOK, "start": 900, "end": 960}, CANCEL_SERIES, LIST])
    assert [b["booking"] for b in answers[-1]["bookings"]] == [4, 7, 5, 6]


@membership.case("cancel")
def a_cancelled_booking_is_no_longer_counted(run):
    assert run([ADD, SERIES, CANCEL, CANCEL_SERIES])[-1] == {"ok": True, "cancelled": 2}


for command in ("add_room", "bookings", "rooms", "set_hours", "set_gap", "set_quota", "free", "messages", "waiting", "cancel_waiting"):
    membership.exempt_command(command, "it makes and changes no booking")
for command in ("block", "unblock", "blocks"):
    lookup.exempt_command(command, "it names no series")
for command in ("unblock", "blocks"):
    membership.exempt_command(command, "it makes and changes no booking")


@membership.case("block", "cancel_series")
def a_blocked_booking_is_no_longer_counted(run):
    assert run([ADD, SERIES, BLOCK | {"start": 0, "end": 1000}, CANCEL_SERIES])[-1] == {"ok": True, "cancelled": 2}
lookup.exempt_command("remove_room", "it names no series")


@membership.case("remove_room", "cancel_series")
def a_removed_room_takes_only_its_bookings_from_a_series(run):
    red = {**ADD, "room": "red"}
    away = {**MOVE, "booking": 2, "room": "red"}
    gone = {"do": "remove_room", "room": "blue"}
    assert run([ADD, red, SERIES, away, gone, {"do": "cancel_series", "series": 1}])[-1] == {"ok": True, "cancelled": 1}
lookup.exempt_command("swap", "it names no series")


@membership.case("swap", "cancel_series")
def a_swapped_booking_stays_in_its_series(run):
    other = {**BOOK, "start": 700, "end": 800}
    answers = run([ADD, {**SERIES, "times": 1}, other, SWAP, CANCEL_SERIES, LIST])
    assert answers[4] == {"ok": True, "cancelled": 1}
    assert spans(answers[5]) == [(2, 540, 600)]
lookup.exempt_command("find", "it names no series")
membership.exempt_command("find", "it makes and changes no booking")

lookup.exempt_command("join", "it names no series")
membership.exempt_command("join", "it makes and changes no booking")
lookup.exempt_command("now", "it names no series")



lookup.exempt_command("confirm", "it names no series")
lookup.exempt_command("set_confirm", "it names no series")
membership.exempt_command("confirm", "it makes, moves and ends no booking")
membership.exempt_command("set_confirm", "it makes, moves and ends no booking")


@membership.case("now", "cancel_series")
def an_unconfirmed_booking_is_no_longer_counted(run):
    given = [ADD, SERIES, {"do": "set_confirm", "minutes": 600}, {"do": "now", "time": 0}, CANCEL_SERIES]
    assert run(given)[-1] == {"ok": True, "cancelled": 2}


lookup.exempt_command("usage", "it names no series")
membership.exempt_command("usage", "it makes and changes no booking")


lookup.exempt_command("rename_person", "it names no series")


@membership.case("rename_person")
def a_renamed_series_stays_one(run):
    answers = run([{"do": "add_room", "room": "blue", "seats": 8},
                   {"do": "book_series", "room": "blue", "start": 540, "end": 600, "person": "ann", "every": 1, "times": 2},
                   {"do": "rename_person", "person": "ann", "name": "anna"}, {"do": "cancel_series", "series": 1}])
    assert answers[-1] == {"ok": True, "cancelled": 2}


lookup.exempt_command("plan", "it names no series")
membership.exempt_command("plan", "it makes and changes no booking")
