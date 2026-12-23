from kit import statement

from shared import ADD, BLOCK, BOOK, CANCEL, JOIN, JOINED, MOVE, RED, USAGE, WAIT, used

WEEK = 7 * 1440

counting = statement(
    "usage",
    "`usage` answers with `rooms`, a list with `{\"room\", \"minutes\"}` for every room, also for those booked 0 minutes "
    "(in the order of `rooms_sorted`; none when there is no room): `minutes` is how many minutes of the week `week` (see "
    "`day_and_week`) the room is booked, the sum of `end - start` over the bookings that exist now, start in that week "
    "(start // 10080) and count for the room. A booking counts for the room it is in and, when that is a joined room (see "
    "`join`), also for each of its parts, whether it was made before or after other rooms were joined. It does not count "
    "for any other room: a booking of a part not for the joined room, and one of a joined room not for another joined room "
    "with a part in common. Each booking counts in full once per room it counts for; `people`, persons and seats do not "
    "matter. Bookings that have started or ended count; cancelled bookings, waiting requests, blocks and gaps do not. "
    "`usage` changes no booking.",
)


@counting.case()
def every_room_is_listed_with_the_minutes_of_the_week(run):
    assert run([USAGE]) == [used()]
    red = {**ADD, "room": "red", "seats": 20}
    later = {**BOOK, "start": 700, "end": 760, "person": "bob", "people": 4}
    answers = run([ADD, red, BOOK, later, USAGE])
    assert answers[-1] == used(("red", 0), ("blue", 120))


@counting.case()
def a_booking_belongs_to_the_week_of_its_start(run):
    spans = [(WEEK - 10, WEEK), (WEEK, WEEK + 20), (2 * WEEK - 30, 2 * WEEK), (2 * WEEK, 2 * WEEK + 40)]
    given = [{**BOOK, "start": s, "end": e} for s, e in spans]
    answers = run([ADD, *given] + [{**USAGE, "week": n} for n in (0, 1, 2, 3)])
    assert answers[-4:] == [used(("blue", n)) for n in (10, 50, 40, 0)]


@counting.case()
def only_bookings_that_exist_count(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 30}
    block = {**BLOCK, "start": 880, "end": 1100}
    waiting = {**WAIT, "start": 550, "end": 900}
    answers = run([ADD, gap, BOOK, waiting, block, USAGE, {**MOVE, "start": WEEK, "end": WEEK + 15}, CANCEL, USAGE])
    assert answers[5] == used(("blue", 60))
    assert answers[-1] == used(("blue", 0))


@counting.case()
def a_joined_room_counts_for_its_parts_and_not_the_other_way_round(run):
    green = {**ADD, "room": "green", "seats": 2}
    wide = {**JOIN, "room": "wide", "parts": ["red", "green"]}
    hall = {**BOOK, "room": "hall", "start": 700, "end": 730}
    red = {**BOOK, "room": "red", "start": 800, "end": 805}
    before = [ADD, RED, green, {**BOOK, "room": "red"}]
    answers = run(before + [JOIN, wide, hall, red, USAGE])
    assert answers[-1] == used(("hall", 30), ("wide", 0), ("blue", 30), ("red", 95), ("green", 0))
    in_wide = run(JOINED + [green, wide, {**BOOK, "room": "wide"}, USAGE])
    assert in_wide[-1] == used(("hall", 0), ("wide", 60), ("blue", 0), ("red", 60), ("green", 60))
