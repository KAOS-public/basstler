from kit import standing, statement

ADD = {"do": "add_room", "room": "blue", "seats": 8}
LIST = {"do": "bookings", "room": "blue"}


def series(times=3, every=7, start=540, end=600, room="blue", person="ann"):
    return {"do": "book_series", "room": room, "start": start, "end": end, "person": person, "every": every, "times": times}


def book(start, end):
    return {"do": "book", "room": "blue", "start": start, "end": end, "person": "ann"}


def cancel_series(number):
    return {"do": "cancel_series", "series": number}


def starts(answer):
    return [b["start"] for b in answer["bookings"]]


booking = statement("book_series", (
    "`book_series` with `room`, `start`, `end`, `person`, `every`, `times` and optionally `people` makes `times` bookings of "
    "that room: booking number i (from 0) runs from `start` + i*`every`*1440 up to `end` + i*`every`*1440, so `every` counts "
    "days. `every` and `times` must be there and be whole numbers (JSON integers) of at least 1, otherwise `bad_value`; "
    "`room`, `start`, `end`, `person` and `people` are as in `book` (`people` left out is 1). It answers with `series`, the "
    "number of the series: accepted series are numbered 1, 2, 3, ..., apart from the booking numbers, and a number is never "
    "used again; with `bookings`, the list of the booking numbers in the order of time; and with `minutes` (see "
    "`minutes_of_placed_persons`). Each of them is a booking like one of `book`: it takes the next booking number and can be "
    "listed, moved and cancelled by itself."))


@booking.case()
def the_same_time_is_booked_every_so_many_days(run):
    got = run([ADD, book(0, 10), {**series(), "people": 2}, series(times=1, every=1, start=700, end=710), LIST])
    assert got[2] == {"ok": True, "series": 1, "bookings": [2, 3, 4], "minutes": 190}
    assert got[3] == {"ok": True, "series": 2, "bookings": [5], "minutes": 200}
    assert [(b["booking"], b["start"], b["end"], b["people"]) for b in got[4]["bookings"]] == [
        (1, 0, 10, 1), (2, 540, 600, 2), (5, 700, 710, 1), (3, 10620, 10680, 2), (4, 20700, 20760, 2)]


@booking.case()
def bad_every_and_times_are_refused(run):
    values = (0, -1, 1.5, 1.0, "1", None, True)
    bad = [{**series(), field: value} for field in ("every", "times") for value in values]
    bad += [{k: v for k, v in series().items() if k != field} for field in ("every", "times")]
    bad += [{**series(), "people": 0}, series(end=540)]
    assert run([ADD, *bad])[1:] == [{"ok": False, "error": "bad_value"}] * len(bad)


whole = statement("series_all_or_nothing", (
    "The bookings of `book_series` are made in the order of time, and each must meet all rules of `book`, given the bookings "
    "that exist and those of the series made before it, so also the room's gap between two of its own. When one is refused, "
    "the whole command is refused with the error of the first one (in time) that is refused, and nothing is booked: no "
    "booking or series number is used and no message is sent."))


@whole.case()
def a_later_refusal_books_nothing(run):
    got = run([ADD, book(3430, 3490), series(every=1), LIST, {"do": "messages", "person": "ann"}, series(every=3)])
    assert got[2] == {"ok": False, "error": "taken"}
    assert starts(got[3]) == [3430]
    assert len(got[4]["messages"]) == 1
    assert [got[5]["series"], got[5]["bookings"]] == [1, [2, 3, 4]]


@whole.case()
def the_error_is_that_of_the_first_refused_booking(run):
    hours = {"do": "set_hours", "open": 600, "close": 700}
    got = run([ADD, book(2040, 2100), hours, series(every=1), series(every=1, start=600, end=660)])
    assert [a["error"] for a in got[3:]] == ["outside_hours", "taken"]


@whole.case()
def the_gap_holds_between_bookings_of_one_series(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 1381}
    got = run([ADD, gap, series(every=1), LIST, series(every=2)])
    assert [got[2]["error"], got[3]["bookings"], got[4]["bookings"]] == ["taken", [], [1, 2, 3]]


cancelling = statement("cancel_series", (
    "`cancel_series` with `series` cancels all bookings of that series that still exist and have not started before now (see `past_bookings_stay`), also those that were moved to another "
    "room or time, and answers with `cancelled`, how many it cancelled. Other bookings stay."))


@cancelling.case()
def what_is_left_of_the_series_is_cancelled(run):
    red = {"do": "add_room", "room": "red", "seats": 8}
    move = {"do": "move", "booking": 1, "room": "red", "start": 0, "end": 10}
    got = run([ADD, red, series(), series(start=700, end=710), move, {"do": "cancel", "booking": 2}, cancel_series(1),
               {**LIST, "room": "red"}, LIST])
    assert got[6] == {"ok": True, "cancelled": 2}
    assert got[7]["bookings"] == []
    assert [b["booking"] for b in got[8]["bookings"]] == [4, 5, 6]


missing = standing("unknown_series", (
    "A command that names a series refuses one that does not exist, or has no booking left (all cancelled, by whatever "
    "command) or only bookings that started before now, with `unknown_series`. A moved booking is still left in its series."))


@missing.case("cancel_series")
def absent_and_emptied_series_are_unknown(run):
    got = run([ADD, book(0, 10), cancel_series(1), cancel_series(None), series(times=1), {"do": "cancel", "booking": 2},
               cancel_series(1), series(times=1), cancel_series(2), cancel_series(2), cancel_series(0), cancel_series("1"), LIST])
    assert [got[i]["error"] for i in (2, 3, 6, 9, 10, 11)] == ["unknown_series"] * 6
    assert starts(got[-1]) == [0]


for command in ("add_room", "book", "cancel", "move", "bookings", "rooms", "free", "set_hours", "set_gap", "messages",
                "book_series", "set_quota"):
    missing.exempt_command(command, "it names no series")

missing.exempt_command("waiting", "it names no series")
missing.exempt_command("cancel_waiting", "it names no series")

missing.exempt_command("block", "it names no series")
missing.exempt_command("unblock", "it names no series")
missing.exempt_command("blocks", "it names no series")


@missing.case("remove_room", "cancel_series")
def a_series_emptied_by_removing_a_room_is_unknown(run):
    remove = {"do": "remove_room", "room": "blue"}
    red = {"do": "add_room", "room": "red", "seats": 8}
    move = {"do": "move", "booking": 3, "room": "red", "start": 0, "end": 10}
    got = run([ADD, red, series(times=1), series(times=2, start=700, end=710), move, remove, cancel_series(1), cancel_series(2)])
    assert [got[6]["error"], got[7]] == ["unknown_series", {"ok": True, "cancelled": 1}]


missing.exempt_command("swap", "it names no series")


missing.exempt_command("find", "it names no series")


missing.exempt_command("join", "it names no series")


missing.exempt_command("now", "it names no series")


missing.exempt_command("confirm", "it names no series")
missing.exempt_command("set_confirm", "it names no series")

missing.exempt_command("usage", "it names no series")


missing.exempt_command("rename_person", "it names no series")


missing.exempt_command("plan", "it names no series")
