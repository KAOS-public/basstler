"""What holds for every command, and how the program is built."""

import ast
import sys
from pathlib import Path

from kit import standing, statement

ROOT = Path(__file__).resolve().parent.parent
BLUE = {"do": "add_room", "room": "blue", "seats": 8}
ROOMS = {"do": "rooms"}
BOOK = {"do": "book", "room": "blue", "start": 0, "end": 10, "person": "ann"}
CANCEL = {"do": "cancel", "booking": 1}
LIST = {"do": "bookings", "room": "blue"}
MOVE = {"do": "move", "booking": 1, "room": "blue", "start": 20, "end": 30}
SERIES = {**BOOK, "do": "book_series", "every": 1, "times": 2}
CANCEL_SERIES = {"do": "cancel_series", "series": 1}


shape = standing(
    "answers",
    "Each line of standard input is one JSON object whose field `do` names the command. It gets one line with one JSON "
    "object on standard output: `{\"ok\": true}` plus exactly the fields of that command if accepted, "
    "`{\"ok\": false, \"error\": \"<code>\"}` if refused.",
)


@shape.case("add_room")
def add_room_answers(run):
    assert run([BLUE, BLUE]) == [{"ok": True}, {"ok": False, "error": "exists"}]


@shape.case("book", "cancel", "bookings")
def booking_commands_answer(run):
    assert run([BLUE, BOOK, LIST, CANCEL, CANCEL]) == [
        {"ok": True},
        {"ok": True, "booking": 1},
        {"ok": True, "bookings": [{"booking": 1, "start": 0, "end": 10, "person": "ann", "people": 1}]},
        {"ok": True},
        {"ok": False, "error": "unknown_booking"},
    ]


@shape.case("move")
def move_answers(run):
    assert run([BLUE, BOOK, MOVE, {**MOVE, "booking": 2}])[2:] == [{"ok": True}, {"ok": False, "error": "unknown_booking"}]


@shape.case("rooms")
def rooms_answers(run):
    assert run([ROOMS, BLUE, ROOMS])[::2] == [{"ok": True, "rooms": []}, {"ok": True, "rooms": [{"room": "blue", "seats": 8}]}]


@shape.case("set_hours")
def set_hours_answers(run):
    hours = {"do": "set_hours", "open": 480, "close": 1080}
    assert run([hours, {**hours, "close": 0}]) == [{"ok": True}, {"ok": False, "error": "bad_value"}]


@shape.case("set_gap")
def set_gap_answers(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 15}
    assert run([BLUE, gap, {**gap, "minutes": -1}])[1:] == [{"ok": True}, {"ok": False, "error": "bad_value"}]


@shape.case("free")
def free_answers(run):
    free = {"do": "free", "room": "blue", "day": 0}
    assert run([BLUE, free, {**free, "day": -1}])[1:] == [
        {"ok": True, "free": [{"start": 0, "end": 1440}]},
        {"ok": False, "error": "bad_value"},
    ]


@shape.case("messages")
def messages_answers(run):
    assert run([{"do": "messages", "person": "ann"}]) == [{"ok": True, "messages": []}]


@shape.case("book_series", "cancel_series")
def series_commands_answer(run):
    assert run([BLUE, SERIES, CANCEL_SERIES, CANCEL_SERIES])[1:] == [
        {"ok": True, "series": 1, "bookings": [1, 2]},
        {"ok": True, "cancelled": 2},
        {"ok": False, "error": "unknown_series"},
    ]


@shape.case("set_quota")
def set_quota_answers(run):
    quota = {"do": "set_quota", "person": "ann", "minutes": 300}
    assert run([quota, {**quota, "minutes": -1}]) == [{"ok": True}, {"ok": False, "error": "bad_value"}]


@shape.case("block", "unblock")
def block_commands_answer(run):
    block = {"do": "block", "room": "blue", "start": 600, "end": 720}
    end = {"do": "unblock", "block": 1}
    assert run([BLUE, block, end, end])[1:] == [
        {"ok": True, "block": 1},
        {"ok": True},
        {"ok": False, "error": "unknown_block"},
    ]


@shape.case("remove_room")
def remove_room_answers(run):
    remove = {"do": "remove_room", "room": "blue"}
    assert run([BLUE, remove, remove])[1:] == [{"ok": True}, {"ok": False, "error": "unknown_room"}]


unknown = statement("unknown_command", "Any other `do` is refused with `unknown_command`, whatever else the line holds.")


@unknown.case()
def refuses_other_commands(run):
    others = [{"do": "fly"}, {"do": ""}, {"do": "Book", "start": -1}, {"do": 5}, {"do": ["book"]}, {"do": None}]
    assert run(others) == [{"ok": False, "error": "unknown_command"}] * len(others)


order = standing(
    "error_order",
    "When several errors apply to one command, the answer is the one first in this order: `unknown_command`, "
    "`bad_value`, `unknown_room`, `unknown_booking`, `unknown_series`, `unknown_waiting`, `unknown_block`, `exists`, `too_small`, `outside_hours`, `blocked`, `over_quota`, `taken`.",
)


@order.case("book")
def bad_value_comes_first_for_book(run):
    bad = {**BOOK, "start": -1}
    answers = run([bad, BLUE, BOOK, bad])
    assert [answers[0]["error"], answers[3]["error"]] == ["bad_value", "bad_value"]


@order.case("book")
def too_small_comes_after_unknown_room_and_before_taken(run):
    large = {**BOOK, "people": 9}
    answers = run([large, BLUE, BOOK, large, {**large, "people": 0, "room": "red"}])
    assert [answers[i]["error"] for i in (0, 3, 4)] == ["unknown_room", "too_small", "bad_value"]


@order.case("add_room")
def bad_value_comes_before_exists(run):
    assert run([BLUE, {**BLUE, "seats": 0}])[-1] == {"ok": False, "error": "bad_value"}


@order.case("book")
def outside_hours_comes_after_too_small_and_before_taken(run):
    hours = {"do": "set_hours", "open": 100, "close": 200}
    early = {**BOOK, "people": 9}
    answers = run([hours, early, BLUE, BOOK, hours, early, BOOK, {**early, "end": 0}])
    assert [answers[i]["error"] for i in (1, 5, 6, 7)] == ["unknown_room", "too_small", "outside_hours", "bad_value"]


@order.case("move")
def move_errors_come_in_order(run):
    lost = {**MOVE, "booking": 9, "room": "red"}
    small = {"do": "add_room", "room": "small", "seats": 1}
    hours = {"do": "set_hours", "open": 0, "close": 100}
    pair = {**BOOK, "people": 2}
    other = {**BOOK, "room": "small", "start": 20, "end": 30}
    late = {**MOVE, "room": "small", "start": 100, "end": 110}
    commands = [{**lost, "end": 0}, lost, BLUE, {**lost, "room": "blue"}, small, hours, pair, other]
    commands += [{**late, "booking": 9}, late, {**late, "booking": 2}, {**MOVE, "room": "small"}]
    answers = run(commands)
    assert [answers[i]["error"] for i in (0, 1, 3)] == ["bad_value", "unknown_room", "unknown_booking"]
    assert [a["error"] for a in answers[8:]] == ["unknown_booking", "too_small", "outside_hours", "too_small"]


@order.case("set_gap")
def bad_value_comes_before_unknown_room_for_set_gap(run):
    gap = {"do": "set_gap", "room": "red", "minutes": -1}
    assert [a["error"] for a in run([gap, {**gap, "minutes": 0}])] == ["bad_value", "unknown_room"]


@order.case("free")
def bad_value_comes_before_unknown_room_for_free(run):
    free = {"do": "free", "room": "red", "day": -1}
    assert [a["error"] for a in run([free, {**free, "day": 0}])] == ["bad_value", "unknown_room"]


@order.case("book_series")
def book_series_errors_come_in_order(run):
    hours = {"do": "set_hours", "open": 100, "close": 200}
    large = {**SERIES, "people": 9}
    answers = run([{**large, "times": 0}, large, BLUE, hours, large, SERIES, {**SERIES, "start": 100, "end": 110}, {**SERIES, "start": 100, "end": 110}])
    assert [answers[i]["error"] for i in (0, 1, 4, 5, 7)] == ["bad_value", "unknown_room", "too_small", "outside_hours", "taken"]


@order.case("book", "book_series", "move")
def over_quota_comes_after_outside_hours_and_before_taken(run):
    quota = {"do": "set_quota", "person": "ann", "minutes": 5}
    hours = {"do": "set_hours", "open": 0, "close": 100}
    late = {"start": 100, "end": 110}
    other = {**BOOK, "person": "bob", "start": 20, "end": 30}
    commands = [BLUE, BOOK, other, hours, quota]
    for command in (BOOK, SERIES, MOVE):
        commands += [{**command, "people": 9}, {**command, **late}, command]
    errors = [a["error"] for a in run(commands)[5:]]
    # `move` takes no `people`, so its first try is refused for the quota
    assert errors == ["too_small", "outside_hours", "over_quota"] * 2 + ["over_quota", "outside_hours", "over_quota"]


@order.case("block")
def bad_value_comes_before_unknown_room_for_block(run):
    block = {"do": "block", "room": "red", "start": 10, "end": 10}
    assert [a["error"] for a in run([block, {**block, "end": 11}])] == ["bad_value", "unknown_room"]


@order.case("book", "book_series", "move")
def blocked_comes_after_outside_hours_and_before_over_quota_and_taken(run):
    block = {"do": "block", "room": "blue", "start": 40, "end": 200}
    hours = {"do": "set_hours", "open": 0, "close": 100}
    quota = {"do": "set_quota", "person": "ann", "minutes": 10}
    # booking 2 touches the block and takes the time just before it
    other = {**BOOK, "person": "bob", "start": 30, "end": 40}
    commands = [BLUE, BOOK, other, block, hours, quota]
    for command in (BOOK, SERIES, MOVE):
        commands += [{**command, "start": 100, "end": 120}, {**command, "start": 30, "end": 50}]
    errors = [a["error"] for a in run(commands)[6:]]
    assert errors == ["outside_hours", "blocked"] * 3


order.exempt_command("remove_room", "only `unknown_room` can apply to it")
order.exempt_command("unblock", "only `unknown_block` can apply to it")
order.exempt_command("set_quota", "only `bad_value` can apply to it")
order.exempt_command("cancel_series", "only `unknown_series` can apply to it")
order.exempt_command("set_hours", "only `bad_value` can apply to it")
order.exempt_command("cancel", "only `unknown_booking` can apply to it")
order.exempt_command("bookings", "only `unknown_room` can apply to it")
order.exempt_command("rooms", "no error applies to it")
order.exempt_command("messages", "no error applies to it")
order.exempt_command("waiting", "only `unknown_room` can apply to it")
order.exempt_command("cancel_waiting", "only `unknown_waiting` can apply to it")


unchanged = standing("refusal_changes_nothing", "A refused command changes nothing.")


@unchanged.case("add_room")
def refused_add_room_keeps_bookings(run):
    assert run([BLUE, BOOK, BLUE, LIST])[-1]["bookings"] == [{"booking": 1, "start": 0, "end": 10, "person": "ann", "people": 1}]


@unchanged.case("book", "cancel")
def refused_book_and_cancel_keep_bookings(run):
    answers = run([BLUE, BOOK, {**BOOK, "person": "bob"}, {**BOOK, "end": 0}, {**CANCEL, "booking": 2}, LIST])
    assert answers[-1]["bookings"] == [{"booking": 1, "start": 0, "end": 10, "person": "ann", "people": 1}]


@unchanged.case("add_room", "book")
def refused_commands_keep_rooms_and_numbers(run):
    refused = [{**BLUE, "seats": 2}, {**BLUE, "room": "red", "seats": 0}, {**BOOK, "people": 9}]
    answers = run([BLUE, *refused, ROOMS, LIST, BOOK])
    assert answers[-3:] == [
        {"ok": True, "rooms": [{"room": "blue", "seats": 8}]},
        {"ok": True, "bookings": []},
        {"ok": True, "booking": 1},
    ]


@unchanged.case("set_hours")
def refused_set_hours_keeps_hours_and_bookings(run):
    hours = {"do": "set_hours", "open": 0, "close": 100}
    answers = run([BLUE, hours, BOOK, {**hours, "close": 1441}, LIST, {**BOOK, "start": 100, "end": 110}])
    assert answers[-2]["bookings"] == [{"booking": 1, "start": 0, "end": 10, "person": "ann", "people": 1}]
    assert answers[-1] == {"ok": False, "error": "outside_hours"}


@unchanged.case("move")
def refused_move_keeps_the_booking_and_its_time(run):
    second = {**BOOK, "start": 20, "end": 30, "person": "bob"}
    refused = [MOVE, {**MOVE, "room": "red"}, {**MOVE, "end": 0}, {**MOVE, "booking": 3}]
    answers = run([BLUE, BOOK, second, *refused, LIST, BOOK])
    assert [a["ok"] for a in answers[3:7]] == [False] * 4
    assert answers[-2]["bookings"] == [
        {"booking": 1, "start": 0, "end": 10, "person": "ann", "people": 1},
        {"booking": 2, "start": 20, "end": 30, "person": "bob", "people": 1},
    ]
    assert answers[-1] == {"ok": False, "error": "taken"}


@unchanged.case("set_gap")
def refused_set_gap_keeps_the_gap(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 10}
    later = {**BOOK, "start": 19, "end": 30}
    answers = run([BLUE, gap, BOOK, {**gap, "minutes": -1}, {**gap, "room": "red", "minutes": 0}, later])
    assert answers[-1] == {"ok": False, "error": "taken"}


@unchanged.case("book_series", "cancel_series")
def refused_series_commands_keep_bookings_numbers_and_messages(run):
    blocker = {**BOOK, "start": 2880, "end": 2890, "person": "bob"}
    refused = [{**SERIES, "times": 3}, {**CANCEL_SERIES, "series": 2}]
    answers = run([BLUE, blocker, *refused, LIST, {"do": "messages", "person": "ann"}, SERIES])
    assert [a["error"] for a in answers[2:4]] == ["taken", "unknown_series"]
    assert [b["booking"] for b in answers[4]["bookings"]] == [1]
    assert answers[5]["messages"] == []
    assert answers[6] == {"ok": True, "series": 1, "bookings": [2, 3]}


@unchanged.case("set_quota")
def refused_set_quota_keeps_the_quota(run):
    quota = {"do": "set_quota", "person": "ann", "minutes": 10}
    refused = [{**quota, "minutes": -1}, {"do": "set_quota", "person": "ann"}]
    answers = run([BLUE, quota, *refused, {**BOOK, "end": 11}, BOOK])
    assert answers[-2:] == [{"ok": False, "error": "over_quota"}, {"ok": True, "booking": 1}]


@unchanged.case("block", "unblock")
def refused_block_commands_keep_bookings_blocks_and_numbers(run):
    block = {"do": "block", "room": "blue", "start": 0, "end": 100}
    later = {**block, "start": 200, "end": 300}
    refused = [{**block, "end": 0}, {**block, "room": "red"}, {"do": "unblock", "block": 2}, {"do": "unblock", "block": True}]
    answers = run([BLUE, later, {**BOOK, "start": 100, "end": 110}, *refused, LIST, later, {**BOOK, "start": 200, "end": 210}])
    assert [a["ok"] for a in answers[3:7]] == [False] * 4
    assert [b["booking"] for b in answers[7]["bookings"]] == [1]
    assert answers[8:] == [{"ok": True, "block": 2}, {"ok": False, "error": "blocked"}]


@unchanged.case("remove_room")
def refused_remove_room_keeps_the_rooms(run):
    answers = run([BLUE, BOOK, {"do": "remove_room", "room": "red"}, ROOMS, LIST])
    assert answers[-2]["rooms"] == [{"room": "blue", "seats": 8}]
    assert [b["booking"] for b in answers[-1]["bookings"]] == [1]


unchanged.exempt_command("bookings", "it only reads")
unchanged.exempt_command("rooms", "it only reads")
unchanged.exempt_command("free", "it only reads")
unchanged.exempt_command("messages", "it only reads")
unchanged.exempt_command("waiting", "it only reads")


@shape.case("waiting", "cancel_waiting")
def waiting_commands_answer(run):
    listing = {"do": "waiting", "room": "blue"}
    end = {"do": "cancel_waiting", "waiting": 1}
    assert run([BLUE, BOOK, {**BOOK, "wait": True}, listing, end, end])[2:] == [
        {"ok": True, "waiting": 1},
        {"ok": True, "waiting": [{"waiting": 1, "start": 0, "end": 10, "person": "ann", "people": 1}]},
        {"ok": True},
        {"ok": False, "error": "unknown_waiting"},
    ]


@unchanged.case("cancel_waiting", "book")
def refused_waiting_commands_keep_requests_and_numbers(run):
    wait = {**BOOK, "wait": True}
    refused = [{**wait, "people": 9}, {"do": "cancel_waiting", "waiting": 2}, {"do": "cancel_waiting", "waiting": True}]
    answers = run([BLUE, BOOK, wait, *refused, wait, {"do": "waiting", "room": "blue"}])
    assert [a["ok"] for a in answers[3:6]] == [False] * 3
    assert answers[6] == {"ok": True, "waiting": 2}
    assert [w["waiting"] for w in answers[7]["waiting"]] == [1, 2]


memory = statement("in_memory", "Everything is kept in memory: every start of `python3 main.py` begins with no rooms and no bookings.")


@memory.case()
def a_new_start_is_empty(run):
    run([BLUE, BOOK])
    assert run([LIST]) == [{"ok": False, "error": "unknown_room"}]


stdlib = statement("standard_library_only", "The program imports only the Python standard library and its own modules.")


@stdlib.case()
def imports_nothing_else(run):
    modules = {p.stem: ast.parse(p.read_text(encoding="utf-8")) for p in ROOT.glob("*.py")}
    nodes = [n for tree in modules.values() for n in ast.walk(tree)]
    imported = {a.name for n in nodes if isinstance(n, ast.Import) for a in n.names}
    imported |= {n.module for n in nodes if isinstance(n, ast.ImportFrom)}
    assert {name.split(".")[0] for name in imported} <= set(sys.stdlib_module_names) | set(modules)


layers = statement(
    "layers",
    "Design: `main.py` alone reads and writes the standard streams; `commands.py` checks the values of a command and "
    "shapes its answer; `schedule.py` holds the state and the rules between rooms and bookings; a refusal is raised as "
    "`errors.Refused` and turned into an answer in one place, `commands.answer`. Each command checks for its errors in "
    "the order of `error_order`.",
)


@layers.case()
def only_main_touches_the_streams(run):
    for name in ("commands.py", "schedule.py", "errors.py"):
        words = {n.id for n in ast.walk(ast.parse((ROOT / name).read_text(encoding="utf-8"))) if isinstance(n, ast.Name)}
        assert not words & {"print", "input", "sys"}, name
