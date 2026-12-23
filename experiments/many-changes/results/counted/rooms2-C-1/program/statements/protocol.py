from kit import standing, statement

ADD = {"do": "add_room", "room": "blue", "seats": 8}
BOOK = {"do": "book", "room": "blue", "start": 540, "end": 600, "person": "ann"}

answers = standing("answer_form", (
    "`python3 main.py` reads one JSON object per line from standard input and writes one JSON object per line to standard "
    "output, the answer to that line, before it reads the next one. Everything is kept in memory: each start is empty. Only "
    "the Python standard library is used. The field `do` names the command. An accepted command answers `{\"ok\": true}` plus "
    "exactly the fields its statement names; a refused one answers exactly `{\"ok\": false, \"error\": \"<code>\"}`."))


@answers.case("add_room", "book", "cancel", "bookings", "rooms")
def accepted_answers_have_exactly_the_named_fields(run):
    given = [ADD, BOOK, {"do": "bookings", "room": "blue"}, {"do": "cancel", "booking": 1}, {"do": "rooms"}]
    assert run(given) == [{"ok": True}, {"ok": True, "booking": 1, "minutes": 60},
                          {"ok": True, "bookings": [{"booking": 1, "start": 540, "end": 600, "person": "ann", "people": 1}]}, {"ok": True},
                          {"ok": True, "rooms": [{"room": "blue", "seats": 8}]}]


@answers.case("move")
def move_answers_exactly_minutes(run):
    move = {"do": "move", "booking": 1, "room": "blue", "start": 600, "end": 660}
    assert run([ADD, BOOK, move, {**move, "booking": 2}])[2:] == [
        {"ok": True, "minutes": 60}, {"ok": False, "error": "unknown_booking"}]


@answers.case("set_hours")
def set_hours_answers_exactly_before(run):
    assert run([{"do": "set_hours", "open": 1, "close": 2}, {"do": "set_hours", "open": 2, "close": 2}]) == [
        {"ok": True, "before": {"open": 0, "close": 1440}}, {"ok": False, "error": "bad_value"}]


@answers.case("set_gap")
def set_gap_answers_exactly_before(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 15}
    assert run([ADD, gap, {**gap, "room": "red"}])[1:] == [
        {"ok": True, "before": {"minutes": 0}}, {"ok": False, "error": "unknown_room"}]


@answers.case("set_quota")
def set_quota_answers_exactly_before(run):
    quota = {"do": "set_quota", "person": "ann", "minutes": 15}
    assert run([quota, {**quota, "minutes": -1}]) == [
        {"ok": True, "before": {"minutes": None}}, {"ok": False, "error": "bad_value"}]


@answers.case("free")
def free_answers_exactly_free(run):
    free = {"do": "free", "room": "blue", "day": 0}
    assert run([ADD, free, {**free, "room": "red"}])[1:] == [
        {"ok": True, "free": [{"start": 0, "end": 1440}]}, {"ok": False, "error": "unknown_room"}]


@answers.case("messages")
def messages_answers_exactly_messages(run):
    ask = {"do": "messages", "person": "ann"}
    assert run([ask, {**ask, "first": 0}]) == [{"ok": True, "messages": []}, {"ok": False, "error": "bad_value"}]


@answers.case("add_room", "cancel")
def refused_answers_have_only_the_error(run):
    assert run([ADD, ADD, {"do": "cancel", "booking": 7}])[1:] == [
        {"ok": False, "error": "exists"}, {"ok": False, "error": "unknown_booking"}]


@answers.case("add_room", "bookings")
def nothing_is_kept_between_starts(run):
    run([ADD])
    assert run([{"do": "bookings", "room": "blue"}]) == [{"ok": False, "error": "unknown_room"}]


@answers.case("book_series", "cancel_series")
def series_commands_answer_exactly_their_fields(run):
    series = {**BOOK, "do": "book_series", "every": 1, "times": 2}
    cancel = {"do": "cancel_series", "series": 1}
    assert run([ADD, series, cancel, cancel])[1:] == [
        {"ok": True, "series": 1, "bookings": [1, 2], "minutes": 120}, {"ok": True, "cancelled": 2},
        {"ok": False, "error": "unknown_series"}]


unknown = statement("unknown_command", "A `do` that names no command of the program is refused with `unknown_command`.")


@unknown.case()
def another_do_is_refused(run):
    assert run([{"do": "fly"}, {"do": ""}, {"do": "Book"}]) == [{"ok": False, "error": "unknown_command"}] * 3


order = standing("error_order", (
    "When several errors apply to one command, the answer is the one that comes first in this order: `unknown_command`, "
    "`bad_value`, `unknown_room`, `unknown_booking`, `unknown_series`, `unknown_waiting`, `unknown_block`, `exists`, `past`, `too_small`, `outside_hours`, `blocked`, `over_quota`, `taken`, `nothing_free`. A later requirement says where a new error stands."))


@order.case("add_room")
def bad_name_is_told_before_exists(run):
    long = {"do": "add_room", "room": "x" * 13, "seats": 8}
    assert run([long, long])[-1]["error"] == "bad_value"


@order.case("book")
def bad_times_are_told_before_unknown_room_and_taken(run):
    bad = {**BOOK, "end": 540}
    got = run([{**bad, "room": "red"}, ADD, BOOK, bad])
    assert [got[0]["error"], got[3]["error"]] == ["bad_value", "bad_value"]


@order.case("bookings")
def bad_first_is_told_before_unknown_room(run):
    assert run([{"do": "bookings", "room": "red", "first": 0}])[0]["error"] == "bad_value"


@order.case()
def unknown_command_is_told_before_bad_value(run):
    assert run([{"do": "fly", "first": 0, "start": -1}])[0]["error"] == "unknown_command"


@order.case("book")
def too_small_stands_after_unknown_room_and_before_taken(run):
    large = {**BOOK, "people": 9}
    got = run([{**large, "room": "red"}, ADD, BOOK, large, {**large, "end": 540}])
    assert [got[i]["error"] for i in (0, 3, 4)] == ["unknown_room", "too_small", "bad_value"]


@order.case("book", "set_hours")
def outside_hours_stands_directly_after_too_small(run):
    late = {**BOOK, "start": 1100, "end": 1200}
    hours = {"do": "set_hours", "open": 480, "close": 1080}
    got = run([ADD, BOOK, hours, {**late, "room": "red"}, {**late, "people": 9}, late, {**late, "end": 1100},
               {**BOOK, "start": 500, "end": 1100}])
    assert [a["error"] for a in got[3:]] == ["unknown_room", "too_small", "outside_hours", "bad_value", "outside_hours"]


@order.case("move")
def move_tells_the_first_error(run):
    def move(number, room, start, end):
        return {"do": "move", "booking": number, "room": room, "start": start, "end": end}

    large = {**BOOK, "people": 9}
    small = {"do": "add_room", "room": "red", "seats": 1}
    other = {**BOOK, "room": "red", "start": 1100, "end": 1200}
    hours = {"do": "set_hours", "open": 480, "close": 1080}
    got = run([ADD, small, {**large, "people": 8}, other, hours, move(9, "green", 5, 5), move(9, "green", 0, 10),
               move(9, "red", 0, 10), move(1, "red", 1100, 1200), move(1, "blue", 0, 10)])
    assert [a["error"] for a in got[5:]] == ["bad_value", "unknown_room", "unknown_booking", "too_small", "outside_hours"]


@order.case("set_gap")
def set_gap_tells_bad_value_before_unknown_room(run):
    gap = {"do": "set_gap", "room": "red", "minutes": -1}
    assert [a["error"] for a in run([gap, {**gap, "minutes": 1}])] == ["bad_value", "unknown_room"]


@order.case("free")
def free_tells_bad_value_before_unknown_room(run):
    free = {"do": "free", "room": "red"}
    got = run([{**free, "day": -1}, {**free, "first": 0}, free])
    assert [a["error"] for a in got] == ["bad_value", "bad_value", "unknown_room"]


@order.case("book", "move", "set_quota")
def over_quota_stands_directly_before_taken(run):
    quota = {"do": "set_quota", "person": "ann", "minutes": 60}
    hours = {"do": "set_hours", "open": 0, "close": 1000}
    move = {"do": "move", "booking": 1, "room": "blue", "start": 990, "end": 1100}
    other = {**BOOK, "person": "bo", "start": 700, "end": 800}
    got = run([ADD, BOOK, other, hours, quota, BOOK, {**BOOK, "people": 9}, {**BOOK, "start": 990, "end": 1100}, move,
               {**move, "start": 700, "end": 800}, {**move, "start": 700, "end": 760}])
    assert [a["error"] for a in got[5:]] == ["over_quota", "too_small", "outside_hours", "outside_hours", "over_quota", "taken"]


order.exempt_command("messages", "only `bad_value` for `first` can apply to it")
order.exempt_command("rooms", "only `bad_value` for `first` can apply to it")
order.exempt_command("cancel", "only `unknown_booking` can apply to it")


@order.case("book_series")
def book_series_tells_the_first_error(run):
    series = {**BOOK, "do": "book_series", "every": 1, "times": 2}
    large = {**series, "people": 9}
    got = run([{**series, "room": "red", "times": 0}, {**large, "room": "red"}, ADD, {**large, "start": 2000, "end": 3000}])
    assert [got[i]["error"] for i in (0, 1, 3)] == ["bad_value", "unknown_room", "too_small"]


order.exempt_command("cancel_series", "only `unknown_series` can apply to it")

design = statement("design_of_commands", (
    "Design: each command is one entry of `COMMANDS` in `commands.py`. Its `read` takes the values and makes every `bad_value` "
    "check (with `values.py`), its `act` then works on the `Hotel` of `hotel.py` (rooms, then bookings, then `exists`, then "
    "`past`, then `too_small`, then `outside_hours`, then `blocked`, then `over_quota`, then `taken`), so that the error order holds. A refusal is raised as `Refused(code)`. A reading command with a list names the "
    "list's field in `listed` and gets `first` from that. A command that makes a room takes the name from `new_room_name`. A `bad_value` check that needs the rooms (a part of `join` that is joined itself) is made with `require` in `Hotel`, before it asks whether the rooms exist; so is the one of `now` against the present time, in `Hotel.set_now`. "
    "The present time is `Hotel.now`. A time is refused as `past` only with `Hotel.require_not_past`, and whether a booking has started is said only by `Hotel.started`. "
    "An answer that lists rooms takes their order from `Hotel.rooms_by_size`. "
    "`first` given to a command without `listed` is ignored. "
    "Every command that puts a booking to a room and time checks it with `Hotel.require_place`, giving it the number of a "
    "booking that already has one, and takes `minutes` from `Hotel.minutes_booked`, given all bookings it placed, after "
    "placing them. A booking is kept only through `Hotel.put` and ended through `Hotel.cancel`, which note it for its message (only `drop_room` ends a started one without it, and `cancel` on request goes through `Hotel.cancel_booking`); `perform` then has `Hotel.send_messages` send those of one command. A booking is looked up by its number with `Hotel.require_booking`. A booking of a series carries the series' number in `Booking.series`, so it keeps it when moved. A command that places or changes several bookings and may be refused after the first does so within `Hotel.all_or_nothing`. A command that places several bookings at once, so that each counts for the others, puts them all and then checks them with `Hotel.require_places`, which answers the error first in `refusal.ORDER` (with `first_of`). Waiting requests are kept in `Hotel.waiting`, added by `Hotel.wait_for`, and `perform` has `Hotel.book_waiting` try them after every accepted command, before the messages are sent, so no command does that itself. They are booked through `Hotel.book`, so every rule of a booking holds for them. "
    "`require_place` also keeps the gap of the room and, through `Hotel.require_quota`, the quota of the person. What a room's bookings and gap leave to no other booking is said only by "
    "`Hotel.taken_times`, and the hours of a day only by `Hours.on`; a `day` left out is resolved only by `Hotel.day_or_present`; `require_place` and `Hotel.free_times`, which answers `free`, "
    "both use them; what the blocks and the gap around them leave to no booking is said only by `Hotel.blocked_times`, which both use too; it and `taken_times` add the gap only through `Hotel.with_gaps`. A number of a waiting request or a block given by a command is checked with `require_number`. A new rule about when a booking is possible must count in both. A `day` is read with `day_of` and a `week` with `week_of`, which give None when it is left out; `free_times` takes None for the present day and `Hotel.usage` for the present week. `usage` answers from `Hotel.usage`. `find` answers from `Hotel.find`, which searches what `Hotel.free_times` gives, so it has no rules of time of its own. A room is ended only through `Hotel.remove_room`, which ends it and the joined rooms it is part of through `Hotel.drop_room`; that drops everything the hotel keeps for a room, so whatever is newly kept per room must be dropped there. Which rooms are in each other's way is said only by `Hotel.in_the_way`; `taken_times`, `blocked_times` and `block` go through it, the latter two kinds of bookings through `bookings_in_the_way`, while the lists of one room (`bookings_in`, `waiting_in`, `blocks_in`) do not. Whether a booking is confirmed is kept in `Booking.confirmed`; `Hotel.put` drops it when the room or time changes, so no command does that itself. `confirm` does not go through `put`, as it sends no message; nor does `Hotel.rename_person`, which changes only whose bookings and waiting requests they are. What is kept for a person (bookings, waiting requests, messages, quota) is handed to another name only there, so whatever is newly kept per person must be handed over there too. The bookings not confirmed in time are cancelled by `Hotel.cancel_unconfirmed`, from `Hotel.set_now`. A `set_` command gets `before` from the `Hotel` method that sets the value and gives the old one."))


@design.case()
def first_is_ignored_by_commands_without_a_list(run):
    assert run([{**ADD, "first": 0}, {**BOOK, "first": 0}]) == [{"ok": True}, {"ok": True, "booking": 1, "minutes": 60}]


before = standing("set_answers_before", (
    "Every command whose name begins with `set_` answers, when accepted, with `before`: the value that was valid until then, "
    "in the form of the values the command sets (for `set_hours` `{\"open\", \"close\"}`)."))


@before.case("set_gap")
def set_gap_answers_the_old_gap(run):
    given = [{"do": "set_gap", "room": "blue", "minutes": m} for m in (10, 20)]
    assert [a["before"] for a in run([ADD, *given])[1:]] == [{"minutes": 0}, {"minutes": 10}]


@before.case("set_quota")
def set_quota_answers_the_old_quota(run):
    given = [{"do": "set_quota", "person": p, "minutes": m} for p, m in (("ann", 10), ("bo", 5), ("ann", None), ("ann", 0))]
    assert [a["before"] for a in run(given)] == [{"minutes": m} for m in (None, None, 10, None)]


@before.case("set_hours")
def set_hours_answers_the_old_hours(run):
    given = [{"do": "set_hours", "open": 480, "close": 1080}, {"do": "set_hours", "open": 0, "close": 60}]
    assert [a["before"] for a in run(given)] == [{"open": 0, "close": 1440}, {"open": 480, "close": 1080}]


for command in ("add_room", "book", "cancel", "book_series", "cancel_series", "move", "bookings", "rooms", "free", "messages"):
    before.exempt_command(command, "its name does not begin with `set_`")

present = standing("day_and_week", (
    "Wherever a command takes a `day` or a `week`, it is a whole number (JSON integer) of at least 0, otherwise `bad_value`, "
    "and it can be left out: then it is the day, or week, of the present time (see `clock`), that is day "
    "`time` // 1440 or week `time` // 10080. At the start that is day 0 and week 0."))

@present.case("free")
def free_takes_a_day_of_at_least_0_or_none(run):
    add = {"do": "add_room", "room": "blue", "seats": 8}
    ask = {"do": "free", "room": "blue"}
    bad = [{**ask, "day": value} for value in (-1, 1.5, 1.0, "1", None, True)]
    got = run([add, ask, {**ask, "day": 0}, {**ask, "day": 3}, *bad])[1:]
    assert got[0] == got[1] == {"ok": True, "free": [{"start": 0, "end": 1440}]}
    assert got[2] == {"ok": True, "free": [{"start": 4320, "end": 5760}]}
    assert got[3:] == [{"ok": False, "error": "bad_value"}] * len(bad)


for command in ("add_room", "book", "cancel", "book_series", "cancel_series", "move", "bookings", "rooms", "set_hours", "set_gap",
                "set_quota", "messages"):
    present.exempt_command(command, "it takes no `day` and no `week`")

before.exempt_command("waiting", "its name does not begin with `set_`")
before.exempt_command("cancel_waiting", "its name does not begin with `set_`")
present.exempt_command("waiting", "it takes no `day` and no `week`")
present.exempt_command("cancel_waiting", "it takes no `day` and no `week`")


@order.case("waiting")
def waiting_tells_bad_value_before_unknown_room(run):
    ask = {"do": "waiting", "room": "red"}
    assert [a["error"] for a in run([{**ask, "first": 0}, ask])] == ["bad_value", "unknown_room"]


order.exempt_command("cancel_waiting", "only `unknown_waiting` can apply to it")


@answers.case("book", "waiting", "cancel_waiting")
def waiting_commands_answer_exactly_their_fields(run):
    wait = {**BOOK, "wait": True}
    cancel = {"do": "cancel_waiting", "waiting": 1}
    assert run([ADD, BOOK, wait, {"do": "waiting", "room": "blue"}, cancel, cancel])[2:] == [
        {"ok": True, "waiting": 1},
        {"ok": True, "waiting": [{"waiting": 1, "start": 540, "end": 600, "person": "ann", "people": 1}]},
        {"ok": True}, {"ok": False, "error": "unknown_waiting"}]


def block(start, end, room="blue"):
    return {"do": "block", "room": room, "start": start, "end": end}


@answers.case("block", "blocks", "unblock")
def block_commands_answer_exactly_their_fields(run):
    unblock = {"do": "unblock", "block": 1}
    assert run([ADD, block(600, 720), {"do": "blocks", "room": "blue"}, unblock, unblock])[1:] == [
        {"ok": True, "block": 1}, {"ok": True, "blocks": [{"block": 1, "start": 600, "end": 720}]},
        {"ok": True}, {"ok": False, "error": "unknown_block"}]


@order.case("block", "blocks")
def block_commands_tell_bad_value_before_unknown_room(run):
    ask = {"do": "blocks", "room": "red"}
    got = run([block(5, 5, "red"), block(0, 5, "red"), {**ask, "first": 0}, ask])
    assert [a["error"] for a in got] == ["bad_value", "unknown_room"] * 2


@order.case("book", "block", "set_hours", "set_quota")
def blocked_stands_directly_after_outside_hours(run):
    hours = {"do": "set_hours", "open": 0, "close": 1000}
    quota = {"do": "set_quota", "person": "ann", "minutes": 60}
    got = run([ADD, hours, quota, BOOK, block(600, 2000), {**BOOK, "start": 990, "end": 1100},
               {**BOOK, "start": 590, "end": 700}, {**BOOK, "start": 590, "end": 700, "people": 9}])
    assert [a["error"] for a in got[5:]] == ["outside_hours", "blocked", "too_small"]


order.exempt_command("unblock", "only `unknown_block` can apply to it")
before.exempt_command("block", "its name does not begin with `set_`")
before.exempt_command("unblock", "its name does not begin with `set_`")
before.exempt_command("blocks", "its name does not begin with `set_`")
present.exempt_command("block", "it takes no `day` and no `week`")
present.exempt_command("unblock", "it takes no `day` and no `week`")
present.exempt_command("blocks", "it takes no `day` and no `week`")


@answers.case("remove_room")
def remove_room_answers_only_ok(run):
    remove = {"do": "remove_room", "room": "blue"}
    assert run([ADD, remove, remove])[1:] == [{"ok": True}, {"ok": False, "error": "unknown_room"}]


@order.case("remove_room")
def remove_room_refuses_an_absent_room(run):
    assert run([{"do": "remove_room", "room": "red"}]) == [{"ok": False, "error": "unknown_room"}]


before.exempt_command("remove_room", "its name does not begin with `set_`")
present.exempt_command("remove_room", "it takes no `day` and no `week`")


def swap(first, second):
    return {"do": "swap", "first": first, "second": second}


@answers.case("swap")
def swap_answers_exactly_minutes(run):
    got = run([ADD, BOOK, {**BOOK, "start": 600, "end": 630}, swap(1, 2), swap(1, 1)])
    assert got[3:] == [{"ok": True, "minutes": 90}, {"ok": False, "error": "bad_value"}]


@order.case("swap", "set_hours", "set_quota")
def swap_tells_the_first_error_of_both_places(run):
    small = {"do": "add_room", "room": "red", "seats": 1}
    large = {**BOOK, "people": 8}
    other = {**BOOK, "room": "red", "start": 1100, "end": 1200}
    hours = {"do": "set_hours", "open": 0, "close": 1000}
    quota = {"do": "set_quota", "person": "ann", "minutes": 0}
    got = run([ADD, small, large, other, hours, quota, swap(9, 9), swap(1, 9), swap(1, 2), swap(2, 1)])
    assert [a["error"] for a in got[6:]] == ["bad_value", "unknown_booking", "too_small", "too_small"]


before.exempt_command("swap", "its name does not begin with `set_`")


present.exempt_command("swap", "it takes no `day` and no `week`")


before.exempt_command("find", "its name does not begin with `set_`")


@answers.case("find")
def find_answers_exactly_room_and_start(run):
    look = {"do": "find", "people": 4, "minutes": 60, "day": 0}
    assert run([ADD, look, {**look, "people": 9}])[1:] == [
        {"ok": True, "room": "blue", "start": 0}, {"ok": False, "error": "nothing_free"}]


@order.case("find")
def bad_value_is_told_before_nothing_free(run):
    look = {"do": "find", "people": 1, "minutes": 1}
    assert [a["error"] for a in run([{**look, "day": -1}, look])] == ["bad_value", "nothing_free"]


@present.case("find")
def find_takes_a_day_of_at_least_0_or_none(run):
    look = {"do": "find", "people": 1, "minutes": 1}
    bad = [{**look, "day": value} for value in (-1, 1.5, 1.0, "1", None, True)]
    got = run([ADD, look, {**look, "day": 0}, {**look, "day": 3}, *bad])[1:]
    assert [a["start"] for a in got[:3]] == [0, 0, 4320]
    assert got[3:] == [{"ok": False, "error": "bad_value"}] * len(bad)


before.exempt_command("join", "its name does not begin with `set_`")
present.exempt_command("join", "it takes no `day` and no `week`")


JOIN = {"do": "join", "room": "hall", "parts": ["blue", "red"]}


@answers.case("join")
def join_answers_only_ok(run):
    assert run([ADD, {**ADD, "room": "red"}, JOIN, JOIN])[2:] == [{"ok": True}, {"ok": False, "error": "exists"}]


@order.case("join")
def join_tells_bad_value_then_unknown_room_then_exists(run):
    def join(room, *parts):
        return {"do": "join", "room": room, "parts": list(parts)}

    got = run([ADD, {**ADD, "room": "red"}, JOIN, join("blue", "green"), join("blue", "hall", "green"),
               join("blue", "blue", "green"), join("blue", "blue", "red")])
    assert [a["error"] for a in got[3:]] == ["bad_value", "bad_value", "unknown_room", "exists"]


@answers.case("now")
def now_answers_only_ok(run):
    assert run([{"do": "now", "time": 5}, {"do": "now", "time": 4}]) == [{"ok": True}, {"ok": False, "error": "bad_value"}]


@order.case("now")
def a_time_that_goes_back_is_a_bad_value(run):
    got = run([{"do": "now", "time": 5}, {"do": "now", "time": 4, "first": 0}])
    assert got[-1]["error"] == "bad_value"


@order.case("book", "move", "block", "cancel", "swap")
def past_stands_after_the_unknown_and_before_too_small(run):
    def move(number, room):
        return {"do": "move", "booking": number, "room": room, "start": 0, "end": 10}

    late = {**BOOK, "start": 0, "end": 2000, "people": 9}
    block = {"do": "block", "room": "red", "start": 0, "end": 10}
    got = run([ADD, BOOK, {"do": "now", "time": 600}, late, move(1, "red"), move(9, "blue"), move(1, "blue"), block,
               {**block, "room": "blue"}, {"do": "cancel", "booking": 1}, {"do": "swap", "first": 1, "second": 9}])
    assert [a["error"] for a in got[3:]] == ["past", "unknown_room", "unknown_booking", "past", "unknown_room", "past",
                                             "past", "unknown_booking"]


before.exempt_command("now", "its name does not begin with `set_`")
present.exempt_command("now", "it takes no `day` and no `week`")


@present.case("free", "find")
def a_day_left_out_is_the_present_day(run):
    look = {"do": "find", "people": 1, "minutes": 60}
    free = {"do": "free", "room": "blue"}
    got = run([ADD, {"do": "now", "time": 3000}, free, look, {**free, "day": 0}, {**look, "day": 3}])
    assert got[2]["free"] == [{"start": 3000, "end": 4320}]
    assert [got[3]["start"], got[4]["free"], got[5]["start"]] == [3000, [], 4320]


CONFIRM = {"do": "confirm", "booking": 1}


@answers.case("confirm")
def confirm_answers_only_ok(run):
    assert run([ADD, BOOK, CONFIRM, {**CONFIRM, "booking": 2}])[2:] == [
        {"ok": True}, {"ok": False, "error": "unknown_booking"}]


@answers.case("set_confirm")
def set_confirm_answers_exactly_before(run):
    given = {"do": "set_confirm", "minutes": 15}
    assert run([given, {**given, "minutes": 0}]) == [
        {"ok": True, "before": {"minutes": None}}, {"ok": False, "error": "bad_value"}]


@order.case("confirm")
def confirm_tells_unknown_booking_before_past(run):
    got = run([ADD, BOOK, {"do": "now", "time": 600}, {**CONFIRM, "booking": 2}, CONFIRM])
    assert [a["error"] for a in got[3:]] == ["unknown_booking", "past"]


@before.case("set_confirm")
def set_confirm_answers_the_old_minutes(run):
    given = [{"do": "set_confirm", "minutes": m} for m in (10, None, 20, 30)]
    assert [a["before"] for a in run(given)] == [{"minutes": m} for m in (None, 10, None, 20)]


order.exempt_command("set_confirm", "only `bad_value` can apply to it")
before.exempt_command("confirm", "its name does not begin with `set_`")
present.exempt_command("confirm", "it takes no `day` and no `week`")
present.exempt_command("set_confirm", "it takes no `day` and no `week`")


@answers.case("usage")
def usage_answers_exactly_rooms(run):
    assert run([ADD, {"do": "usage", "week": 0}]) [1] == {"ok": True, "rooms": [{"room": "blue", "minutes": 0}]}


@order.case("usage")
def usage_tells_only_bad_value(run):
    got = run([{"do": "usage", "week": -1}, {"do": "usage", "first": 0}])
    assert [a["error"] for a in got] == ["bad_value", "bad_value"]


@present.case("usage")
def usage_takes_a_week_of_at_least_0_or_none(run):
    look = {"do": "usage"}
    bad = [{**look, "week": value} for value in (-1, 1.5, 1.0, "1", None, True)]
    got = run([ADD, BOOK, look, {**look, "week": 1}, {"do": "now", "time": 10080}, look, {**look, "week": 0}, *bad])
    assert [got[i]["rooms"][0]["minutes"] for i in (2, 3, 5, 6)] == [60, 0, 0, 60]
    assert got[7:] == [{"ok": False, "error": "bad_value"}] * len(bad)


before.exempt_command("usage", "its name does not begin with `set_`")


@answers.case("rename_person")
def rename_person_answers_only_ok(run):
    rename = {"do": "rename_person", "person": "ann", "name": "anna"}
    assert run([rename, {"do": "rename_person"}]) == [{"ok": True}, {"ok": False, "error": "bad_value"}]


order.exempt_command("rename_person", "only `bad_value` can apply to it")
before.exempt_command("rename_person", "its name does not begin with `set_`")
present.exempt_command("rename_person", "it takes no `day` and no `week`")


before.exempt_command("plan", "its name does not begin with `set_`")


@answers.case("plan")
def plan_answers_exactly_its_fields(run):
    assert run([ADD, BOOK, {"do": "plan", "day": 0}])[-1] == {"ok": True, "bookings": [
        {"booking": 1, "room": "blue", "start": 540, "end": 600, "person": "ann", "people": 1, "confirmed": False}]}


@order.case("plan")
def plan_refuses_only_bad_values(run):
    got = run([{"do": "plan", "day": -1}, {"do": "plan", "first": 0}, {"do": "plan"}])
    assert got == [{"ok": False, "error": "bad_value"}] * 2 + [{"ok": True, "bookings": []}]


@present.case("plan", "now")
def plan_takes_a_day_of_at_least_0_or_the_present_one(run):
    bad = [{"do": "plan", "day": value} for value in (-1, 1.5, 1.0, "1", None, True)]
    book = {**BOOK, "start": 1500, "end": 1510}
    got = run([ADD, book, {"do": "plan"}, {"do": "now", "time": 1440}, {"do": "plan"}, *bad])[2:]
    assert [got[0]["bookings"], [b["start"] for b in got[2]["bookings"]]] == [[], [1500]]
    assert got[3:] == [{"ok": False, "error": "bad_value"}] * len(bad)
