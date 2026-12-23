from kit import statement

BLUE = {"do": "add_room", "room": "blue", "seats": 8}
RED = {"do": "add_room", "room": "red", "seats": 2}
HALL = {"do": "join", "room": "hall", "parts": ["blue", "red"]}
USAGE = {"do": "usage", "week": 0}
WEEK = 10080


def book(start, end, room="blue", **more):
    return {"do": "book", "room": room, "start": start, "end": end, "person": "ann", **more}


def minutes(answer):
    return {r["room"]: r["minutes"] for r in answer["rooms"]}


usage = statement("usage", (
    "`usage` with `week` (see `day_and_week`) only reads and answers with `rooms`, a list with `{\"room\", \"minutes\"}` for "
    "every room, also those with 0, in the order of lists of rooms (see `room_lists_by_seats`). `minutes` is how many minutes "
    "of that week the room is booked: the sum of `end` - `start` over the bookings, not cancelled, whose `start` lies in the "
    "week (the minutes week*10080 up to (week+1)*10080), made for the room itself or for a joined room it is a part of (see "
    "`join`). So a booking of a joined room counts for it and for each of its parts, but a booking of a part does not count "
    "for the joined room, nor does a booking of a joined room count for another joined room that shares a part. Past and "
    "unconfirmed bookings count like all others; waiting requests, blocks and gaps do not count."))


@usage.case()
def a_joined_booking_counts_for_its_parts_but_not_the_other_way(run):
    other = [{"do": "add_room", "room": "green", "seats": 3}, {"do": "join", "room": "other", "parts": ["red", "green"]}]
    got = run([BLUE, RED, HALL, *other, book(0, 60, "hall"), book(100, 130), book(200, 210, "other"), USAGE])[-1]
    assert got == {"ok": True, "rooms": [{"room": "hall", "minutes": 60}, {"room": "blue", "minutes": 90},
                                         {"room": "other", "minutes": 10}, {"room": "green", "minutes": 10},
                                         {"room": "red", "minutes": 70}]}


@usage.case()
def only_bookings_of_the_asked_week_count(run):
    given = [book(WEEK - 10, WEEK), book(WEEK, WEEK + 20), book(2 * WEEK, 2 * WEEK + 30)]
    got = run([BLUE, *given, USAGE, {**USAGE, "week": 1}, {**USAGE, "week": 3}])[-3:]
    assert [minutes(a)["blue"] for a in got] == [10, 20, 0]


@usage.case()
def what_is_cancelled_waiting_blocked_or_a_gap_does_not_count(run):
    given = [{"do": "set_gap", "room": "blue", "minutes": 5}, book(0, 10), book(20, 30), book(0, 10, wait=True),
             {"do": "block", "room": "blue", "start": 100, "end": 200}, {"do": "cancel", "booking": 2}]
    assert minutes(run([BLUE, *given, USAGE])[-1]) == {"blue": 10}


@usage.case()
def past_and_unconfirmed_bookings_count(run):
    got = run([BLUE, book(0, 10), book(500, 520), {"do": "now", "time": 100}, {"do": "set_confirm", "minutes": 5}, USAGE])
    assert minutes(got[-1]) == {"blue": 30}


@usage.case()
def without_rooms_the_list_is_empty(run):
    assert run([USAGE]) == [{"ok": True, "rooms": []}]
