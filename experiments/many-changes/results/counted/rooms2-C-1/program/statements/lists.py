from kit import standing

first = standing("first_limits_lists", (
    "Every command that only reads and whose answer has a list can carry `first`, a whole number (JSON integer) of at least 1, "
    "otherwise `bad_value`: the list then holds only its first so many entries (all, when there are fewer), and all else in "
    "the answer stays the same. Without `first` the whole list is answered."))


@first.case("bookings")
def first_cuts_the_list_of_bookings(run):
    book = [{"do": "book", "room": "blue", "start": s, "end": s + 1, "person": "ann"} for s in (30, 10, 20)]
    ask = [{"do": "bookings", "room": "blue", **more} for more in ({}, {"first": 1}, {"first": 2}, {"first": 9})]
    whole, one, two, nine = run([{"do": "add_room", "room": "blue", "seats": 8}, *book, *ask])[-4:]
    assert [b["start"] for b in whole["bookings"]] == [10, 20, 30]
    assert [one, two, nine] == [{"ok": True, "bookings": whole["bookings"][:n]} for n in (1, 2, 3)]


@first.case("bookings")
def other_values_of_first_are_bad(run):
    ask = [{"do": "bookings", "room": "blue", "first": value} for value in (0, -1, 1.5, 1.0, "1", None)]
    assert run([{"do": "add_room", "room": "blue", "seats": 8}, *ask])[1:] == [{"ok": False, "error": "bad_value"}] * len(ask)


@first.case("rooms")
def first_cuts_the_list_of_rooms(run):
    add = [{"do": "add_room", "room": name, "seats": seats} for name, seats in (("big", 9), ("small", 1))]
    got = run([*add, {"do": "rooms", "first": 1}, {"do": "rooms", "first": 0}])[-2:]
    assert got == [{"ok": True, "rooms": [{"room": "big", "seats": 9}]}, {"ok": False, "error": "bad_value"}]


@first.case("free")
def first_cuts_the_list_of_free_times(run):
    given = [{"do": "add_room", "room": "blue", "seats": 8}, {"do": "book", "room": "blue", "start": 10, "end": 20, "person": "ann"}]
    got = run([*given, {"do": "free", "room": "blue", "first": 1}, {"do": "free", "room": "blue", "first": 0}])[-2:]
    assert got == [{"ok": True, "free": [{"start": 0, "end": 10}]}, {"ok": False, "error": "bad_value"}]


@first.case("messages")
def first_cuts_the_list_of_messages(run):
    given = [{"do": "add_room", "room": "blue", "seats": 8}, {"do": "book", "room": "blue", "start": 10, "end": 20, "person": "ann"},
             {"do": "cancel", "booking": 1}]
    ask = {"do": "messages", "person": "ann"}
    got = run([*given, {**ask, "first": 1}, {**ask, "first": 0}])[-2:]
    assert got == [{"ok": True, "messages": [{"kind": "booked", "booking": 1, "room": "blue", "start": 10, "end": 20}]},
                   {"ok": False, "error": "bad_value"}]


for command in ("add_room", "book", "cancel", "book_series", "cancel_series", "move", "set_hours", "set_gap", "set_quota"):
    first.exempt_command(command, "it does not only read and answers no list")

highest = standing("numbered_lists_highest_first", (
    "A list of things that have a number begins with the highest number, unless the requirement of that list names another "
    "order."))

highest.exempt_command("bookings", "its requirement names another order: sorted by `start`")
highest.exempt_command("messages", "its requirement names another order: oldest first")
highest.exempt_command("rooms", "rooms have no number, and their requirement names another order: most seats first, then name")
highest.exempt_command("free", "stretches have no number, and their requirement names another order: earliest first")
highest.exempt_command("book_series", "its requirement names another order: the order of time")
for command in ("add_room", "book", "cancel", "cancel_series", "move", "set_hours", "set_gap", "set_quota"):
    highest.exempt_command(command, "it answers no list")

first.exempt_command("cancel_waiting", "it does not only read and answers no list")
highest.exempt_command("cancel_waiting", "it answers no list")


@first.case("waiting")
def first_cuts_the_list_of_waiting_requests(run):
    book = {"do": "book", "room": "blue", "start": 0, "end": 10, "person": "ann", "wait": True}
    ask = {"do": "waiting", "room": "blue"}
    got = run([{"do": "add_room", "room": "blue", "seats": 8}, book, book, book, {**ask, "first": 1}, {**ask, "first": 0}])[-2:]
    assert [w["waiting"] for w in got[0]["waiting"]] == [2]
    assert got[1] == {"ok": False, "error": "bad_value"}


@highest.case("waiting")
def waiting_requests_are_listed_highest_number_first(run):
    book = {"do": "book", "room": "blue", "start": 0, "end": 100, "person": "ann", "wait": True}
    later = [{**book, "start": start, "end": start + 1} for start in (50, 10, 30)]
    got = run([{"do": "add_room", "room": "blue", "seats": 8}, book, *later, {"do": "waiting", "room": "blue"}])[-1]
    assert [w["waiting"] for w in got["waiting"]] == [3, 2, 1]


@first.case("blocks")
def first_cuts_the_list_of_blocks(run):
    block = {"do": "block", "room": "blue", "start": 0, "end": 10}
    ask = {"do": "blocks", "room": "blue"}
    got = run([{"do": "add_room", "room": "blue", "seats": 8}, block, block, {**ask, "first": 1}, {**ask, "first": 0}])[-2:]
    assert got == [{"ok": True, "blocks": [{"block": 2, "start": 0, "end": 10}]}, {"ok": False, "error": "bad_value"}]


@highest.case("blocks")
def blocks_are_listed_highest_number_first(run):
    blocks = [{"do": "block", "room": "blue", "start": start, "end": start + 1} for start in (50, 10, 30)]
    got = run([{"do": "add_room", "room": "blue", "seats": 8}, *blocks, {"do": "blocks", "room": "blue"}])[-1]
    assert [b["block"] for b in got["blocks"]] == [3, 2, 1]


first.exempt_command("block", "it does not only read and answers no list")
first.exempt_command("unblock", "it does not only read and answers no list")
highest.exempt_command("block", "it answers no list")
highest.exempt_command("unblock", "it answers no list")
first.exempt_command("remove_room", "it does not only read and answers no list")
highest.exempt_command("remove_room", "it answers no list")


first.exempt_command("swap", "it does not only read and answers no list")
highest.exempt_command("swap", "it answers no list")


first.exempt_command("find", "it answers no list")
highest.exempt_command("find", "it answers no list")


first.exempt_command("join", "it does not only read and answers no list")
highest.exempt_command("join", "it answers no list")


first.exempt_command("now", "it does not only read and answers no list")
highest.exempt_command("now", "it answers no list")


first.exempt_command("confirm", "it answers no list")
first.exempt_command("set_confirm", "it answers no list")
highest.exempt_command("confirm", "it answers no list")
highest.exempt_command("set_confirm", "it answers no list")


@first.case("usage")
def first_cuts_the_list_of_usage(run):
    add = [{"do": "add_room", "room": name, "seats": seats} for name, seats in (("big", 9), ("small", 1))]
    got = run([*add, {"do": "usage", "first": 1}, {"do": "usage", "first": 0}])[-2:]
    assert got == [{"ok": True, "rooms": [{"room": "big", "minutes": 0}]}, {"ok": False, "error": "bad_value"}]


highest.exempt_command("usage", "rooms have no number, and lists of rooms have another order: most seats first, then name")


first.exempt_command("rename_person", "it answers with no list")
highest.exempt_command("rename_person", "it answers with no list")


highest.exempt_command("plan", "its requirement names another order: by `start`, then the order of lists of rooms")


@first.case("plan")
def first_cuts_the_plan(run):
    book = [{"do": "book", "room": "blue", "start": s, "end": s + 1, "person": "ann"} for s in (30, 10)]
    ask = {"do": "plan", "day": 0}
    got = run([{"do": "add_room", "room": "blue", "seats": 8}, *book, ask, {**ask, "first": 1}, {**ask, "first": 0}])[-3:]
    assert got[1] == {"ok": True, "bookings": got[0]["bookings"][:1]}
    assert [got[1]["bookings"][0]["booking"], got[2]] == [2, {"ok": False, "error": "bad_value"}]
