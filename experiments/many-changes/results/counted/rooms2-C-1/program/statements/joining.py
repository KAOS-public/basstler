from kit import standing, statement

BLUE = {"do": "add_room", "room": "blue", "seats": 8}
RED = {"do": "add_room", "room": "red", "seats": 2}
GREEN = {"do": "add_room", "room": "green", "seats": 3}
ROOMS = [BLUE, RED, GREEN]


def join(room="hall", *parts):
    return {"do": "join", "room": room, "parts": list(parts or ("blue", "red"))}


def on(do, room, **more):
    return {"do": do, "room": room, **more}


def book(start, end, room="blue", person="ann", **more):
    return on("book", room, start=start, end=end, person=person, **more)


def block(start, end, room="blue"):
    return on("block", room, start=start, end=end)


def outcomes(run, *commands):
    return [a.get("error", "ok") for a in run(list(commands))]


joining = statement("join", (
    "`join` with `room` and `parts`, a list of room names, adds a room that consists of those rooms, with the wall between them "
    "opened. It answers with nothing but `ok`. The new room is a room like any other (listed by `rooms`, booked, blocked, "
    "given a gap, found, removed); its seats are the sum of the seats of its different parts and its gap is 0. `room` is a new "
    "name (see `made_room_names`), a name in use is `exists`. `parts` must be there and be a JSON list of strings with at "
    "least two different ones, otherwise `bad_value`; a name listed twice counts once. A part is taken exactly as given. A "
    "part that is itself a joined room is `bad_value`, also when another part does not exist; otherwise a part that does not "
    "exist is `unknown_room`. A room may be a part of several joined rooms. Bookings, waiting requests, blocks and gaps of "
    "the parts stay as they are."))


@joining.case()
def the_seats_are_summed_and_a_part_counts_once(run):
    got = run([*ROOMS, join("hall", "blue", "red", "blue"), {"do": "rooms"}, book(0, 10, "hall", people=10),
               book(0, 10, "hall", people=11)])
    assert got[3] == {"ok": True}
    assert got[4]["rooms"] == [{"room": "hall", "seats": 10}, {"room": "blue", "seats": 8},
                               {"room": "green", "seats": 3}, {"room": "red", "seats": 2}]
    assert [got[5]["booking"], got[6]["error"]] == [1, "too_small"]


@joining.case()
def bad_parts_are_refused(run):
    values = (None, "blue", 2, {"blue": 1, "red": 2}, [], ["blue"], ["blue", "blue"], ["blue", 1], ["blue", ["red"]])
    bad = [{**join(), "parts": value} for value in values] + [{"do": "join", "room": "hall"}]
    assert outcomes(run, *ROOMS, *bad)[3:] == ["bad_value"] * len(bad)


@joining.case()
def a_joined_room_is_no_part_but_a_room_can_be_part_of_two(run):
    got = outcomes(run, *ROOMS, join(), join("big", "hall", "green"), join("other", "red", "green"), join("x", "red", "no"))
    assert got[3:] == ["ok", "bad_value", "ok", "unknown_room"]


way = standing("rooms_in_each_others_way", (
    "Whoever uses a joined room (see `join`) uses its parts, and the other way round. Two rooms are in each other's way when "
    "they are the same, when one is a part of the other, or when they have a part in common; so two parts of one joined room "
    "are not in each other's way. A booking or a block in one room counts for all rooms in its way: nothing overlapping can be "
    "booked there (`taken` or `blocked`), also when the booking or block is older than the joined room, and a new block also "
    "cancels the overlapping bookings of those rooms (except those that started before now). Between bookings of two different rooms in each other's way the larger "
    "of their two gaps is kept, and so between a booking and a block of two such rooms. How many minutes a room is booked is counted differently (see `usage`). `bookings`, `waiting` and `blocks` still list only what was booked for exactly the room asked "
    "about."))

START = [*ROOMS, join(), join("other", "red", "green")]


@way.case("join", "book")
def bookings_count_for_rooms_that_share_a_part(run):
    got = outcomes(run, *ROOMS, book(0, 10), join(), join("other", "red", "green"), book(0, 10, "hall"), book(0, 10, "red"),
                   book(0, 10, "green"), book(20, 30, "hall"), book(20, 30), book(20, 30, "red"), book(20, 30, "other"),
                   book(20, 30, "green"))
    assert got[6:] == ["taken", "ok", "ok", "ok", "taken", "taken", "taken", "ok"]
    got = outcomes(run, *START, book(0, 10, "hall"), book(0, 10, "other"), book(0, 10, "green"))
    assert got[5:] == ["ok", "taken", "ok"]


@way.case("book", "set_gap")
def the_larger_gap_holds_between_different_rooms(run):
    for small, large in (("blue", "hall"), ("hall", "blue")):
        got = outcomes(run, *START, on("set_gap", small, minutes=5), on("set_gap", large, minutes=20), book(100, 200, small),
                       book(219, 230, large), book(70, 81, large), book(220, 230, large), book(70, 80, large))
        assert got[8:] == ["taken", "taken", "ok", "ok"]


@way.case("block", "blocks", "bookings", "book")
def a_block_counts_for_all_rooms_in_its_way(run):
    given = [book(0, 10, "hall"), book(0, 10, "green"), book(20, 30, "other"), book(40, 50)]
    got = run([*START, *given, block(0, 100, "red"), on("bookings", "hall"), on("bookings", "other"), on("bookings", "blue"),
               on("bookings", "green"), on("blocks", "hall"), book(50, 60, "hall"), book(60, 70, "other"), book(60, 70)])
    assert [len(a["bookings"]) for a in got[10:14]] == [0, 0, 1, 1]
    assert [got[14]["blocks"], got[15]["error"], got[16]["error"], got[17]["ok"]] == [[], "blocked", "blocked", True]


@way.case("book_series", "move", "swap")
def placing_in_other_ways_counts_them_too(run):
    series = {**book(0, 10, "hall"), "do": "book_series", "every": 1, "times": 2}
    move = {"do": "move", "booking": 2, "room": "hall", "start": 0, "end": 10}
    got = outcomes(run, *START, book(0, 10), book(100, 110, "green"), series, move, block(500, 600, "red"),
                   {**move, "start": 500, "end": 510})
    assert got[7:] == ["taken", "taken", "ok", "blocked"]
    swap = {"do": "swap", "first": 2, "second": 3}
    got = outcomes(run, *START, book(0, 10), book(0, 10, "green"), book(100, 110, "red"), swap)
    assert got[-1] == "ok"
    got = outcomes(run, *START, book(0, 10, "green"), book(100, 110, "red"), book(100, 110, "green"),
                   {"do": "swap", "first": 1, "second": 2})
    assert got[-1] == "ok"
    got = outcomes(run, *START, book(0, 10), book(12, 20, "hall"), on("set_gap", "hall", minutes=5),
                   {"do": "swap", "first": 1, "second": 2})
    assert got[-1] == "taken"


@way.case("free", "find")
def free_and_find_see_the_rooms_in_the_way(run):
    got = run([*START, book(0, 1000), block(1000, 1200, "green"), on("free", "hall"), on("free", "other"),
               {"do": "find", "people": 9, "minutes": 60}])
    assert got[7]["free"] == [{"start": 1000, "end": 1440}]
    assert got[8]["free"] == [{"start": 0, "end": 1000}, {"start": 1200, "end": 1440}]
    assert got[9] == {"ok": True, "room": "hall", "start": 1000}


@way.case("book", "waiting", "cancel", "messages")
def a_request_waits_for_rooms_in_the_way_and_is_listed_only_for_its_own(run):
    got = run([*START, book(0, 10), book(0, 10, "hall", "bo", wait=True), on("waiting", "blue"), on("waiting", "hall"),
               {"do": "cancel", "booking": 1}, on("bookings", "hall"), {"do": "messages", "person": "bo"}])
    assert [got[7]["waiting"], len(got[8]["waiting"])] == [[], 1]
    assert [b["person"] for b in got[10]["bookings"]] == ["bo"]


@way.case("remove_room", "bookings", "rooms", "waiting", "blocks", "messages")
def removing_a_part_removes_its_joined_rooms(run):
    given = [book(0, 10, "hall"), book(20, 30), book(40, 50, "green"), book(60, 70, "other"),
             book(60, 70, "green", "bo", wait=True), block(100, 110, "hall")]
    got = run([*START, *given, on("remove_room", "blue"), {"do": "rooms"}, {"do": "messages", "person": "ann"},
               {"do": "unblock", "block": 1}, on("bookings", "other"), on("waiting", "green"), on("blocks", "other")])
    assert [r["room"] for r in got[12]["rooms"]] == ["other", "green", "red"]
    assert [(m["kind"], m["booking"]) for m in got[13]["messages"]][4:] == [("cancelled", 1), ("cancelled", 2)]
    assert got[14]["error"] == "unknown_block"
    assert [len(got[15]["bookings"]), len(got[16]["waiting"]), got[17]["blocks"]] == [1, 1, []]


@way.case("remove_room", "rooms")
def removing_a_joined_room_leaves_its_parts_and_frees_them(run):
    got = run([*START, book(0, 10, "hall"), on("remove_room", "hall"), {"do": "rooms"}, book(0, 10), book(0, 10, "red")])
    assert [r["room"] for r in got[7]["rooms"]] == ["blue", "other", "green", "red"]
    assert [got[8]["ok"], got[9]["ok"]] == [True, True]


@way.case("cancel_series", "unblock", "cancel_waiting")
def what_is_ended_no_longer_counts(run):
    series = {**book(0, 10, "hall"), "do": "book_series", "every": 1, "times": 1}
    got = outcomes(run, *START, series, {"do": "cancel_series", "series": 1}, block(20, 30, "hall"), {"do": "unblock", "block": 1},
                   book(0, 30), book(0, 30, "hall", wait=True), {"do": "cancel_waiting", "waiting": 1},
                   {"do": "cancel", "booking": 2}, book(0, 30, "red"))
    assert got[5:] == ["ok"] * 9


way.exempt_command("add_room", "a room made by it is part of no joined room, so it is in no other room's way")
way.exempt_command("set_hours", "the hours are the same for all rooms")
way.exempt_command("set_quota", "a quota is about a person, whatever the rooms")


way.exempt_command("now", "the time is the same for all rooms")


way.exempt_command("confirm", "it makes no booking or block, and is the same for all rooms")
way.exempt_command("set_confirm", "it makes no booking or block, and is the same for all rooms")


@way.case("join", "book", "usage")
def usage_counts_a_joined_booking_for_its_parts_only(run):
    got = run([*ROOMS, join(), book(0, 10, "hall"), book(20, 25), {"do": "usage"}])[-1]["rooms"]
    assert {r["room"]: r["minutes"] for r in got} == {"hall": 10, "blue": 15, "green": 0, "red": 10}


way.exempt_command("rename_person", "it puts no booking or block in any room")


@way.case("join", "book", "plan")
def the_plan_lists_a_booking_of_a_joined_room_once(run):
    got = run([*START, book(0, 10, "hall"), {"do": "plan", "day": 0}])[-1]["bookings"]
    assert [(b["booking"], b["room"]) for b in got] == [(1, "hall")]
