from kit import standing, statement
from shared import JOIN, JOINED

from shared import (ADD, BLOCK, BOOK, CANCEL, CANCEL_SERIES, FIND, GAP, HOURS, MOVE, OK, QUOTA, SERIES, SWAP, UNBLOCK, WAIT,
                    found, refused)

NOTHING = refused("nothing_free")
RED = {**ADD, "room": "red"}


def find(minutes=60, people=4, day=0):
    return {**FIND, "minutes": minutes, "people": people, "day": day}


finding = statement(
    "find",
    "`find` looks for the earliest time on the day `day` (see `day_and_week`) at which some room with at least `people` "
    "seats can be booked for `minutes` minutes (see `find_follows_booking_rules`). It answers with `room`, the name of "
    "that room, and `start`, counted in minutes from the beginning of day 0, as in `book`. When several rooms can be "
    "booked at that earliest time, it is the first of them in the order of lists of rooms (see `rooms_sorted`). "
    "`people` and `minutes` are both needed, JSON integers of at least 1 (true, 2.0 and \"2\" are not), with no upper "
    "limit, otherwise, also when a field is missing, `bad_value`. When there is no such time, also when there is no "
    "room at all or none with enough seats, it is `nothing_free`. Persons and their quotas do not matter; a `person` "
    "field is not read. `find` books nothing.",
)


@finding.case()
def the_earliest_time_wins_over_the_order_of_rooms(run):
    small = {**ADD, "room": "red", "seats": 4}
    early = {**BOOK, "room": "red", "start": 0, "end": 100}
    answers = run([ADD, small, FIND, early, FIND, {**BOOK, "start": 0, "end": 200}, FIND])
    assert [answers[2], answers[4], answers[6]] == [found(0), found(0), found(100, "red")]


@finding.case()
def rooms_at_the_same_time_go_by_seats_then_name(run):
    made = [("b", 8), ("a", 8), ("Z", 8), ("c", 9), ("d", 3)]
    answers = run([{**ADD, "room": name, "seats": n} for name, n in made] + [FIND, find(people=9), find(people=10)])
    assert answers[-3:] == [found(0, "c"), found(0, "c"), NOTHING]
    same = run([{**ADD, "room": name} for name in ("b", "a", "Z")] + [FIND])
    assert same[-1] == found(0, "Z")


@finding.case()
def the_time_must_be_long_enough_and_within_the_day(run):
    given = [ADD, HOURS, {**BOOK, "start": 540, "end": 600}]
    answers = run(given + [find(60), find(61), find(480), find(481), find(61, day=1)])[3:]
    assert answers == [found(480), found(600), found(600), NOTHING, found(1920)]


@finding.case()
def people_and_minutes_must_be_whole_numbers(run):
    wrong = [{field: n} for field in ("people", "minutes") for n in (0, -1, 1.5, 2.0, "2", None, True)]
    bare = [{k: v for k, v in FIND.items() if k != field} for field in ("people", "minutes")]
    given = [{**FIND, **w} for w in wrong] + bare
    assert run([ADD, *given])[1:] == [refused("bad_value")] * len(given)


@finding.case()
def large_values_find_nothing(run):
    assert run([ADD, find(1440), find(1441), find(people=10 ** 9)])[1:] == [found(0), NOTHING, NOTHING]


rules = standing(
    "find_follows_booking_rules",
    "All rules about when and where a booking is possible, also those added later, count for `find`, except rules about "
    "persons (such as quotas): a new booking of `people` people from the answered `start` for `minutes` minutes in the "
    "answered room is accepted, and no such booking is accepted in any room at an earlier time of that day, or at the "
    "same time in a room earlier in the order of rooms. So a command that adds or changes such a rule changes what "
    "`find` answers. Waiting requests block no time. In the program `find` goes by the free stretches of the store "
    "and by the seats of the rooms.",
)


@rules.case("find", "book")
def the_found_place_can_be_booked_and_no_earlier_one(run):
    made = [ADD, HOURS, GAP, {**BOOK, "start": 500, "end": 600}]
    assert run(made + [find(45)])[-1] == found(615)
    place = {**BOOK, "start": 615, "end": 660}
    assert run(made + [place])[-1]["ok"]
    assert not run(made + [{**place, "start": 614, "end": 659}])[-1]["ok"]


@rules.case("add_room")
def a_new_room_is_searched(run):
    assert run([find(), ADD, find()]) == [NOTHING, OK, found(0)]


@rules.case("set_hours", "set_gap")
def hours_and_gap_count(run):
    answers = run([ADD, {**BOOK, "start": 0, "end": 480}, FIND, GAP, FIND, {**HOURS, "open": 600}, FIND])
    assert [answers[2], answers[4], answers[6]] == [found(480), found(495), found(600)]


@rules.case("set_quota")
def quotas_do_not_count(run):
    assert run([ADD, {**QUOTA, "minutes": 0}, {**FIND, "person": "ann"}])[-1] == found(0)


@rules.case("block", "unblock")
def blocks_count_until_they_end(run):
    answers = run([ADD, {**BLOCK, "start": 0}, FIND, UNBLOCK, FIND])
    assert [answers[2], answers[4]] == [found(720), found(0)]


@rules.case("move", "cancel")
def moved_and_cancelled_bookings_count_where_they_are(run):
    early = {**BOOK, "start": 0, "end": 60}
    answers = run([ADD, early, FIND, {**MOVE, "start": 30, "end": 90}, FIND, CANCEL, FIND])
    assert [answers[2], answers[4], answers[6]] == [found(60), found(90), found(0)]


@rules.case("book_series", "cancel_series")
def series_count_on_their_days(run):
    early = {**SERIES, "start": 0, "end": 60}
    answers = run([ADD, early, find(day=7), CANCEL_SERIES, find(day=7)])
    assert [answers[2], answers[4]] == [found(10140), found(10080)]


@rules.case("swap")
def a_swap_leaves_the_same_places_taken(run):
    early = {**BOOK, "start": 0, "end": 60}
    long = {**BOOK, "room": "red", "start": 0, "end": 200}
    answers = run([ADD, RED, early, long, FIND, SWAP, FIND])
    assert answers[5]["ok"] and answers[4] == answers[6] == found(60)


@rules.case("remove_room")
def a_removed_room_is_not_found(run):
    gone = {"do": "remove_room", "room": "blue"}
    assert run([ADD, RED, FIND, gone, FIND])[2::2] == [found(0), found(0, "red")]


@rules.case("cancel_waiting", "waiting")
def waiting_requests_block_no_time(run):
    given = [ADD, {**BOOK, "start": 0, "end": 60}, {**WAIT, "start": 0, "end": 120}, FIND, {"do": "waiting", "room": "blue"},
             {"do": "cancel_waiting", "waiting": 1}, FIND]
    answers = run(given)
    assert answers[3] == answers[6] == found(60)


for command in ("bookings", "rooms", "free", "messages", "blocks"):
    rules.exempt_command(command, "it only reads and changes no rule and no booking")


@rules.case("join")
def a_joined_room_is_searched_and_keeps_to_its_parts(run):
    large = {**FIND, "people": 10}
    early = {**BOOK, "start": 0, "end": 100}
    assert run([ADD, RED, large, early, JOIN, large])[2::3] == [NOTHING, found(100, "hall")]


@rules.case("now", "find")
def find_begins_at_now(run):
    assert run([ADD, {"do": "now", "time": 30}, FIND])[-1] == found(30)


rules.exempt_command("confirm", "it changes no rule about where a booking is possible and no booking's time")
rules.exempt_command("set_confirm", "it changes no rule about where a booking is possible and no booking's time")


rules.exempt_command("usage", "it only reads and changes no rule and no booking")


rules.exempt_command("rename_person", "it changes only whose bookings are whose, and rules about persons do not count")


rules.exempt_command("plan", "it only reads and changes no rule and no booking")
