from kit import statement

ADD = {"do": "add_room", "room": "blue", "seats": 8}


def room(name, seats):
    return {"do": "add_room", "room": name, "seats": seats}


def book(start, end, room="blue"):
    return {"do": "book", "room": room, "start": start, "end": end, "person": "ann"}


def find(minutes=60, people=4, **more):
    return {"do": "find", "people": people, "minutes": minutes, **more}


def found(start, room="blue"):
    return {"ok": True, "room": room, "start": start}


NOTHING = {"ok": False, "error": "nothing_free"}

finding = statement("find", (
    "`find` with `people`, `minutes` and optionally `day` (see `day_and_week`) only reads and looks for the earliest `start` "
    "on that day at which some room with at least `people` seats can be booked from `start` up to `start` + `minutes`: the "
    "whole time lies in one stretch that `free` lists for that room and day, so every rule of time counts, also rules added "
    "later (see `free_follows_the_rules_of_time`). It answers with `room` and `start`, `start` counted from the beginning of "
    "day 0. When several rooms can be booked at that earliest time, `room` is the first of them in the order of lists of "
    "rooms (see `room_lists_by_seats`). Persons and their quotas do not matter: a `person` given is ignored. `people` and "
    "`minutes` must both be there and be whole numbers (JSON integers) of at least 1, otherwise `bad_value`; neither has an "
    "upper limit. When there is no such time, also when there are no rooms or none has enough seats, it is refused with "
    "`nothing_free`."))


@finding.case()
def the_earliest_start_wins_over_the_order_of_rooms(run):
    got = run([room("small", 4), room("big", 9), book(0, 100, "small"), book(0, 50, "big"), find()])
    assert got[-1] == found(50, "big")


@finding.case()
def at_the_same_time_the_first_room_of_the_list_wins(run):
    got = run([room("a", 4), room("c", 9), room("b", 9), room("Z", 3), find(people=1), book(0, 1440, "b"), find(people=1),
               book(0, 1440, "c"), find(people=1)])
    assert [got[i] for i in (4, 6, 8)] == [found(0, "b"), found(0, "c"), found(0, "a")]


@finding.case()
def the_whole_time_must_fit_and_may_fill_a_stretch_exactly(run):
    got = run([ADD, book(30, 40), book(100, 1440), find(30), find(31), find(60), find(61)])
    assert got[-4:] == [found(0), found(40), found(40), NOTHING]


@finding.case()
def hours_gaps_and_blocks_count(run):
    hours = {"do": "set_hours", "open": 480, "close": 1080}
    gap = {"do": "set_gap", "room": "blue", "minutes": 15}
    block = {"do": "block", "room": "blue", "start": 600, "end": 700}
    got = run([ADD, hours, gap, book(480, 500), block, find(70), find(71), find(365), find(366)])
    assert got[-4:] == [found(515), found(715), found(715), NOTHING]


@finding.case()
def only_the_day_asked_about_is_searched(run):
    got = run([ADD, book(0, 1440), find(), find(day=1), find(1440, day=2), find(1441, day=2)])
    assert got[-4:] == [NOTHING, found(1440), found(2880), NOTHING]


@finding.case()
def without_a_large_enough_room_nothing_is_free(run):
    got = run([find(), ADD, find(people=9), find(people=8)])
    assert [got[0], got[2], got[3]] == [NOTHING, NOTHING, found(0)]


@finding.case()
def persons_and_quotas_do_not_matter(run):
    quota = {"do": "set_quota", "person": "ann", "minutes": 0}
    assert run([ADD, quota, find(person="ann")])[-1] == found(0)


@finding.case()
def people_and_minutes_must_be_whole_numbers_of_at_least_one(run):
    values = (0, -1, 1.5, 4.0, "4", None, True)
    bad = [{**find(), field: value} for field in ("people", "minutes") for value in values]
    bad += [{k: v for k, v in find().items() if k != field} for field in ("people", "minutes")]
    assert run([ADD, *bad])[1:] == [{"ok": False, "error": "bad_value"}] * len(bad)
