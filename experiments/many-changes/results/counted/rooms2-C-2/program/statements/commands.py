"""What the single commands do."""

from kit import statement

ADD = {"do": "add_room", "room": "blue", "seats": 8}
BOOK = {"do": "book", "room": "blue", "start": 540, "end": 600, "person": "ann"}
LIST = {"do": "bookings", "room": "blue"}
OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


protocol = statement(
    "protocol",
    "`python3 main.py` reads one JSON object per line from standard input and writes one JSON object per line to "
    "standard output, the answer to that command, before it reads the next line. The field `do` names the command. "
    "Everything is kept in memory only, so each start is empty. Only the Python standard library is used. "
    "A command may be assumed to have every field it needs, names to be text, those of persons not empty, and "
    "JSON `true` never to be given for a number.")


@protocol.case()
def one_answer_per_command_in_order(run):
    assert run([ADD, ADD, LIST]) == [OK, refused("exists"), {"ok": True, "bookings": []}]


@protocol.case()
def each_start_is_empty(run):
    assert run([ADD]) == [OK]
    assert run([LIST]) == [refused("unknown_room")]


add_room = statement(
    "add-room", "`add_room` with `room` and `seats` adds a room of that name with that many seats and answers with no further "
    "field. Names that differ, also only in case, are different rooms.")


@add_room.case()
def adds_rooms(run):
    assert run([ADD, {"do": "add_room", "room": "Blue", "seats": 8}]) == [OK, OK]


book = statement(
    "book", "`book` with `room`, `start`, `end`, `person` and optionally `people` (see `people`) books the room from `start` up to, not including, `end` for "
    "the person and answers with `booking`, its number, and `minutes` (see `booked-minutes`). Numbers count 1, 2, 3, ... over all rooms together; a refused "
    "command uses up no number, and the number of a cancelled booking is not given again. With `\"wait\": true` a "
    "booking that is taken becomes a waiting request instead (see `waiting-request`).")


@book.case()
def numbers_count_over_all_rooms(run):
    answers = run([ADD, {"do": "add_room", "room": "red", "seats": 8}, BOOK, BOOK, {**BOOK, "room": "red"},
                   {"do": "cancel", "booking": 2}, BOOK | {"start": 700, "end": 800}])
    assert answers[2] == {"ok": True, "booking": 1, "minutes": 60}
    assert answers[3] == refused("taken")
    assert answers[4] == {"ok": True, "booking": 2, "minutes": 120}
    assert answers[6] == {"ok": True, "booking": 3, "minutes": 160}


cancel = statement(
    "cancel", "`cancel` with `booking`, a number, cancels that booking and answers with no further field (one that started before now is "
    "refused with `past`, see `started-bookings-stay`). The booking "
    "is then in no list, its time is free again, and it counts as not existing.")


@cancel.case()
def cancelled_booking_is_gone(run):
    stop = {"do": "cancel", "booking": 1}
    assert run([ADD, BOOK, stop, LIST, stop, BOOK])[2:] == [
        OK, {"ok": True, "bookings": []}, refused("unknown_booking"), {"ok": True, "booking": 2, "minutes": 60}]


bookings = statement(
    "bookings", "`bookings` with `room` answers with `bookings`, the list of the bookings of that room, each exactly "
    "`{\"booking\": number, \"start\": ..., \"end\": ..., \"person\": ..., \"people\": ...}`, sorted by `start`, lowest first. This is "
    "the order its requirement names, so it does not begin with the highest number.")


@bookings.case()
def lists_one_room_by_start(run):
    answers = run([ADD, {"do": "add_room", "room": "red", "seats": 8}, BOOK, BOOK | {"start": 0, "end": 60, "person": "bob"},
                   BOOK | {"room": "red"}, LIST])
    assert answers[-1] == {"ok": True, "bookings": [
        {"booking": 2, "start": 0, "end": 60, "person": "bob", "people": 1},
        {"booking": 1, "start": 540, "end": 600, "person": "ann", "people": 1}]}


people = statement(
    "people", "`book` can carry `people`, the number of persons the booking is for, a whole number of at least 1, "
    "otherwise `bad_value` (also for null, text or 2.0). Without the field it is 1. It is kept with the booking.")


@people.case()
def people_is_kept_and_is_one_without_the_field(run):
    answers = run([ADD, BOOK | {"people": 3}, BOOK | {"start": 600, "end": 660}, LIST])
    assert [b["people"] for b in answers[-1]["bookings"]] == [3, 1]


@people.case()
def bad_numbers_of_people_are_refused(run):
    bad = [0, -1, 1.5, 2.0, "2", None]
    answers = run([ADD] + [BOOK | {"people": value} for value in bad] + [LIST])
    assert answers[1:-1] == [refused("bad_value")] * len(bad)
    assert answers[-1] == {"ok": True, "bookings": []}


room_list = statement(
    "rooms", "`rooms` answers with `rooms`, the list of all rooms, each exactly "
    "`{\"room\": name, \"seats\": number}`, in the order of `room-list-order`; with no rooms it is empty.")


@room_list.case()
def lists_all_rooms_with_their_seats(run):
    assert run([{"do": "rooms"}, ADD, {"do": "rooms"}]) == [
        {"ok": True, "rooms": []}, OK, {"ok": True, "rooms": [{"room": "blue", "seats": 8}]}]


set_hours = statement(
    "set-hours", "`set_hours` with `open` and `close` sets the opening hours of every day, in minutes from the "
    "beginning of the day (see `opening-hours`). Both are whole numbers (JSON integers), `open` at least 0, `close` "
    "greater than `open` and at most 1440, otherwise `bad_value`. At the start they are 0 and 1440. It answers "
    "`{\"ok\": true, \"before\": {\"open\": ..., \"close\": ...}}` with the hours valid until then (see `set-answers-before`).")


def hours(opening, closing):
    return {"do": "set_hours", "open": opening, "close": closing}


@set_hours.case()
def answers_the_hours_until_then(run):
    assert run([hours(480, 1080), hours(0, 1), hours(1439, 1440), hours(0, 1440)]) == [
        {"ok": True, "before": {"open": before[0], "close": before[1]}}
        for before in ((0, 1440), (480, 1080), (0, 1), (1439, 1440))]


@set_hours.case()
def bad_hours_are_refused_and_change_nothing(run):
    bad = [(-1, 600), (600, 600), (600, 500), (0, 1441), (480.0, 1080), (480, 1080.5), ("480", 1080), (480, None)]
    answers = run([hours(*pair) for pair in bad] + [hours(480, 1080)])
    assert answers[:-1] == [refused("bad_value")] * len(bad)
    assert answers[-1] == {"ok": True, "before": {"open": 0, "close": 1440}}


move = statement(
    "move", "`move` with `booking`, a number, `room`, `start` and `end` gives that booking this room and this time. It "
    "keeps its number, person and people, and no new number is used up. All rules for the place and time of a new "
    "booking hold for the new ones (`times`, `unknown-room`, `people-fit-seats` with the people of the booking, "
    "`opening-hours`, `blocked-time`, `nothing-in-the-past`, `quota`, `no-overlap`, `room-gap`, `error-order`), except that the booking's own old place and time is no obstacle. "
    "A booking that started before now cannot be moved (`past`, see `started-bookings-stay`). "
    "It answers `{\"ok\": true, \"minutes\": ...}` (see `booked-minutes`).")


def moved(room, start, end, booking=1):
    return {"do": "move", "booking": booking, "room": room, "start": start, "end": end}


@move.case()
def moved_booking_keeps_number_person_and_people(run):
    answers = run([ADD, ADD | {"room": "red"}, BOOK | {"people": 3}, moved("red", 600, 660), LIST,
                   LIST | {"room": "red"}, BOOK])
    assert answers[3] == {"ok": True, "minutes": 60}
    assert answers[4] == {"ok": True, "bookings": []}
    assert answers[5]["bookings"] == [{"booking": 1, "start": 600, "end": 660, "person": "ann", "people": 3}]
    assert answers[6]["booking"] == 2


@move.case()
def own_old_time_is_no_obstacle(run):
    answers = run([ADD, BOOK, moved("blue", 540, 600), moved("blue", 570, 630), LIST])
    assert answers[2:4] == [{"ok": True, "minutes": 60}] * 2
    assert [(b["start"], b["end"]) for b in answers[4]["bookings"]] == [(570, 630)]


set_gap = statement(
    "set-gap", "`set_gap` with `room` and `minutes` sets the gap of that room, the minutes asked for between its bookings "
    "and between them and blocks, for cleaning (see `room-gap`, `blocked-time`). `minutes` is a whole number "
    "(JSON integer) of at least 0, otherwise `bad_value` (also for null, text or 15.0); a room that does not "
    "exist is `unknown_room`, and `bad_value` comes first. Every room, however it was made, starts with gap 0. "
    "Each room has its own gap. It answers `{\"ok\": true, \"before\": number}` with the gap valid until then. "
    "It changes no booking: it is accepted also when existing bookings are closer than the new gap to each other "
    "or to a block, and they stay.")


def gap(minutes, room="blue"):
    return {"do": "set_gap", "room": room, "minutes": minutes}


@set_gap.case()
def answers_the_gap_until_then_for_each_room(run):
    answers = run([ADD, ADD | {"room": "red"}, gap(15), gap(30), gap(5, "red"), gap(0), gap(0)])
    assert [a["before"] for a in answers[2:]] == [0, 15, 0, 30, 0]


@set_gap.case()
def bad_minutes_are_refused_and_change_nothing(run):
    bad = [-1, 1.5, 15.0, "15", None]
    answers = run([ADD, gap(10)] + [gap(value) for value in bad] + [gap(-1, "red"), gap(1, "red"), gap(0)])
    assert answers[2:-2] == [refused("bad_value")] * 6
    assert answers[-2:] == [refused("unknown_room"), {"ok": True, "before": 10}]


free_times = statement(
    "free", "`free` with `room` and optionally `day` (see `day-and-week`) answers with `free`, the list of the "
    "longest possible stretches of time of that day in which any booking of the room would be accepted (see "
    "`free-follows-the-booking-rules`), each exactly `{\"start\": ..., \"end\": ...}`, earliest first. Times are "
    "counted from the beginning of day 0, as in `book`, not from the beginning of the day asked for; `end` is the first "
    "minute after the stretch. Stretches neither overlap nor touch and are at least one minute long; with none, the "
    "list is empty. This is the order its requirement names. It changes nothing.")


def free(day=0, room="blue"):
    return {"do": "free", "room": room, "day": day}


def stretches(*pairs):
    return {"ok": True, "free": [{"start": start, "end": end} for start, end in pairs]}


@free_times.case()
def an_empty_room_is_free_all_day(run):
    assert run([ADD, free(), free(2)])[1:] == [stretches((0, 1440)), stretches((2880, 4320))]


@free_times.case()
def bookings_cut_the_day_into_stretches_earliest_first(run):
    later = BOOK | {"start": 700, "end": 800}
    touching = BOOK | {"start": 600, "end": 630}
    answers = run([ADD, ADD | {"room": "red"}, later, BOOK, touching, BOOK | {"room": "red", "start": 0, "end": 100},
                   free()])
    assert answers[-1] == stretches((0, 540), (630, 700), (800, 1440))


@free_times.case()
def a_fully_booked_day_has_no_stretch(run):
    assert run([ADD, BOOK | {"start": 0, "end": 1440}, free()])[-1] == stretches()


messages = statement(
    "messages", "`messages` with `person` answers with `messages`, the list of the messages sent to that person, oldest "
    "first, each exactly `{\"kind\": ..., \"booking\": number, \"room\": ..., \"start\": ..., \"end\": ...}` (see "
    "`message-per-change`). Person names are compared exactly. A person nobody heard of has an empty list. It changes "
    "nothing: reading removes no message. This is the order its requirement names.")


def inbox(person="ann"):
    return {"do": "messages", "person": person}


def message(kind, booking=1, room="blue", start=540, end=600):
    return {"kind": kind, "booking": booking, "room": room, "start": start, "end": end}


@messages.case()
def each_person_has_their_own_list_oldest_first(run):
    bob = BOOK | {"person": "bob", "start": 700, "end": 800}
    answers = run([ADD, BOOK, bob, BOOK | {"start": 0, "end": 60}, inbox(), inbox("bob"), inbox(), inbox("Ann"),
                   inbox("ann "), inbox("eve")])
    assert answers[4] == {"ok": True, "messages": [message("booked"), message("booked", 3, start=0, end=60)]}
    assert answers[5] == {"ok": True, "messages": [message("booked", 2, start=700, end=800)]}
    assert answers[6] == answers[4]
    assert answers[7:] == [{"ok": True, "messages": []}] * 3


book_series = statement(
    "book-series", "`book_series` with `room`, `start`, `end`, `person`, optionally `people` (as in `book`, see "
    "`people`), `every` and `times` books `times` bookings: number k = 0, 1, ..., `times` - 1 runs from `start` + k * "
    "`every` * 1440 to `end` + k * `every` * 1440 (`every` is in days). `every` and `times` are whole numbers (JSON "
    "integers) of at least 1, otherwise `bad_value`. The bookings are made in the order of time, and each must meet "
    "all rules of `book`, given the bookings that exist and the ones of the series before it (so a gap longer than "
    "the time between them refuses the series). When one is refused, the whole command is refused with the error of "
    "the first one refused, nothing is booked, nobody is told and no booking or series number is used up. It answers "
    "`{\"ok\": true, \"series\": number, \"bookings\": [...], \"minutes\": ...}`: series numbers count 1, 2, 3, "
    "...; `bookings` lists the booking numbers in the order of time, which is the order its requirement names; they "
    "are taken from the same count as those of `book`; `minutes` is that of `booked-minutes`. Each of these is an "
    "ordinary booking, which `move` and `cancel` can change; moved, it still belongs to its series.")


def series(times=3, every=7, **change):
    return BOOK | {"do": "book_series", "every": every, "times": times} | change


@book_series.case()
def books_the_same_time_every_so_many_days(run):
    answers = run([ADD, BOOK | {"start": 0, "end": 10}, series(people=2), series(times=1, every=1, start=700, end=800),
                   LIST])
    assert answers[2] == {"ok": True, "series": 1, "bookings": [2, 3, 4], "minutes": 190}
    assert answers[3] == {"ok": True, "series": 2, "bookings": [5], "minutes": 290}
    assert [(b["booking"], b["start"], b["end"], b["people"]) for b in answers[4]["bookings"]] == [
        (1, 0, 10, 1), (2, 540, 600, 2), (5, 700, 800, 1), (3, 10620, 10680, 2), (4, 20700, 20760, 2)]


@book_series.case()
def one_refused_booking_refuses_all(run):
    later = BOOK | {"start": 2 * 1440 + 540, "end": 2 * 1440 + 600, "person": "bob"}
    answers = run([ADD, later, series(every=1), LIST, {"do": "messages", "person": "ann"}, series(times=2, every=1)])
    assert answers[2] == refused("taken")
    assert [b["booking"] for b in answers[3]["bookings"]] == [1]
    assert answers[4] == {"ok": True, "messages": []}
    assert answers[5] == {"ok": True, "series": 1, "bookings": [2, 3], "minutes": 120}


@book_series.case()
def the_bookings_of_the_series_keep_the_gap_among_themselves(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 1381}
    answers = run([ADD, gap, series(every=1), series(times=1), LIST])
    assert answers[2] == refused("taken")
    assert answers[3]["bookings"] == [1]
    assert len(answers[4]["bookings"]) == 1


@book_series.case()
def bad_every_and_times_are_refused(run):
    bad = [0, -1, 1.5, 2.0, "2", None]
    answers = run([ADD] + [series(every=v) for v in bad] + [series(times=v) for v in bad] + [LIST])
    assert answers[1:-1] == [refused("bad_value")] * 12
    assert answers[-1] == {"ok": True, "bookings": []}


cancel_series = statement(
    "cancel-series", "`cancel_series` with `series`, a number, cancels all bookings of that series that still exist "
    "and have not started before now (see `started-bookings-stay`), also moved ones, and answers with `cancelled`, how many there were. Other bookings stay. A series that does not "
    "exist or has no booking left is refused with `unknown_series` (see `unknown-series`).")


def stop(number=1):
    return {"do": "cancel_series", "series": number}


@cancel_series.case()
def cancels_what_is_left_of_the_series(run):
    moved_one = {"do": "move", "booking": 2, "room": "blue", "start": 0, "end": 60}
    answers = run([ADD, series(), BOOK | {"start": 700, "end": 800}, series(times=1, start=900, end=960), moved_one,
                   {"do": "cancel", "booking": 1}, stop(), LIST])
    assert answers[6] == {"ok": True, "cancelled": 2}
    assert [b["booking"] for b in answers[7]["bookings"]] == [4, 5]


set_quota = statement(
    "set-quota", "`set_quota` with `person` and `minutes` sets how many minutes that person can have booked in one week "
    "(see `quota`). `minutes` is a whole number (JSON integer) of at least 0, or `null` for no limit; otherwise "
    "`bad_value` (also for text or 300.0). At the start every person has no limit. Each person has their own quota; "
    "names are compared exactly, and a person without any booking can be given one. It answers "
    "`{\"ok\": true, \"before\": ...}` with the quota valid until then, a number or `null`. It changes no booking: it "
    "is accepted also when the person already has more minutes than that, and those bookings stay.")


def quota(minutes, person="ann"):
    return {"do": "set_quota", "person": person, "minutes": minutes}


@set_quota.case()
def answers_the_quota_until_then_for_each_person(run):
    answers = run([quota(300), quota(0), quota(60, "bob"), quota(None), quota(5, "Ann"), quota(10)])
    assert answers == [{"ok": True, "before": before} for before in (None, 300, None, 0, None, None)]


@set_quota.case()
def bad_quotas_are_refused_and_change_nothing(run):
    bad = [-1, 1.5, 300.0, "300"]
    answers = run([quota(100)] + [quota(value) for value in bad] + [quota(None)])
    assert answers[1:-1] == [refused("bad_value")] * len(bad)
    assert answers[-1] == {"ok": True, "before": 100}


@set_quota.case()
def existing_bookings_stay_when_the_quota_shrinks(run):
    answers = run([ADD, BOOK, LIST, quota(0), LIST])
    assert answers[3] == {"ok": True, "before": None}
    assert answers[4] == answers[2]


waiting_request = statement(
    "waiting-request", "`book` can carry `\"wait\": true`. When such a booking would be refused with `taken` (so every "
    "other rule is met), it is instead accepted as a waiting request and answers exactly `{\"ok\": true, "
    "\"waiting\": number}`. Waiting request numbers count 1, 2, 3, ... over all rooms, apart from booking numbers; "
    "refused commands use up none and none is given again. Every other error refuses it as without `wait`. A booking "
    "that is not taken is made as usual. Only JSON `true` asks for waiting; any other value, or none, does not. A "
    "waiting request is no booking: it takes no time, counts for no quota or `minutes`, uses up no booking number and "
    "sends no message. `book_series` and `move` do not wait.")

WAIT = BOOK | {"wait": True}


@waiting_request.case()
def a_taken_booking_waits_and_takes_no_number(run):
    answers = run([ADD, ADD | {"room": "red"}, WAIT, WAIT, WAIT | {"room": "red"}, WAIT | {"room": "red"},
                   BOOK | {"start": 700, "end": 800}, inbox()])
    assert answers[2] == {"ok": True, "booking": 1, "minutes": 60}
    assert answers[3] == {"ok": True, "waiting": 1}
    assert answers[5] == {"ok": True, "waiting": 2}
    assert answers[6] == {"ok": True, "booking": 3, "minutes": 220}
    assert [m["booking"] for m in answers[7]["messages"]] == [1, 2, 3]


@waiting_request.case()
def other_errors_still_refuse(run):
    quota = {"do": "set_quota", "person": "ann", "minutes": 60}
    answers = run([ADD, BOOK, WAIT | {"people": 9}, WAIT | {"end": 540}, WAIT | {"room": "red"}, quota, WAIT,
                   quota | {"minutes": None}, WAIT])
    assert [answers[i] for i in (2, 3, 4, 6)] == [
        refused(code) for code in ("too_small", "bad_value", "unknown_room", "over_quota")]
    assert answers[8] == {"ok": True, "waiting": 1}


@waiting_request.case()
def only_true_asks_for_waiting(run):
    others = [False, None, 1, "true"]
    series = WAIT | {"do": "book_series", "every": 1, "times": 1}
    answers = run([ADD, BOOK] + [BOOK | {"wait": value} for value in others] + [series])
    assert answers[2:] == [refused("taken")] * 5


waiting_list = statement(
    "waiting", "`waiting` with `room` answers with `waiting`, the list of the waiting requests of that room that have "
    "not ended, each exactly `{\"waiting\": number, \"start\": ..., \"end\": ..., \"person\": ..., \"people\": ...}`, "
    "the highest number first (see `numbered-lists-highest-first`). It accepts `first`.")


@waiting_list.case()
def lists_the_requests_of_one_room(run):
    red = {"room": "red"}
    answers = run([ADD, ADD | red, BOOK, BOOK | red, WAIT | {"people": 3}, WAIT | red,
                   WAIT | {"person": "bob", "start": 500, "end": 541}, {"do": "waiting", "room": "blue"}])
    assert answers[-1] == {"ok": True, "waiting": [
        {"waiting": 3, "start": 500, "end": 541, "person": "bob", "people": 1},
        {"waiting": 1, "start": 540, "end": 600, "person": "ann", "people": 3}]}


cancel_waiting = statement(
    "cancel-waiting", "`cancel_waiting` with `waiting`, a number, ends that waiting request and answers with no further "
    "field. It is then in no list and never becomes a booking. One that does not exist or has ended is refused with "
    "`unknown_waiting` (see `unknown-waiting`).")


@cancel_waiting.case()
def a_cancelled_request_is_never_booked(run):
    answers = run([ADD, BOOK, WAIT, {"do": "cancel_waiting", "waiting": 1}, {"do": "cancel", "booking": 1}, LIST])
    assert answers[3] == OK
    assert answers[5] == {"ok": True, "bookings": []}


def block(start=600, end=720, room="blue"):
    return {"do": "block", "room": room, "start": start, "end": end}


def unblock(number=1):
    return {"do": "unblock", "block": number}


def blocks(room="blue"):
    return {"do": "blocks", "room": room}


def closed(*entries):
    return {"ok": True, "blocks": [{"block": n, "start": s, "end": e} for n, s, e in entries]}


block_room = statement(
    "block", "`block` with `room`, `start` and `end` (see `times`) closes the room from `start` up to, not including, "
    "`end`, for repairs, and answers with `block`, its number, and no further field. The time may span several days and "
    "lie outside the opening hours. Block numbers count 1, 2, 3, ... over all rooms, apart from other numbers; a "
    "refused command uses up none and none is given again. Blocks of one room may overlap each other. Every booking of "
    "the room, or of a room in its way (see `rooms-in-each-others-way`), that overlaps this time, also only by one minute, is cancelled unless it started before now (see `message-per-change`, `started-bookings-stay`); a `start` before now is `past`; bookings that "
    "only touch it stay, whatever the gap, and so do those of rooms not in its way. Waiting requests of the room stay, also "
    "those overlapping the block (see `waiting-tried`). A block ends only by `unblock` or with its room (see `remove-room`).")


@block_room.case()
def cancels_exactly_the_overlapping_bookings_of_the_room(run):
    times = [(540, 600), (600, 601), (719, 720), (720, 730), (500, 540)]
    setup = [ADD, ADD | {"room": "red"}] + [BOOK | {"start": s, "end": e} for s, e in times]
    gap = {"do": "set_gap", "room": "blue", "minutes": 30}
    answers = run(setup + [BOOK | {"room": "red", "start": 600, "end": 660}, gap, block(), LIST,
                           LIST | {"room": "red"}])
    assert answers[-3] == {"ok": True, "block": 1}
    assert [b["booking"] for b in answers[-2]["bookings"]] == [5, 1, 4]
    assert [b["booking"] for b in answers[-1]["bookings"]] == [6]


@block_room.case()
def numbers_count_over_all_rooms_and_blocks_may_overlap_and_span_days(run):
    answers = run([ADD, ADD | {"room": "red"}, block(0, 5000), block(0, 600), block(0, 5000, "red"), unblock(2),
                   block()])
    assert [answers[i]["block"] for i in (2, 3, 4, 6)] == [1, 2, 3, 4]
    assert answers[5] == OK


unblock_room = statement(
    "unblock", "`unblock` with `block`, a number, ends that block and answers with no further field. It is then in no "
    "list and its time can be booked again, as far as no other block or booking is in the way. Bookings it cancelled do "
    "not come back. One that does not exist or has ended is refused with `unknown_block` (see `unknown-block`).")


@unblock_room.case()
def the_time_can_be_booked_again_but_nothing_comes_back(run):
    answers = run([ADD, BOOK, block(540, 600), unblock(), LIST, blocks(), BOOK])
    assert answers[3] == OK
    assert answers[4] == {"ok": True, "bookings": []}
    assert answers[5] == closed()
    assert answers[6]["booking"] == 2


block_list = statement(
    "blocks", "`blocks` with `room` answers with `blocks`, the list of the blocks of that room that have not ended, "
    "each exactly `{\"block\": number, \"start\": ..., \"end\": ...}`, the highest number first (see "
    "`numbered-lists-highest-first`). It accepts `first` and changes nothing.")


@block_list.case()
def lists_the_blocks_of_one_room(run):
    answers = run([ADD, ADD | {"room": "red"}, block(900, 1000), block(room="red"), block(0, 10), block(20, 30),
                   unblock(4), blocks()])
    assert answers[-1] == closed((3, 0, 10), (1, 900, 1000))


def remove(room="blue"):
    return {"do": "remove_room", "room": room}


remove_room = statement(
    "remove-room", "`remove_room` with `room` removes that room and answers with no further field. A room that does not "
    "exist, or was removed already, is refused with `unknown_room`. All bookings of the room are cancelled, also those "
    "of series and those at any time; those that started before now are removed without a message, the others are told (see `message-per-change`, `messages-in-booking-order`), and all its waiting "
    "requests and blocks end; waiting requests end without a message. The room is then in no list and its name is free "
    "for `add_room` (see `removed-room-leaves-nothing`). Every joined room that the removed room is a part of is "
    "removed with it, in the same way; removing a joined room leaves its parts. Other rooms, the opening hours, the quotas and the messages "
    "sent before stay as they are.")


@remove_room.case()
def removes_only_that_room(run):
    red = {"room": "red"}
    answers = run([ADD, ADD | red, BOOK, BOOK | red, WAIT | red, block(0, 10, "red"), remove(), {"do": "rooms"},
                   LIST | red, {"do": "waiting"} | red, blocks("red"), remove(), LIST])
    assert answers[6] == OK
    assert answers[7] == {"ok": True, "rooms": [{"room": "red", "seats": 8}]}
    assert [len(answers[8]["bookings"]), len(answers[9]["waiting"]), len(answers[10]["blocks"])] == [1, 1, 1]
    assert answers[11:] == [refused("unknown_room")] * 2


@remove_room.case()
def quotas_hours_and_messages_stay(run):
    limit = {"do": "set_quota", "person": "ann", "minutes": 90}
    opening = {"do": "set_hours", "open": 480, "close": 1080}
    answers = run([ADD, limit, opening, BOOK, remove(), inbox(), limit, opening])
    assert [m["kind"] for m in answers[5]["messages"]] == ["booked", "cancelled"]
    assert answers[6] == {"ok": True, "before": 90}
    assert answers[7] == {"ok": True, "before": {"open": 480, "close": 1080}}


def swap(first=1, second=2):
    return {"do": "swap", "first": first, "second": second}


swap_rooms_and_times = statement(
    "swap", "`swap` with `first` and `second`, two booking numbers, lets the two bookings exchange their rooms and "
    "times: each gets the `room`, `start` and `end` the other had. Each keeps its number, person, people and series, "
    "and no new number is used up. The same number twice is `bad_value`, also when no such booking exists; then a "
    "number without a booking is `unknown_booking`. All rules for the place and time of a new booking hold for both "
    "new places (`people-fit-seats` with the people of the booking that comes there, `opening-hours`, `blocked-time`, "
    "`quota`, `no-overlap`, `room-gap`, `nothing-in-the-past`). So when either booking started before now, the swap is "
    "`past` (see `started-bookings-stay`). They are judged as things are after the exchange: the old places of the two "
    "are no obstacle, but each new place is one to the other, so two bookings closer than a gap set since are "
    "`taken`, and a quota counts both at their new times. When the two new places break different rules, the answer "
    "is the error first in `error-order`, whichever booking it is about. A refused swap changes neither. It never "
    "waits. It answers `{\"ok\": true, \"minutes\": ...}` (see `booked-minutes`). `first` is not the `first` of "
    "the lists here.")


@swap_rooms_and_times.case()
def bookings_exchange_room_and_time_and_keep_the_rest(run):
    red = {"room": "red"}
    answers = run([ADD, ADD | red, BOOK | {"people": 3}, BOOK | red | {"start": 700, "end": 730, "person": "bob"},
                   swap(), LIST, LIST | red, BOOK | {"start": 800, "end": 860}])
    assert answers[4] == {"ok": True, "minutes": 90}
    assert answers[5]["bookings"] == [{"booking": 2, "start": 540, "end": 600, "person": "bob", "people": 1}]
    assert answers[6]["bookings"] == [{"booking": 1, "start": 700, "end": 730, "person": "ann", "people": 3}]
    assert answers[7]["booking"] == 3


@swap_rooms_and_times.case()
def the_same_booking_twice_is_a_bad_value(run):
    assert run([swap(7, 7), ADD, BOOK, swap(1, 1)])[::3] == [refused("bad_value")] * 2


def find(people=1, minutes=60, day=0):
    return {"do": "find", "people": people, "minutes": minutes, "day": day}


def found(room, start):
    return {"ok": True, "room": room, "start": start}


find_time = statement(
    "find", "`find` with `people`, `minutes` and optionally `day` (see `day-and-week`) looks for the earliest `start` "
    "on that day at which some room with at least `people` seats can be booked from `start` to `start` + `minutes`, "
    "and answers exactly `{\"ok\": true, \"room\": name, \"start\": ...}`; `start` is counted from the beginning of "
    "day 0, as in `book`. When several rooms are possible at that time, it is the first in the order of "
    "`room-list-order`. Whether a room can be booked is judged by all rules about when, also those added later, as "
    "for `free` (see `free-follows-the-booking-rules`): the booking lies within that day. Persons and their quotas do "
    "not matter. `people` and `minutes` are whole numbers (JSON integers) of at least 1, otherwise `bad_value`. When "
    "there is no such room and time, also when no room has enough seats or there is no room, it is refused with "
    "`nothing_free`. It changes nothing.")


@find_time.case()
def the_earliest_time_of_any_room_wins(run):
    red = {"room": "red"}
    answers = run([ADD, ADD | red, BOOK | {"start": 0, "end": 100}, BOOK | red | {"start": 0, "end": 50}, find(),
                   find(minutes=1)])
    assert answers[4:] == [found("red", 50)] * 2


@find_time.case()
def of_rooms_possible_at_that_time_the_first_in_the_room_order(run):
    add = [ADD | {"room": name, "seats": number} for name, number in (("a", 10), ("c", 4), ("b", 4), ("Z", 4))]
    answers = run(add + [find(), find(people=5), BOOK | {"room": "a", "start": 0, "end": 1}, find()])
    assert [answers[i] for i in (4, 5, 7)] == [found("a", 0), found("a", 0), found("Z", 0)]


@find_time.case()
def the_booking_must_fit_into_the_day(run):
    answers = run([ADD, find(minutes=1440, day=1), find(minutes=1441), BOOK | {"start": 0, "end": 1},
                   find(minutes=1440), find(minutes=1439)])
    assert answers[1:3] == [found("blue", 1440), refused("nothing_free")]
    assert answers[4:] == [refused("nothing_free"), found("blue", 1)]


@find_time.case()
def without_a_room_nothing_is_free(run):
    assert run([find()]) == [refused("nothing_free")]


@find_time.case()
def bad_people_and_minutes_are_refused(run):
    bad = [0, -1, 1.5, 2.0, "2", None]
    answers = run([ADD] + [find(people=value) for value in bad] + [find(minutes=value) for value in bad])
    assert answers[1:] == [refused("bad_value")] * 12


def join(*parts, name="hall"):
    return {"do": "join", "room": name, "parts": list(parts)}


joined_room = statement(
    "join", "`join` with `room`, the name of a new room, and `parts`, a list of names of rooms, adds a joined room: the "
    "parts with the wall between them opened (see `rooms-in-each-others-way`). It answers with no further field. Its "
    "seats are the sum of the seats of its different parts, its gap is 0 (`set_gap` can change it), and it is in the "
    "list of rooms like any other. A name given twice in `parts` counts once. `parts` must be a list with at least two "
    "different names, none of them of a joined room, otherwise `bad_value`; a part that does not exist is "
    "`unknown_room`, a `room` already in use `exists` (see `new-room-names`, `error-order`). Part names are taken "
    "exactly as given. A room can be a part of several joined rooms.")


@joined_room.case()
def adds_a_room_with_the_seats_of_its_different_parts_and_no_gap(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 30}
    answers = run([ADD, ADD | {"room": "red", "seats": 2}, ADD | {"room": "green", "seats": 1}, gap,
                   join("blue", "red", "blue"), join("red", "green", "blue", name="all"), {"do": "rooms"},
                   gap | {"room": "hall"}])
    assert answers[4:6] == [OK, OK]
    assert [(r["room"], r["seats"]) for r in answers[6]["rooms"]] == [
        ("all", 11), ("hall", 10), ("blue", 8), ("red", 2), ("green", 1)]
    assert answers[7] == {"ok": True, "before": 0}


@joined_room.case()
def too_few_or_joined_parts_are_a_bad_value(run):
    bad = [join(name="x"), join("blue", name="x"), join("blue", "blue", name="x"), join("hall", "green", name="x"),
           {"do": "join", "room": "x", "parts": "blue"}, {"do": "join", "room": "x", "parts": None}]
    setup = [ADD, ADD | {"room": "red"}, ADD | {"room": "green"}, join("blue", "red")]
    answers = run(setup + bad + [{"do": "rooms"}])
    assert answers[4:-1] == [refused("bad_value")] * len(bad)
    assert len(answers[-1]["rooms"]) == 4


def now(time):
    return {"do": "now", "time": time}


present_time = statement(
    "now", "`now` with `time` tells the program the present time, in minutes from the beginning of day 0, and answers "
    "with no further field; it may also cancel bookings (see `confirm-in-time`). `time` is a whole number (JSON integer) not smaller than the present time until then, "
    "otherwise `bad_value` (also for null, text or 600.0); the same time again is accepted. At the start it is 0. The "
    "program has no other clock.")


@present_time.case()
def the_time_never_goes_back(run):
    answers = run([now(-1), now(0), now(600), now(599), now(700.0), now("700"), now(None), now(600), now(601)])
    bad = refused("bad_value")
    assert answers == [bad, OK, OK, bad, bad, bad, bad, OK, OK]


waiting_expires = statement(
    "waiting-expires", "A waiting request whose `start` is before now ends, without a message: it is in no list, never "
    "becomes a booking and is `unknown_waiting`. One that starts exactly now still waits. In the code, "
    "`Store.pass_time` does this.")


@waiting_expires.case()
def requests_end_when_their_start_has_passed(run):
    look = {"do": "waiting", "room": "blue"}
    answers = run([ADD, BOOK, WAIT, now(540), look, now(541), look, inbox()])
    assert [w["waiting"] for w in answers[4]["waiting"]] == [1]
    assert answers[6] == {"ok": True, "waiting": []}
    assert [m["kind"] for m in answers[7]["messages"]] == ["booked"]


def confirm(booking=1):
    return {"do": "confirm", "booking": booking}


def set_confirm(minutes):
    return {"do": "set_confirm", "minutes": minutes}


confirm_booking = statement(
    "confirm", "`confirm` with `booking`, a number, confirms that booking (see `confirm-in-time`) and answers with no "
    "further field. A booking that is confirmed already is accepted again. It is accepted also while no confirmation "
    "is needed, and the booking then counts as confirmed if it is needed later. A booking that does not exist is "
    "`unknown_booking`; one that started before now is refused with `past`, one starting exactly now is accepted. It "
    "sends no message. When a booking has to be confirmed again is said in `confirm-again`.")


@confirm_booking.case()
def a_booking_confirmed_before_it_is_needed_counts(run):
    answers = run([ADD, BOOK, confirm(), confirm(), set_confirm(600), now(0), LIST])
    assert answers[2:4] == [OK, OK]
    assert [b["booking"] for b in answers[-1]["bookings"]] == [1]


set_confirm_time = statement(
    "set-confirm", "`set_confirm` with `minutes` asks people to confirm in time (see `confirm-in-time`): `minutes` is "
    "a whole number (JSON integer) of at least 1, or `null` for no confirmation needed; otherwise `bad_value` (also "
    "for 0, text or 120.0). At the start it is `null`. It holds for all bookings. It answers "
    "`{\"ok\": true, \"before\": ...}` with the value valid until then. It cancels nothing by itself; only a "
    "later `now` does.")


@set_confirm_time.case()
def answers_the_value_until_then_and_refuses_bad_ones(run):
    bad = [0, -1, 1.5, 120.0, "120"]
    answers = run([set_confirm(1)] + [set_confirm(value) for value in bad] + [set_confirm(None), set_confirm(9)])
    assert answers == [{"ok": True, "before": None}] + [refused("bad_value")] * len(bad) + [
        {"ok": True, "before": 1}, {"ok": True, "before": None}]


@set_confirm_time.case()
def it_cancels_nothing_before_the_next_now(run):
    assert len(run([ADD, BOOK, set_confirm(1000), LIST])[-1]["bookings"]) == 1


confirm_in_time = statement(
    "confirm-in-time", "While `set_confirm` has set a number of minutes, each accepted `now` (also one with the same "
    "time as before) cancels every booking that is not confirmed and whose `start` is less than that many minutes "
    "after the new time: `start` < `time` + `minutes` (one starting exactly `minutes` after stays). Bookings that "
    "started before the new time stay; one starting exactly at it is cancelled. These are ordinary cancellations (see "
    "`message-per-change`), made before the waiting requests are tried, so a booking made from a request by this "
    "`now` stays until the next one. Nothing else cancels them: a booking can be made or moved so near to now, and "
    "stays until the next `now`. While the value is `null`, `now` cancels no booking. In the code, "
    "`Store.cancel_unconfirmed` does this.")


def kept(run, commands):
    return [b["booking"] for b in run(commands + [LIST])[-1]["bookings"]]


@confirm_in_time.case()
def only_unconfirmed_bookings_starting_soon_are_cancelled(run):
    setup = [ADD] + [BOOK | {"start": s, "end": s + 1} for s in (99, 100, 219, 220, 150)]
    assert kept(run, setup + [confirm(5), set_confirm(120), now(100)]) == [1, 5, 4]


@confirm_in_time.case()
def the_same_time_again_cancels_what_was_booked_since(run):
    assert kept(run, [ADD, set_confirm(1000), now(0), BOOK]) == [1]
    assert kept(run, [ADD, set_confirm(1000), now(0), BOOK, now(0)]) == []


@confirm_in_time.case()
def without_a_value_nothing_is_cancelled(run):
    assert kept(run, [ADD, BOOK, now(0)]) == [1]
    assert kept(run, [ADD, BOOK, set_confirm(1000), set_confirm(None), now(0)]) == [1]


@confirm_in_time.case()
def a_request_booked_by_a_now_stays_until_the_next(run):
    commands = [ADD, BOOK, BOOK | {"person": "bob", "wait": True}, set_confirm(1000), now(0)]
    assert kept(run, commands) == [2]
    assert kept(run, commands + [now(0)]) == []


room_usage = statement(
    "usage", "`usage`, optionally with `week` (see `day-and-week`; without it the present week), answers with `rooms`, "
    "a list with one entry for every room, joined ones too and also those never booked, each exactly "
    "`{\"room\": name, \"minutes\": number}`, in the order of `room-list-order`. It accepts `first` and changes "
    "nothing. Week `w` is the days 7 * `w` up to 7 * `w` + 6; a booking belongs to the week of its `start`. `minutes` "
    "is the sum of `end` - `start` over the existing bookings of that week that are of exactly this room or of a "
    "joined room it is a part of. So a booking of a joined room counts for it and for each of its parts, but a booking "
    "of a part counts neither for the joined room nor for other parts or other joined rooms with that part. Every "
    "booking counts, started or not, confirmed or not; `people` does not multiply anything. Cancelled or removed "
    "bookings (also those `remove_room` removes), waiting requests, blocks and gaps do not count. In the code, "
    "`Store.minutes_of_room` does this.")


@room_usage.case()
def every_room_is_listed_with_its_minutes_of_that_week(run):
    week = 7 * 1440
    red = {"room": "red"}
    answers = run([ADD, ADD | red, BOOK | {"people": 3}, BOOK | {"start": 700, "end": 760},
                   BOOK | {"start": week - 60, "end": week}, BOOK | {"start": week, "end": week + 15},
                   {"do": "usage", "week": 0}, {"do": "usage", "week": 1}, {"do": "usage", "week": 2}])
    for answer, blue in zip(answers[-3:], (180, 15, 0)):
        assert answer == {"ok": True, "rooms": [{"room": "blue", "minutes": blue}, {"room": "red", "minutes": 0}]}


@room_usage.case()
def only_existing_bookings_count_started_ones_too(run):
    answers = run([ADD, BOOK, BOOK | {"start": 700, "end": 730}, BOOK | {"wait": True},
                   {"do": "block", "room": "blue", "start": 800, "end": 900}, {"do": "now", "time": 600},
                   {"do": "cancel", "booking": 2}, {"do": "usage", "week": 0}])
    assert answers[-1] == {"ok": True, "rooms": [{"room": "blue", "minutes": 60}]}


rename_person = statement(
    "rename-person", "`rename_person` with `person` and `name` gives the person called `person` the name `name` and "
    "answers with no further field. Both are person names, taken exactly as given (not trimmed; capitals matter). All "
    "that is under the old name is then under the new one (see `renamed-everywhere`): the bookings, also started ones "
    "and those of series, keep their number, room, time, people and confirmation; the waiting requests keep their "
    "number; the messages and the quota go along. When `name` already belongs to someone, the two are one person from "
    "then on: `messages` lists those of both in the one order in which they were sent (`first` cuts that list), and "
    "the quota of `name` stays; only when `name` has none (never set, or `null`) does the quota of `person` count. A "
    "quota of 0 is a quota. All bookings stay, also when the one person then has more than the quota; `quota` counts "
    "them all for later ones. The old name is then unknown: no booking, waiting request, message or quota is under "
    "it, and it can be used again like any new name. When nothing is under `person`, or `name` equals `person`, the "
    "command is accepted and changes nothing. No command of this kind is refused for its names, and it sends no "
    "message. Waiting requests are tried afterwards, as after every command (see `waiting-tried`). In the code, "
    "`Store.rename_person` does this.")


def rename(person="ann", name="anna"):
    return {"do": "rename_person", "person": person, "name": name}


def inbox_of(person):
    return {"do": "messages", "person": person}


def quota_of(person, minutes):
    return {"do": "set_quota", "person": person, "minutes": minutes}


def later(start, person="ann"):
    return BOOK | {"start": start, "end": start + 60, "person": person}


@rename_person.case()
def messages_of_both_are_listed_in_the_order_they_were_sent(run):
    answers = run([ADD, later(100), later(200, "anna"), later(300), later(400, "anna"), rename(), inbox_of("anna"),
                   inbox_of("anna") | {"first": 2}, inbox_of("ann")])
    assert answers[5] == OK
    assert [m["booking"] for m in answers[6]["messages"]] == [1, 2, 3, 4]
    assert [m["booking"] for m in answers[7]["messages"]] == [1, 2]
    assert answers[8] == {"ok": True, "messages": []}


@rename_person.case()
def the_quota_of_the_new_name_stays(run):
    for new_quota in (600, 0):
        answers = run([quota_of("ann", 30), quota_of("anna", new_quota), rename(), quota_of("anna", None),
                       quota_of("ann", None)])
        assert [a["before"] for a in answers[-2:]] == [new_quota, None]


@rename_person.case()
def the_old_quota_counts_when_the_new_name_has_none(run):
    for unset in ([], [quota_of("anna", None)]):
        answers = run([quota_of("ann", 30), *unset, rename(), quota_of("anna", None), quota_of("ann", None)])
        assert [a["before"] for a in answers[-2:]] == [30, None]


@rename_person.case()
def both_persons_minutes_count_and_bookings_above_the_quota_stay(run):
    answers = run([ADD, later(100), later(200, "anna"), quota_of("anna", 60), rename(), LIST, later(300, "anna"),
                   later(300)])
    assert [b["person"] for b in answers[5]["bookings"]] == ["anna", "anna"]
    assert answers[6] == refused("over_quota")
    assert answers[7]["minutes"] == 60


@rename_person.case()
def unknown_or_equal_names_change_nothing(run):
    looks = [LIST, inbox_of("ann"), quota_of("ann", 90)]
    answers = run([ADD, BOOK, quota_of("ann", 90), *looks, rename("ann", "ann"), rename("zoe", "ann"), *looks])
    assert answers[6:8] == [OK, OK]
    assert answers[8:] == answers[3:6]
    assert answers[-1]["before"] == 90


@rename_person.case()
def names_are_taken_exactly(run):
    answers = run([ADD, BOOK, rename("Ann", "bob"), rename("ann ", "bob"), rename("ann", " Ann "), LIST])
    assert [b["person"] for b in answers[-1]["bookings"]] == [" Ann "]


def plan(day=0):
    return {"do": "plan", "day": day}


def planned(booking, start, end, room="blue", person="ann", people=1, confirmed=False):
    return {"booking": booking, "room": room, "start": start, "end": end, "person": person, "people": people,
            "confirmed": confirmed}


day_plan = statement(
    "plan", "`plan` with `day` (see `day-and-week`) answers with `bookings`: all bookings of all rooms, joined rooms "
    "too, whose `start` lies in that day, started or not. Each is an object with exactly `booking` (its number), "
    "`room` (the room it was booked for; a booking is listed once, not again for rooms in the way), `start`, `end`, "
    "`person`, `people` and `confirmed` (true or false, see `confirm` and `confirm-again`). They are sorted by "
    "`start`, the earliest first, and those with the same `start` by their rooms in the order of `room-list-order`. "
    "Waiting requests and blocks are not listed. A day without bookings has an empty list. `plan` only reads.")


@day_plan.case()
def all_rooms_of_the_day_by_start_and_then_room(run):
    day = 1440
    answers = run([ADD, ADD | {"room": "red", "seats": 12}, BOOK | {"start": 700, "end": 760},
                   BOOK | {"start": day, "end": day + 60}, BOOK | {"person": "bob", "people": 3},
                   BOOK | {"room": "red"}, {"do": "confirm", "booking": 3}, plan(), plan(1), plan(2)])
    assert answers[-3:] == [
        {"ok": True, "bookings": [planned(4, 540, 600, "red"),
                                  planned(3, 540, 600, person="bob", people=3, confirmed=True),
                                  planned(1, 700, 760)]},
        {"ok": True, "bookings": [planned(2, day, day + 60)]},
        {"ok": True, "bookings": []}]


@day_plan.case()
def waiting_requests_and_blocks_are_not_listed(run):
    answers = run([ADD, BOOK, BOOK | {"wait": True}, {"do": "block", "room": "blue", "start": 700, "end": 760},
                   plan()])
    assert answers[-1] == {"ok": True, "bookings": [planned(1, 540, 600)]}
