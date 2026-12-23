from kit import standing, statement

from shared import SWAP
from shared import ADD, BOOK, CANCEL, LIST, MOVE, QUOTA, SERIES, booked, made, refused

WEEK = 7 * 1440


def limit(minutes, person="ann"):
    return {**QUOTA, "person": person, "minutes": minutes}


def at(start, minutes=60, **fields):
    return {**BOOK, "start": start, "end": start + minutes, **fields}


setting = statement(
    "set_quota",
    "`set_quota` limits how many minutes the person `person` can have booked in one week (see `bookings_keep_to_quotas`) to "
    "`minutes`: a JSON integer of at least 0 (true, 300.0 and \"300\" are not), with no upper limit, or null for no limit; "
    "otherwise, also when the field is missing, `bad_value`, and the quota stays. Every person has no limit at the start. "
    "Persons are the same when their `person` is equal (for strings exactly, upper and lower case differ, blanks count); a "
    "missing `person` is taken as null. The person need not have any booking, and a quota below what is booked is accepted.",
)


@setting.case()
def wrong_quotas_are_refused_and_change_nothing(run):
    wrong = [limit(n) for n in (-1, 1.5, 300.0, "300", True)] + [{"do": "set_quota", "person": "ann"}]
    answers = run([limit(7), *wrong, limit(None)])
    assert answers[1:] == [refused("bad_value")] * len(wrong) + [{"ok": True, "before": 7}]


@setting.case()
def every_person_has_their_own_quota(run):
    others = [at(700, person=p) for p in ("Ann", " ann ", "bob")]
    answers = run([ADD, limit(0), BOOK, *[{**b, "start": 700 + 60 * i, "end": 760 + 60 * i} for i, b in enumerate(others)]])
    assert answers[2] == refused("over_quota") and [a["ok"] for a in answers[3:]] == [True] * 3


@setting.case()
def a_missing_person_is_null(run):
    answers = run([{"do": "set_quota", "minutes": 5}, limit(None, person=None)])
    assert answers[1] == {"ok": True, "before": 5}


@setting.case()
def large_quotas_are_accepted_and_null_lifts_the_limit(run):
    answers = run([ADD, limit(10 ** 9), BOOK, limit(0), at(700), limit(None), at(700)])
    assert answers[2] == booked(1) and answers[4] == refused("over_quota") and answers[6] == booked(2, 120)


quotas = standing(
    "bookings_keep_to_quotas",
    "No command creates a booking, or moves one, so that its person would then have more minutes booked than their quota "
    "(see `set_quota`) in the week of that booking; it is refused with `over_quota`. Exactly the quota is allowed. Week 0 is "
    "day 0 to 6, week 1 is day 7 to 13, and so on: the week of a booking is start // 10080. The minutes of a week are the "
    "sum of `end - start` over all bookings of the person that start in it, in all rooms, the new or moved one counted with "
    "its new time and only once; `people` does not multiply them, cancelled bookings and other weeks do not count. Bookings "
    "that exist already stay when a quota changes; while a week is over the quota, a move to a time in that week is refused "
    "also when it makes the booking shorter or leaves it as it is.",
)


@quotas.case("book", "set_quota")
def book_counts_all_rooms_of_one_week(run):
    red = {**ADD, "room": "red"}
    given = [ADD, red, limit(120), at(WEEK - 1440, people=4), at(0, room="red"), at(700, 1), at(WEEK, 120), at(700, 1)]
    answers = run(given + [CANCEL, at(700)])[3:]
    over = refused("over_quota")
    assert answers[:5] == [booked(1), booked(2, 120), over, booked(3, 240), over]
    assert answers[-1] == booked(4, 240)


@quotas.case("move")
def move_counts_the_new_time_once_in_its_week(run):
    given = [ADD, BOOK, at(WEEK, 100), limit(120), {**MOVE, "start": 0, "end": 120}, {**MOVE, "start": 0, "end": 121},
             {**MOVE, "start": WEEK + 200, "end": WEEK + 221}, {**MOVE, "start": WEEK + 200, "end": WEEK + 220}]
    answers = run(given)[4:]
    over = refused("over_quota")
    assert answers == [{"ok": True, "minutes": 220}, over, over, {"ok": True, "minutes": 120}]


@quotas.case("set_quota", "move")
def bookings_stay_when_the_quota_drops(run):
    shorter = {**MOVE, "start": 540, "end": 570}
    away = {**MOVE, "start": WEEK, "end": WEEK + 30}
    answers = run([ADD, BOOK, LIST, limit(10), LIST, shorter, {**shorter, "end": 600}, away, limit(30), away])
    assert answers[2] == answers[4]
    assert answers[5:8] == [refused("over_quota")] * 3
    assert answers[9] == {"ok": True, "minutes": 30}


@quotas.case("book_series")
def every_booking_of_a_series_keeps_to_the_quota(run):
    daily = {**SERIES, "every": 1}
    answers = run([ADD, limit(120), daily, LIST, SERIES])
    assert answers[2] == refused("over_quota") and answers[3]["bookings"] == []
    assert answers[4] == made(1, [1, 2, 3], 180)


for command in ("add_room", "cancel", "cancel_series", "bookings", "rooms", "set_hours", "set_gap", "free", "messages", "waiting", "cancel_waiting"):
    quotas.exempt_command(command, "it creates and moves no booking")
for command in ("block", "unblock", "blocks"):
    quotas.exempt_command(command, "it creates and moves no booking")
quotas.exempt_command("remove_room", "it creates and moves no booking")


@quotas.case("swap")
def swap_counts_both_new_places_in_their_weeks(run):
    bob = at(WEEK, 120, person="bob")
    ann = at(WEEK + 200, 30)
    answers = run([ADD, BOOK, bob, ann, limit(149), SWAP, limit(150), SWAP])
    assert answers[5] == refused("over_quota") and answers[7] == {"ok": True, "minutes": 210}


@quotas.case("swap")
def a_swap_of_one_person_counts_each_time_once(run):
    given = [ADD, BOOK, at(700, 30), limit(90), SWAP, limit(89), SWAP]
    answers = run(given)
    assert answers[4] == {"ok": True, "minutes": 90} and answers[6] == refused("over_quota")
quotas.exempt_command("find", "it creates and moves no booking")
quotas.exempt_command("join", "it creates and moves no booking")
quotas.exempt_command("now", "it creates and moves no booking")


quotas.exempt_command("confirm", "it creates and moves no booking")
quotas.exempt_command("set_confirm", "it creates and moves no booking")


quotas.exempt_command("usage", "it creates and moves no booking")


quotas.exempt_command("rename_person", "it creates and moves no booking; two persons who become one can be over the quota with what exists")


quotas.exempt_command("plan", "it creates and moves no booking")
