from kit import standing, statement
from shared import PLAN
from shared import JOIN, JOINED, RED

from shared import ADD, BOOK, LIST, OK, ROOMS, USAGE, refused

adding = statement(
    "add_room",
    "`add_room` adds the room `room`. A name already in use (compared after blanks are dropped, upper and lower case "
    "differ) is refused with `exists`.",
)


@adding.case()
def a_name_is_used_once(run):
    answers = run([ADD, ADD, {**ADD, "room": " blue "}, {**ADD, "room": "Blue"}])
    assert answers == [OK, refused("exists"), refused("exists"), OK]


names = standing(
    "made_room_names",
    "Whenever a command makes a room, whitespace around its name (spaces, tabs, line breaks) is dropped, and a name that "
    "is then empty or longer than 12 characters is `bad_value`. Blanks inside the name stay and count.",
)


@names.case("add_room")
def add_room_trims_and_limits(run):
    listed = {"ok": True, "bookings": []}
    assert run([{**ADD, "room": " \tblue  "}, LIST]) == [OK, listed]
    given = ["", "   ", "a" * 13, "  " + "a" * 12 + "  ", "a b"]
    bad = refused("bad_value")
    assert run([{**ADD, "room": name} for name in given]) == [bad, bad, bad, OK, OK]


for command in ("book", "move", "cancel", "bookings", "rooms", "set_hours", "set_gap", "set_quota", "free", "messages", "book_series", "cancel_series", "waiting", "cancel_waiting"):
    names.exempt_command(command, "it makes no room")

lookup = statement(
    "room_lookup",
    "A command that names an existing room takes the name exactly as given, without dropping blanks. A name that no room "
    "has is refused with `unknown_room`.",
)


@lookup.case()
def only_the_exact_name_is_found(run):
    answers = run([ADD, {**BOOK, "room": " blue "}, {**LIST, "room": "Blue"}])
    assert answers[1:] == [refused("unknown_room")] * 2

seats = statement(
    "room_seats",
    "`add_room` needs `seats`, the number of seats of the room: a JSON integer of at least 1 (true, 8.0 and \"8\" are "
    "not), otherwise, also when the field is missing, `bad_value`. A refused `add_room` makes and changes no room.",
)


@seats.case()
def seats_must_be_a_whole_number(run):
    wrong = [{**ADD, "seats": n} for n in (0, -1, 1.5, 8.0, "8", None, True)] + [{"do": "add_room", "room": "blue"}]
    assert run(wrong + [ROOMS]) == [refused("bad_value")] * len(wrong) + [{"ok": True, "rooms": []}]


@seats.case()
def a_used_name_keeps_its_seats(run):
    answers = run([{**ADD, "seats": 1}, ADD, ROOMS])
    assert answers[1:] == [refused("exists"), {"ok": True, "rooms": [{"room": "blue", "seats": 1}]}]


all_rooms = statement(
    "rooms_list",
    "`rooms` answers with `rooms`, the list of `{\"room\", \"seats\"}` of all rooms; `room` is the name as it was stored.",
)


@all_rooms.case()
def lists_every_room(run):
    assert run([ROOMS, {**ADD, "room": " blue "}, ROOMS]) == [
        {"ok": True, "rooms": []}, OK, {"ok": True, "rooms": [{"room": "blue", "seats": 8}]}]


sorting = standing(
    "rooms_sorted",
    "Every list of rooms in any answer is sorted by `seats`, the most first, and rooms with equally many seats by "
    "name (compared character by character by Unicode code point, so upper case comes before lower case).",
)


@sorting.case("rooms")
def rooms_by_seats_then_name(run):
    made = [("b", 10), ("c", 2), ("a", 10), ("Z", 10), ("d", 9)]
    answers = run([{**ADD, "room": name, "seats": n} for name, n in made] + [ROOMS])
    assert [r["room"] for r in answers[-1]["rooms"]] == ["Z", "a", "b", "d", "c"]


for command in ("add_room", "book", "move", "cancel", "bookings", "set_hours", "set_gap", "set_quota", "free", "messages", "book_series", "cancel_series", "waiting", "cancel_waiting"):
    sorting.exempt_command(command, "its answer has no list of rooms")
for command in ("block", "unblock", "blocks"):
    names.exempt_command(command, "it makes no room")
for command in ("block", "unblock", "blocks"):
    sorting.exempt_command(command, "its answer has no list of rooms")
names.exempt_command("remove_room", "it makes no room")
sorting.exempt_command("remove_room", "its answer has no list of rooms")
names.exempt_command("swap", "it makes no room")
sorting.exempt_command("swap", "its answer has no list of rooms")
names.exempt_command("find", "it makes no room")
sorting.exempt_command("find", "its answer has no list of rooms")
sorting.exempt_command("join", "its answer has no list of rooms")


@names.case("join")
def join_trims_and_limits(run):
    given = ["", "   ", "a" * 13, "  " + "a" * 12 + "  ", " hall "]
    answers = run([ADD, RED] + [{**JOIN, "room": name} for name in given] + [{**LIST, "room": "hall"}])
    bad = refused("bad_value")
    assert answers[2:] == [bad, bad, bad, OK, OK, {"ok": True, "bookings": []}]


joining = statement(
    "join",
    "`join` adds a room, the joined room `room`, that consists of the rooms named in `parts`, with the wall between them "
    "opened (see `rooms_in_each_others_way`). `parts` is a JSON list of strings with at least two different names; a name "
    "given more than once counts once, and a name is taken exactly as given (see `room_lookup`). None of them may be a "
    "joined room. So `bad_value` is: `parts` missing or not a list, an entry that is not a string, fewer than two different "
    "names, or a name of a joined room. Then a name that no room has is `unknown_room`, and after that a `room` already in "
    "use is `exists`. The seats of the joined room are the sum of the seats of its different parts, its gap is 0 (`set_gap` "
    "can change it, as for any room). Otherwise it is a room like any other: listed by `rooms`, searched by `find`, named "
    "by all commands that take a room, and removed by `remove_room`, which leaves its parts. A room can be a part of "
    "several joined rooms.",
)


@joining.case()
def seats_are_the_sum_of_the_different_parts(run):
    green = {**ADD, "room": "green", "seats": 3}
    all_three = {**JOIN, "room": "all", "parts": ["blue", "green", "red", "blue"]}
    answers = run([ADD, RED, green, JOIN, all_three, ROOMS])
    assert answers[3:5] == [OK, OK]
    assert [(r["room"], r["seats"]) for r in answers[5]["rooms"]] == [("all", 19), ("hall", 16), ("blue", 8), ("red", 8), ("green", 3)]


@joining.case()
def the_gap_is_zero_and_can_be_set(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 15}
    there = {**gap, "room": "hall", "minutes": 5}
    assert run([ADD, gap, RED, JOIN, there, there])[-2:] == [{"ok": True, "before": 0}, {"ok": True, "before": 5}]


@joining.case()
def parts_must_be_two_different_rooms_that_are_not_joined(run):
    wrong = [[], ["blue"], ["blue", "blue"], "blue", None, ["blue", 1], ["blue", ["red"]], {"blue": 1, "red": 2},
             ["hall", "green"], ["hall", "nowhere"]]
    given = [{**JOIN, "room": "big", "parts": parts} for parts in wrong] + [{"do": "join", "room": "big"}]
    unknown = [{**JOIN, "room": "big", "parts": ["blue", name]} for name in ("nowhere", " red ", "Red")]
    answers = run(JOINED + [{**ADD, "room": "green"}] + given + unknown + [{**LIST, "room": "big"}])[4:]
    assert answers == [refused("bad_value")] * len(given) + [refused("unknown_room")] * 4


@joining.case()
def a_used_name_is_refused(run):
    answers = run(JOINED + [JOIN, {**JOIN, "room": "blue"}, {**ADD, "room": "hall"}])
    assert answers[3:] == [refused("exists")] * 3


@joining.case()
def removing_a_joined_room_leaves_its_parts(run):
    answers = run(JOINED + [{"do": "remove_room", "room": "hall"}, ROOMS])
    assert [r["room"] for r in answers[-1]["rooms"]] == ["blue", "red"]
names.exempt_command("now", "it makes no room")
sorting.exempt_command("now", "its answer has no list of rooms")


names.exempt_command("confirm", "it makes no room")
names.exempt_command("set_confirm", "it makes no room")
sorting.exempt_command("confirm", "its answer has no list of rooms")
sorting.exempt_command("set_confirm", "its answer has no list of rooms")


@sorting.case("usage")
def usage_lists_by_seats_then_name(run):
    made = [("b", 10), ("c", 2), ("a", 10), ("Z", 10), ("d", 9)]
    answers = run([{**ADD, "room": name, "seats": n} for name, n in made] + [USAGE])
    assert [r["room"] for r in answers[-1]["rooms"]] == ["Z", "a", "b", "d", "c"]


names.exempt_command("usage", "it makes no room")


names.exempt_command("rename_person", "it makes no room")


sorting.exempt_command("rename_person", "it answers with no list")


@sorting.case("plan")
def plan_lists_the_same_start_in_the_order_of_rooms(run):
    given = [("b", 4), ("a", 4), ("Z", 4), ("big", 9)]
    made = [{**ADD, "room": name, "seats": seats} for name, seats in given]
    booked_ = [{**BOOK, "room": name} for name, _ in given]
    early = {**BOOK, "room": "b", "start": 60, "end": 120}
    answers = run([*made, *booked_, early, PLAN])
    assert [(b["start"], b["room"]) for b in answers[-1]["bookings"]] == [
        (60, "b"), (540, "big"), (540, "Z"), (540, "a"), (540, "b")]


names.exempt_command("plan", "it makes no room")
