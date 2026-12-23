from kit import statement

from shared import ADD, BOOK, CONFIRM, PLAN, planned

day_plan = statement(
    "day_plan",
    "`plan` answers with `bookings`, all bookings of the day `day` (see `day_and_week`) in all rooms, also those that "
    "have started: those whose `start` is at least day * 1440 and less than (day + 1) * 1440. Each is "
    "`{\"booking\", \"room\", \"start\", \"end\", \"person\", \"people\", \"confirmed\"}`, where `room` is the room that was "
    "booked and `confirmed` is true or false: whether it is confirmed now (see `confirm` and "
    "`new_place_or_time_needs_confirming_again`). They are sorted by `start`, and those with the same `start` in the order "
    "of their rooms in lists of rooms (see `rooms_sorted`). Waiting requests and blocks are not listed. A day without "
    "bookings has an empty list.",
)


@day_plan.case()
def lists_all_rooms_of_one_day_by_start(run):
    red = {**ADD, "room": "red"}
    early = {**BOOK, "room": "red", "start": 0, "end": 60, "person": "bob", "people": 3}
    other_days = [{**BOOK, "start": 1440, "end": 1500}, {**BOOK, "start": 2880, "end": 2940}]
    answers = run([ADD, red, BOOK, early, *other_days, CONFIRM, PLAN, {**PLAN, "day": 1}, {**PLAN, "day": 3}])
    assert answers[-3] == {"ok": True, "bookings": [
        planned(2, "red", 0, 60, "bob", 3), planned(1, confirmed=True)]}
    assert answers[-2] == {"ok": True, "bookings": [planned(3, start=1440, end=1500)]}
    assert answers[-1] == {"ok": True, "bookings": []}


@day_plan.case()
def the_first_and_last_minute_belong_to_the_day(run):
    spans = [(1439, 1440), (1440, 1441), (2879, 2880), (2880, 2881)]
    answers = run([ADD] + [{**BOOK, "start": s, "end": e} for s, e in spans] + [{**PLAN, "day": 1}])
    assert [b["booking"] for b in answers[-1]["bookings"]] == [2, 3]


@day_plan.case()
def waiting_requests_and_blocks_are_not_listed(run):
    block = {"do": "block", "room": "blue", "start": 700, "end": 800}
    answers = run([ADD, BOOK, {**BOOK, "wait": True}, block, PLAN])
    assert answers[-1] == {"ok": True, "bookings": [planned(1)]}
