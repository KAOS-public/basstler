from kit import standing, statement

ADD = {"do": "add_room", "room": "blue", "seats": 8}
LIST = {"do": "bookings", "room": "blue"}
WAITING = {"do": "waiting", "room": "blue"}


def book(start, end, person="ann", **more):
    return {"do": "book", "room": "blue", "start": start, "end": end, "person": person, **more}


def wait(start, end, person="bo", **more):
    return book(start, end, person, wait=True, **more)


def numbers(answer):
    return [w["waiting"] for w in answer["waiting"]]


def booked(answer):
    return [(b["booking"], b["start"], b["person"]) for b in answer["bookings"]]


requests = statement("waiting_requests", (
    "`book` can carry `wait`, `true` or `false` (JSON booleans), otherwise `bad_value`; left out it is `false`. When a booking "
    "with `wait` true would be refused with `taken`, it is instead accepted as a waiting request for that room, time, person "
    "and `people`, and answers with only `waiting`, its number: accepted waiting requests are numbered 1, 2, 3, ..., apart "
    "from the booking numbers, and a number is never used again. It takes no booking number, no time, nothing of a quota and "
    "sends no message. Every other error refuses it as without `wait`. A booking that can be made is made as without `wait`. "
    "Only `book` has `wait`; other commands ignore it."))


@requests.case()
def only_a_taken_booking_waits(run):
    hours = {"do": "set_hours", "open": 0, "close": 1000}
    quota = {"do": "set_quota", "person": "cy", "minutes": 5}
    got = run([ADD, hours, quota, wait(0, 10), wait(0, 10), wait(5, 15), wait(0, 10, people=9), wait(995, 1001),
               wait(0, 10, "cy"), {**wait(0, 10), "room": "red"}, book(0, 10, wait=False), book(20, 30)])
    assert [got[3]["booking"], got[4], got[5]] == [1, {"ok": True, "waiting": 1}, {"ok": True, "waiting": 2}]
    assert [a["error"] for a in got[6:11]] == ["too_small", "outside_hours", "over_quota", "unknown_room", "taken"]
    assert got[11]["booking"] == 2


@requests.case()
def other_values_of_wait_are_bad(run):
    got = run([ADD, *[book(0, 10, wait=value) for value in (0, 1, "true", None)]])
    assert got[1:] == [{"ok": False, "error": "bad_value"}] * 4


@requests.case()
def a_series_does_not_wait(run):
    series = {**wait(0, 10), "do": "book_series", "every": 1, "times": 2}
    got = run([ADD, book(0, 10), series, WAITING])
    assert [got[2]["error"], got[3]["waiting"]] == ["taken", []]


listing = statement("waiting", (
    "`waiting` with `room` only reads and answers with `waiting`, the list of `{\"waiting\", \"start\", \"end\", \"person\", "
    "\"people\"}` of the waiting requests for that room that have not ended, highest number first (see "
    "`numbered_lists_highest_first`). A room that does not exist is `unknown_room`."))


@listing.case()
def lists_the_requests_of_the_room(run):
    red = {"do": "add_room", "room": "red", "seats": 8}
    got = run([ADD, red, book(0, 100), {**book(0, 100), "room": "red"}, wait(10, 20, people=3), {**wait(0, 5), "room": "red"},
               wait(30, 40, "cy"), WAITING, {**WAITING, "room": "green"}])
    assert got[7] == {"ok": True, "waiting": [{"waiting": 3, "start": 30, "end": 40, "person": "cy", "people": 1},
                                              {"waiting": 1, "start": 10, "end": 20, "person": "bo", "people": 3}]}
    assert got[8] == {"ok": False, "error": "unknown_room"}


cancelling = standing("unknown_waiting", (
    "`cancel_waiting` with `waiting` ends the waiting request of that number. A command that names a waiting request refuses "
    "one that does not exist or has ended (cancelled, booked, its room removed, see `remove_room`, or its `start` before now, see `past_waiting_requests_end`) with `unknown_waiting`; so is any value that is not a JSON "
    "integer."))


@cancelling.case("cancel_waiting")
def a_request_can_be_ended_once(run):
    end = [{"do": "cancel_waiting", "waiting": value} for value in (True, 1.0, "1", None, [1], 0, 2, 1, 1)]
    got = run([ADD, book(0, 10), wait(0, 10), *end, {"do": "cancel", "booking": 1}, LIST])
    assert [a.get("error") for a in got[3:10]] == ["unknown_waiting"] * 7
    assert [got[10], got[11]["error"]] == [{"ok": True}, "unknown_waiting"]
    assert got[13]["bookings"] == []


@cancelling.case("cancel_waiting")
def a_booked_request_has_ended(run):
    got = run([ADD, book(0, 10), wait(0, 10), {"do": "cancel", "booking": 1}, {"do": "cancel_waiting", "waiting": 1}])
    assert got[-1] == {"ok": False, "error": "unknown_waiting"}


for command in ("add_room", "book", "cancel", "book_series", "cancel_series", "move", "bookings", "rooms", "free", "set_hours",
                "set_gap", "set_quota", "messages", "waiting"):
    cancelling.exempt_command(command, "it names no waiting request")


tried = standing("waiting_requests_are_tried", (
    "After every accepted command, whatever it was, all waiting requests are tried once, in the order of their numbers, lowest "
    "first. Each that can then be booked under all rules of `book`, given the bookings made before it in this pass, becomes a "
    "normal booking with the next booking number, outside any series, and ends as a waiting request; its person is told as of "
    "any new booking (see `messages_about_bookings`), with the messages of the command, in the order of booking numbers. The "
    "others keep waiting. The answer of the command does not mention this and shows the state before it. Refused commands try "
    "nothing."))


@tried.case("cancel", "messages")
def a_freed_time_goes_to_the_lowest_number_that_fits(run):
    cancel = {"do": "cancel", "booking": 1}
    got = run([ADD, book(0, 100), wait(0, 60, "bo"), wait(30, 90, "cy"), wait(60, 100, "bo"), cancel, LIST, WAITING,
               {"do": "messages", "person": "bo"}])
    assert got[5] == {"ok": True}
    assert booked(got[6]) == [(2, 0, "bo"), (3, 60, "bo")]
    assert numbers(got[7]) == [2]
    assert [(m["kind"], m["booking"]) for m in got[8]["messages"]] == [("booked", 2), ("booked", 3)]


@tried.case("move")
def a_move_frees_time_and_does_not_count_the_new_booking(run):
    move = {"do": "move", "booking": 1, "room": "blue", "start": 200, "end": 210}
    got = run([ADD, book(0, 100), wait(0, 50, "ann"), move, LIST])
    assert got[3] == {"ok": True, "minutes": 10}
    assert booked(got[4]) == [(2, 0, "ann"), (1, 200, "ann")]


@tried.case("cancel_series")
def a_cancelled_series_frees_time(run):
    series = {**book(0, 10), "do": "book_series", "every": 1, "times": 2}
    got = run([ADD, series, wait(1440, 1450), {"do": "cancel_series", "series": 1}, LIST])
    assert [got[3], booked(got[4])] == [{"ok": True, "cancelled": 2}, [(3, 1440, "bo")]]


@tried.case("set_gap")
def a_smaller_gap_lets_a_request_in(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 10}
    got = run([ADD, gap, book(0, 10), wait(15, 20), {**gap, "minutes": 5}, LIST])
    assert booked(got[-1]) == [(1, 0, "ann"), (2, 15, "bo")]


@tried.case("set_hours", "set_quota")
def a_request_waits_until_all_rules_allow_it(run):
    def hours(close):
        return {"do": "set_hours", "open": 0, "close": close}

    def quota(minutes):
        return {"do": "set_quota", "person": "bo", "minutes": minutes}

    got = run([ADD, book(0, 100), wait(50, 60), hours(40), {"do": "cancel", "booking": 1}, WAITING, quota(5), hours(1440),
               WAITING, quota(None), LIST])
    assert [numbers(got[5]), numbers(got[8])] == [[1], [1]]
    assert booked(got[10]) == [(2, 50, "bo")]


for command in ("add_room", "book", "book_series"):
    tried.exempt_command(command, "it only adds a room or bookings, which lets no waiting request be booked")
for command in ("bookings", "rooms", "free", "messages", "waiting"):
    tried.exempt_command(command, "it only reads, which lets no waiting request be booked")
tried.exempt_command("cancel_waiting", "it frees no time and changes no rule, so no other request can then be booked")


def block(start, end):
    return {"do": "block", "room": "blue", "start": start, "end": end}


@tried.case("block")
def a_booking_cancelled_by_a_block_frees_the_time_outside_it(run):
    got = run([ADD, book(0, 100), wait(0, 40), wait(50, 90), block(40, 60), LIST, WAITING])
    assert [booked(got[5]), numbers(got[6])] == [[(2, 0, "bo")], [2]]


@tried.case("unblock")
def an_ended_block_lets_a_request_in(run):
    got = run([ADD, book(0, 100), wait(0, 60), block(40, 50), WAITING, {"do": "unblock", "block": 1}, LIST])
    assert [numbers(got[4]), booked(got[6])] == [[1], [(2, 0, "bo")]]


tried.exempt_command("blocks", "it only reads, which lets no waiting request be booked")
cancelling.exempt_command("block", "it names no waiting request")
cancelling.exempt_command("unblock", "it names no waiting request")
cancelling.exempt_command("blocks", "it names no waiting request")


@cancelling.case("cancel_waiting")
def the_requests_of_a_removed_room_have_ended(run):
    remove = {"do": "remove_room", "room": "blue"}
    got = run([ADD, book(0, 10), wait(0, 10), remove, {"do": "cancel_waiting", "waiting": 1}, ADD, WAITING, LIST])
    assert got[4] == {"ok": False, "error": "unknown_waiting"}
    assert [got[6]["waiting"], got[7]["bookings"]] == [[], []]


cancelling.exempt_command("remove_room", "it names no waiting request")


@tried.case("remove_room")
def a_removed_room_frees_quota_for_requests_elsewhere(run):
    red = {"do": "add_room", "room": "red", "seats": 8}
    taken = {**book(0, 10, "cy"), "room": "red"}
    elsewhere = {**wait(0, 10), "room": "red"}
    quota = {"do": "set_quota", "person": "bo", "minutes": 10}
    got = run([ADD, red, taken, elsewhere, book(100, 110, "bo"), quota, {"do": "cancel", "booking": 1},
               {**LIST, "room": "red"}, {"do": "remove_room", "room": "blue"}, {**LIST, "room": "red"}])
    assert [booked(got[7]), booked(got[9])] == [[], [(3, 0, "bo")]]


@tried.case("swap")
def a_swap_that_shortens_a_booking_leaves_quota_for_a_request(run):
    quota = {"do": "set_quota", "person": "bo", "minutes": 60}
    swap = {"do": "swap", "first": 2, "second": 3}
    got = run([ADD, book(0, 10), book(100, 160, "bo"), book(200, 210), wait(0, 10), quota, {"do": "cancel", "booking": 1},
               WAITING, swap, LIST])
    assert numbers(got[7]) == [1]
    assert booked(got[9]) == [(4, 0, "bo"), (3, 100, "ann"), (2, 200, "bo")]


cancelling.exempt_command("swap", "it names no waiting request")


cancelling.exempt_command("find", "it names no waiting request")
tried.exempt_command("find", "it only reads, which lets no waiting request be booked")


cancelling.exempt_command("join", "it names no waiting request")
tried.exempt_command("join", "it only adds a room without bookings, which lets no waiting request be booked")


cancelling.exempt_command("now", "it names no waiting request")
@tried.case("now")
def a_booking_not_confirmed_in_time_leaves_it_to_a_request(run):
    given = [{"do": "set_confirm", "minutes": 100}, book(50, 60), wait(50, 60)]
    got = run([ADD, *given, {"do": "now", "time": 0}, LIST, {"do": "now", "time": 0}, LIST])
    assert booked(got[5]) == [(2, 50, "bo")]
    assert booked(got[7]) == []


tried.exempt_command("confirm", "it frees no time and changes no rule, so no request can then be booked")
cancelling.exempt_command("confirm", "it names no waiting request")
cancelling.exempt_command("set_confirm", "it names no waiting request")
tried.exempt_command("set_confirm", "it cancels nothing itself; only `now` does")

cancelling.exempt_command("usage", "it names no waiting request")

tried.exempt_command("usage", "it only reads, which lets no waiting request be booked")


cancelling.exempt_command("rename_person", "it names no waiting request")


@tried.case("rename_person", "set_quota", "book", "waiting", "messages")
def the_quota_of_the_new_name_can_let_a_renamed_request_be_booked(run):
    given = [{"do": "add_room", "room": "blue", "seats": 8}, book(0, 10, "cy"), wait(0, 10),
             {"do": "set_quota", "person": "bo", "minutes": 0}, {"do": "cancel", "booking": 1},
             {"do": "set_quota", "person": "bob", "minutes": 10}]
    got = run([*given, {"do": "rename_person", "person": "bo", "name": "bob"}, {"do": "waiting", "room": "blue"},
               {"do": "messages", "person": "bob"}])
    assert got[-3:-1] == [{"ok": True}, {"ok": True, "waiting": []}]
    assert [m["kind"] for m in got[-1]["messages"]] == ["booked"]


cancelling.exempt_command("plan", "it names no waiting request")
tried.exempt_command("plan", "it only reads, which lets no waiting request be booked")
