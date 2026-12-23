from kit import standing, statement

add = statement("add_room", (
    "`add_room` with `room` and `seats` adds a room with that many seats. `seats` must be there and be a whole number (JSON "
    "integer) of at least 1, otherwise `bad_value`. A name already in use is refused with `exists`, whatever its seats."))


def answers_of(run, *commands):
    return [a.get("error", "ok") for a in run(list(commands))]


def made(name):
    return {"do": "add_room", "room": name, "seats": 8}


@add.case()
def a_name_can_be_used_once(run):
    assert answers_of(run, made("blue"), made("blue"), made("Blue"), made("red")) == ["ok", "exists", "ok", "ok"]


@add.case()
def seats_must_be_a_whole_number_of_at_least_one(run):
    bad = [{**made("blue"), "seats": value} for value in (0, -1, 1.5, 8.0, "8", None, True)]
    missing = {"do": "add_room", "room": "blue"}
    assert answers_of(run, *bad, missing, {**made("blue"), "seats": 1}) == ["bad_value"] * 8 + ["ok"]


listing = statement("rooms", (
    "`rooms` only reads and answers with `rooms`, the list of `{\"room\", \"seats\"}` of all rooms."))


@listing.case()
def lists_all_rooms(run):
    assert run([{"do": "rooms"}, made("blue"), {"do": "rooms"}]) == [
        {"ok": True, "rooms": []}, {"ok": True}, {"ok": True, "rooms": [{"room": "blue", "seats": 8}]}]


ordered = standing("room_lists_by_seats", (
    "Every list of rooms in any answer is sorted by seats, the most first, and rooms with equally many seats by name "
    "(by character codes, so `Z` comes before `a`)."))


@ordered.case("rooms")
def rooms_are_sorted_by_seats_then_name(run):
    given = [{**made(name), "seats": seats} for name, seats in (("a", 10), ("c", 2), ("b", 2), ("Z", 2), ("d", 9))]
    got = run([*given, {"do": "rooms"}])[-1]["rooms"]
    assert [r["room"] for r in got] == ["a", "d", "Z", "b", "c"]


for command in ("add_room", "book", "cancel", "book_series", "cancel_series", "move", "bookings", "free", "set_hours", "set_gap",
                "set_quota", "messages"):
    ordered.exempt_command(command, "it answers no list of rooms")


names = standing("made_room_names", (
    "Whenever a command makes a room, blanks (any whitespace) around its name are dropped before anything else, and a name "
    "that is then empty or longer than 12 characters is refused with `bad_value`. Commands that only refer to a room take "
    "the name exactly as given, so a name with blanks around it is `unknown_room` there."))


@names.case("add_room", "bookings")
def blanks_around_a_new_name_are_dropped(run):
    got = answers_of(run, made("  blue\t "), made("blue"), {"do": "bookings", "room": "blue"}, {"do": "bookings", "room": " blue"})
    assert got == ["ok", "exists", "ok", "unknown_room"]


@names.case("add_room")
def empty_and_long_names_are_bad(run):
    got = answers_of(run, made(""), made("   "), made("x" * 13), made("x" * 12), made(" " + "y" * 12 + " "), made("a b"))
    assert got == ["bad_value", "bad_value", "bad_value", "ok", "ok", "ok"]


for command in ("book", "cancel", "book_series", "cancel_series", "move", "bookings", "rooms", "free", "set_hours", "set_gap",
                "set_quota", "messages"):
    names.exempt_command(command, "it makes no room")

ordered.exempt_command("waiting", "it answers no list of rooms")
ordered.exempt_command("cancel_waiting", "it answers no list of rooms")
names.exempt_command("waiting", "it makes no room")
names.exempt_command("cancel_waiting", "it makes no room")

ordered.exempt_command("block", "it answers no list of rooms")
ordered.exempt_command("unblock", "it answers no list of rooms")
ordered.exempt_command("blocks", "it answers no list of rooms")
names.exempt_command("block", "it makes no room")
names.exempt_command("unblock", "it makes no room")
names.exempt_command("blocks", "it makes no room")


def remove(room="blue"):
    return {"do": "remove_room", "room": room}


def on(do, room="blue", **more):
    return {"do": do, "room": room, **more}


def book(start, end, room="blue", person="ann", **more):
    return on("book", room, start=start, end=end, person=person, **more)


removing = statement("remove_room", (
    "`remove_room` with `room` removes that room, so `rooms` no longer lists it; a room that does not exist is `unknown_room`, "
    "and the name is taken exactly as given. All its bookings are cancelled, also those of a series, and their persons are "
    "told (see `messages_about_bookings`); those that started before now are removed too, but without a message. Its waiting requests end without a message (see `unknown_waiting`), and its blocks "
    "end (see `unknown_block`). Every joined room that the room is a part of (see `join`) is removed with it in the same way, "
    "all as one command; removing a joined room leaves its parts. Bookings, waiting requests and blocks of other rooms stay, "
    "also bookings that were moved out of a removed room before. Messages sent earlier stay. Cancelled bookings no longer count for quotas or `minutes`, so waiting "
    "requests of other rooms may now be booked. Quotas and opening hours stay. Numbers of bookings, series, waiting requests "
    "and blocks are never used again."))


@removing.case()
def only_an_existing_room_can_be_removed(run):
    got = answers_of(run, made("blue"), remove(" blue"), remove("Blue"), remove(), remove(), {"do": "rooms"})
    assert got == ["ok", "unknown_room", "unknown_room", "ok", "unknown_room", "ok"]


@removing.case()
def other_rooms_keep_what_they_have_and_numbers_go_on(run):
    move = {"do": "move", "booking": 2, "room": "red", "start": 50, "end": 60}
    got = run([made("blue"), made("red"), book(0, 10), book(20, 30), move, on("block"  , "red", start=100, end=110),
               book(0, 10, "red"), book(0, 10, "red", "bo", wait=True), remove(), {"do": "rooms"}, on("bookings", "red"),
               on("blocks", "red"), on("waiting", "red"), book(200, 210, "red"), on("block", "red", start=300, end=310)])
    assert got[8] == {"ok": True}
    assert got[9]["rooms"] == [{"room": "red", "seats": 8}]
    assert [b["booking"] for b in got[10]["bookings"]] == [3, 2]
    assert [len(got[11]["blocks"]), len(got[12]["waiting"])] == [1, 1]
    assert [got[13]["booking"], got[14]["block"]] == [4, 2]


gone = standing("removed_room_leaves_nothing", (
    "After `remove_room`, until a room of that name is made again, every command treats the name as one never used: a command "
    "that names it is refused with `unknown_room`. A new room of that name has nothing of the old one: its own seats, gap 0, "
    "no bookings, waiting requests or blocks. The same holds for everything later requirements keep for a room."))


@gone.case("add_room", "remove_room", "bookings", "waiting", "blocks", "set_gap", "free")
def a_new_room_of_the_name_starts_empty(run):
    old = [made("blue"), on("set_gap", minutes=30), book(0, 10), book(0, 10, wait=True), on("block", start=100, end=200)]
    look = [on("bookings"), on("waiting"), on("blocks"), on("free"), on("set_gap", minutes=0)]
    got = run([*old, remove(), {**made("blue"), "seats": 2}, *look, {"do": "rooms"}])
    assert got[6] == {"ok": True}
    assert got[7:] == [{"ok": True, "bookings": []}, {"ok": True, "waiting": []}, {"ok": True, "blocks": []},
                       {"ok": True, "free": [{"start": 0, "end": 1440}]}, {"ok": True, "before": {"minutes": 0}},
                       {"ok": True, "rooms": [{"room": "blue", "seats": 2}]}]


@gone.case("remove_room", "book", "book_series", "move", "bookings", "waiting", "blocks", "block", "set_gap", "free")
def a_removed_room_is_unknown(run):
    move = {"do": "move", "booking": 1, "room": "blue", "start": 0, "end": 10}
    naming = [remove(), book(0, 10), book(0, 10, wait=True), {**book(0, 10), "do": "book_series", "every": 1, "times": 2}, move,
              on("bookings"), on("waiting"), on("blocks"), on("block", start=0, end=10), on("set_gap", minutes=1), on("free")]
    got = answers_of(run, made("blue"), made("red"), book(0, 10, "red"), remove(), *naming)
    assert got[4:] == ["unknown_room"] * len(naming)


for command in ("cancel", "cancel_series", "cancel_waiting", "unblock"):
    gone.exempt_command(command, "it names no room; what it names ends with the room (see `remove_room`)")
for command in ("rooms", "messages", "set_hours", "set_quota"):
    gone.exempt_command(command, "it names no room")

ordered.exempt_command("remove_room", "it answers no list of rooms")
names.exempt_command("remove_room", "it makes no room")


ordered.exempt_command("swap", "it answers no list of rooms")
names.exempt_command("swap", "it makes no room")
gone.exempt_command("swap", "it names no room; a removed room has no bookings to swap")


ordered.exempt_command("find", "it answers one room and no list of rooms")
names.exempt_command("find", "it makes no room")


@gone.case("remove_room", "find")
def a_removed_room_is_not_found(run):
    look = {"do": "find", "people": 1, "minutes": 1}
    got = run([made("blue"), remove(), look, made("red"), look])
    assert [got[2]["error"], got[4]["room"]] == ["nothing_free", "red"]


JOIN = {"do": "join", "room": "hall", "parts": ["blue", "red"]}
ordered.exempt_command("join", "it answers no list of rooms")


@names.case("join")
def a_joined_name_is_trimmed_but_parts_are_taken_as_given(run):
    spaced = {**JOIN, "parts": ["blue", " red"]}
    got = answers_of(run, made("blue"), made("red"), spaced, {**JOIN, "room": " "}, {**JOIN, "room": "x" * 13},
                     {**JOIN, "room": " hall "}, on("bookings", "hall"))
    assert got[2:] == ["unknown_room", "bad_value", "bad_value", "ok", "ok"]


@gone.case("join", "remove_room", "bookings", "free")
def a_removed_part_and_its_joined_room_are_unknown_and_start_empty(run):
    got = run([made("blue"), made("red"), JOIN, on("set_gap", "hall", minutes=5), book(0, 10, "hall"), remove(),
               on("bookings", "hall"), JOIN, made("blue"), JOIN, on("bookings", "hall"), on("set_gap", "hall", minutes=0),
               on("free", "hall")])
    assert [got[6]["error"], got[7]["error"]] == ["unknown_room"] * 2
    assert [got[10]["bookings"], got[11]["before"], got[12]["free"]] == [[], {"minutes": 0}, [{"start": 0, "end": 1440}]]


ordered.exempt_command("now", "it answers no list of rooms")
names.exempt_command("now", "it makes no room")
gone.exempt_command("now", "it names no room")


ordered.exempt_command("confirm", "it answers no list of rooms")
ordered.exempt_command("set_confirm", "it answers no list of rooms")


names.exempt_command("confirm", "it makes no room")
names.exempt_command("set_confirm", "it makes no room")


gone.exempt_command("confirm", "it names no room")
gone.exempt_command("set_confirm", "it names no room")


@ordered.case("usage")
def usage_lists_rooms_by_seats_then_name(run):
    given = [{**made(name), "seats": seats} for name, seats in (("b", 2), ("Z", 2), ("a", 10))]
    got = run([*given, {"do": "usage"}])[-1]["rooms"]
    assert [r["room"] for r in got] == ["a", "Z", "b"]


names.exempt_command("usage", "it makes no room")


@gone.case("remove_room", "usage")
def a_removed_room_has_no_usage_and_a_new_one_starts_at_zero(run):
    look = {"do": "usage"}
    got = run([made("blue"), made("red"), JOIN, book(0, 10, "hall"), book(20, 30), remove(), look, made("blue"), look])
    assert got[6]["rooms"] == [{"room": "red", "minutes": 0}]
    assert got[8]["rooms"] == [{"room": "blue", "minutes": 0}, {"room": "red", "minutes": 0}]


ordered.exempt_command("rename_person", "it answers with no list of rooms")
names.exempt_command("rename_person", "it makes no room")
gone.exempt_command("rename_person", "it names no room")


names.exempt_command("plan", "it makes no room")


@ordered.case("plan")
def bookings_of_the_same_start_follow_the_order_of_rooms(run):
    rooms = (("c", 2), ("b", 2), ("Z", 2), ("d", 9))
    given = [{**made(name), "seats": seats} for name, seats in rooms]
    book = [{"do": "book", "room": name, "start": 0, "end": 10, "person": "ann"} for name, _ in rooms]
    got = run([*given, *book, {"do": "plan", "day": 0}])[-1]["bookings"]
    assert [b["room"] for b in got] == ["d", "Z", "b", "c"]


@gone.case("plan", "remove_room", "add_room")
def the_plan_holds_nothing_of_a_removed_room(run):
    plan = {"do": "plan", "day": 0}
    got = run([made("blue"), book(0, 10), remove(), plan, made("blue"), plan])
    assert got[3] == got[5] == {"ok": True, "bookings": []}
