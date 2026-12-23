"""How many minutes a week a person can have booked."""

from kit import standing, statement

OK = {"ok": True}
OVER = {"ok": False, "error": "over_quota"}
BLUE = {"do": "add_room", "room": "blue", "seats": 8}
RED = {"do": "add_room", "room": "red", "seats": 8}
WEEK = 7 * 1440


def quota(minutes, person="ann"):
    return {"do": "set_quota", "person": person, "minutes": minutes}


def book(start, end, room="blue", person="ann"):
    return {"do": "book", "room": room, "start": start, "end": end, "person": person}


def move(number, start, end, room="blue"):
    return {"do": "move", "booking": number, "room": room, "start": start, "end": end}


def series(start, end, every, times):
    return {**book(start, end), "do": "book_series", "every": every, "times": times}


def errors(answers):
    return [a.get("error") for a in answers]


set_quota = statement(
    "set_quota",
    "`set_quota` with `person` and `minutes` sets how many minutes that person can have booked in one week, replacing "
    "the quota before; the answer has no further fields. `minutes` is a whole number (a JSON integer, not `true` or "
    "`300.0`) of at least 0, with no upper limit, or `null` for no limit; anything else, also a missing `minutes`, is "
    "refused with `bad_value`. At the start no person has a limit, and each person has their own. Bookings that exist "
    "stay when a quota changes.",
)


@set_quota.case()
def refuses_bad_minutes_and_keeps_the_old_quota(run):
    bad = [-1, 1.5, 300.0, "300", True, False, [300]]
    commands = [quota(value) for value in bad] + [{"do": "set_quota", "person": "ann"}]
    answers = run([BLUE, quota(10), *commands, book(0, 11), book(0, 10)])
    assert errors(answers[2:]) == ["bad_value"] * len(commands) + ["over_quota", None]


@set_quota.case()
def replaces_and_lifts_the_quota_of_one_person(run):
    answers = run([BLUE, quota(0), book(0, 10, person="bob"), book(20, 30), quota(10), book(20, 30), quota(None), book(40, 1000)])
    assert errors(answers[2:]) == [None, "over_quota", None, None, None, None]


@set_quota.case()
def keeps_existing_bookings(run):
    answers = run([BLUE, book(0, 60), quota(0), {"do": "bookings", "room": "blue"}])
    assert answers[2] == OK
    assert [b["booking"] for b in answers[-1]["bookings"]] == [1]


kept = standing(
    "quota_kept",
    "No command creates or moves a booking so that afterwards its person has more minutes than their quota in the week "
    "of that booking; it is refused with `over_quota`, using the quota in force at that command. The week of a booking "
    "is its `start` divided by 10080, rounded down (week 0 is day 0 to 6, week 1 is day 7 to 13). The minutes of a "
    "person in a week are the sum of `end` - `start` over all their bookings of that week, in all rooms, cancelled ones "
    "not counted; exactly the quota is allowed. A moved booking counts only with its new time. So a `move` is also "
    "refused when the person is already over the quota in the target week, even if it shortens the booking. "
    "Design: `Schedule._check_place` makes the check for every new time of a booking.",
)


@kept.case("book", "set_quota")
def counts_all_rooms_of_one_week(run):
    start = [BLUE, RED, quota(100), book(0, 60), book(WEEK - 40, WEEK, "red")]
    answers = run(start + [book(100, 101), book(WEEK, WEEK + 100), book(WEEK + 200, WEEK + 201), book(100, 101, person="bob")])
    assert errors(answers[3:]) == [None, None, "over_quota", None, "over_quota", None]


@kept.case("cancel", "cancel_series")
def cancelled_bookings_do_not_count(run):
    answers = run([BLUE, quota(20), book(0, 20), {"do": "cancel", "booking": 1}, series(0, 10, 1, 2),
                   book(100, 101), {"do": "cancel_series", "series": 1}, book(100, 120)])
    assert errors(answers[2:]) == [None, None, None, "over_quota", None, None]


@kept.case("remove_room")
def bookings_of_a_removed_room_do_not_count(run):
    answers = run([BLUE, RED, quota(20), book(0, 20), {"do": "remove_room", "room": "blue"}, book(100, 120, "red"), book(200, 201, "red")])
    assert errors(answers[4:]) == [None, None, "over_quota"]


@kept.case("move")
def a_move_counts_only_the_new_time(run):
    start = [BLUE, RED, quota(100), book(0, 60), book(WEEK, WEEK + 60)]
    answers = run(start + [move(1, 0, 100, "red"), move(1, 0, 101), move(1, WEEK + 100, WEEK + 141), move(1, WEEK + 100, WEEK + 140)])
    assert answers[5:] == [OK, OVER, OVER, OK]


@kept.case("move")
def a_move_in_a_week_over_quota_is_refused_even_if_shorter(run):
    answers = run([BLUE, book(0, 60), book(100, 160), quota(50), move(1, 0, 10), move(1, 0, 60), move(1, WEEK, WEEK + 50)])
    assert answers[4:] == [OVER, OVER, OK]


@kept.case("book_series")
def a_series_counts_its_own_bookings_and_books_nothing_when_over(run):
    answers = run([BLUE, quota(25), series(0, 10, 1, 3), {"do": "bookings", "room": "blue"}, series(0, 10, 7, 3)])
    assert answers[2] == OVER
    assert answers[3]["bookings"] == []
    assert answers[4] == {"ok": True, "series": 1, "bookings": [1, 2, 3]}


@kept.case("block")
def bookings_cancelled_by_a_block_do_not_count(run):
    block = {"do": "block", "room": "blue", "start": 0, "end": 20}
    answers = run([BLUE, quota(20), book(0, 20), block, book(100, 120)])
    assert errors(answers[2:]) == [None, None, None]


kept.exempt_command("unblock", "it only books waiting requests, through `book`")
kept.exempt_command("add_room", "it gives no booking a time")
kept.exempt_command("set_hours", "it gives no booking a time")
kept.exempt_command("set_gap", "it gives no booking a time")
kept.exempt_command("bookings", "it only reads")
kept.exempt_command("rooms", "it only reads")
kept.exempt_command("free", "it only reads")
kept.exempt_command("messages", "it only reads")
kept.exempt_command("waiting", "it only reads")
kept.exempt_command("cancel_waiting", "it gives no booking a time")
