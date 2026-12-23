import json
import select
import subprocess
import sys
from pathlib import Path

from kit import standing, statement
from shared import JOIN, JOINED, RED
from shared import FIND, SWAP, at, found
from shared import (ADD, BLOCK, BLOCKS, BOOK, CANCEL, CANCEL_SERIES, CANCEL_WAITING, FREE, GAP, HOURS, LIST, MOVE, OK, QUOTA, ROOMS, SERIES,
                    PLAN, UNBLOCK, USAGE, WAIT, WAITING, booked, closed, made, refused, used, waits)

lines = statement(
    "line_protocol",
    "The program is started with `python3 main.py`, uses only the Python standard library, reads one JSON object per line "
    "from standard input and writes one JSON object per line to standard output, the answer to that command, before it "
    "reads the next line.",
)


@lines.case()
def answers_while_input_is_still_open(run):
    folder = Path(__file__).resolve().parent.parent
    with subprocess.Popen([sys.executable, "main.py"], cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as program:
        try:
            for expected in (OK, refused("exists")):
                program.stdin.write(json.dumps(ADD) + "\n")
                program.stdin.flush()
                assert select.select([program.stdout], [], [], 10)[0], "no answer"
                assert json.loads(program.stdout.readline()) == expected
        finally:
            program.kill()


memory = statement("memory_only", "Everything is kept in memory only: a newly started program has no rooms and no bookings.")


@memory.case()
def a_new_start_has_nothing(run):
    assert run([ADD]) == [OK]
    assert run([LIST]) == [refused("unknown_room")]


shape = standing(
    "answer_shape",
    "The field `do` names the command. An accepted command answers `{\"ok\": true}` plus exactly the fields named for it "
    "(now: none; add_room: none; join: none; remove_room: none; book: `booking`, `minutes`, or only `waiting` when it makes a waiting request; move: `minutes`; swap: `minutes`; cancel: none; book_series: `series`, `bookings`, `minutes`; cancel_series: `cancelled`; bookings: `bookings`; rooms: `rooms`; usage: `rooms`; plan: `bookings`; set_hours: `before`; set_gap: `before`; set_quota: `before`; rename_person: none; set_confirm: `before`; confirm: none; free: `free`; messages: `messages`; waiting: `waiting`; cancel_waiting: none; block: `block`; unblock: none; blocks: `blocks`; find: `room`, `start`). A refused command answers exactly "
    "`{\"ok\": false, \"error\": \"<code>\"}`.",
)


@shape.case("add_room")
def add_room_answers(run):
    assert run([ADD, ADD]) == [OK, refused("exists")]


@shape.case("book")
def book_answers(run):
    assert run([ADD, BOOK, BOOK])[1:] == [booked(1), refused("taken")]


@shape.case("move")
def move_answers(run):
    assert run([ADD, BOOK, MOVE, {**MOVE, "booking": 2}])[2:] == [{"ok": True, "minutes": 60}, refused("unknown_booking")]


@shape.case("cancel")
def cancel_answers(run):
    assert run([ADD, BOOK, CANCEL, CANCEL])[2:] == [OK, refused("unknown_booking")]


@shape.case("book_series")
def book_series_answers(run):
    assert run([ADD, SERIES, SERIES])[1:] == [made(1, [1, 2, 3], 180), refused("taken")]


@shape.case("cancel_series")
def cancel_series_answers(run):
    assert run([ADD, SERIES, CANCEL_SERIES, CANCEL_SERIES])[2:] == [{"ok": True, "cancelled": 3}, refused("unknown_series")]


@shape.case("bookings")
def bookings_answers(run):
    assert run([LIST, ADD, LIST]) == [refused("unknown_room"), OK, {"ok": True, "bookings": []}]


@shape.case("rooms")
def rooms_answers(run):
    assert run([ROOMS, {**ROOMS, "first": 0}]) == [{"ok": True, "rooms": []}, refused("bad_value")]


@shape.case("set_hours")
def set_hours_answers(run):
    assert run([HOURS, {**HOURS, "close": 0}]) == [{"ok": True, "before": {"open": 0, "close": 1440}}, refused("bad_value")]


@shape.case("set_gap")
def set_gap_answers(run):
    assert run([ADD, GAP, {**GAP, "minutes": -1}])[1:] == [{"ok": True, "before": 0}, refused("bad_value")]


@shape.case("set_quota")
def set_quota_answers(run):
    assert run([QUOTA, {**QUOTA, "minutes": -1}]) == [{"ok": True, "before": None}, refused("bad_value")]


@shape.case("free")
def free_answers(run):
    assert run([FREE, ADD, FREE]) == [refused("unknown_room"), OK, {"ok": True, "free": [{"start": 0, "end": 1440}]}]


@shape.case("messages")
def messages_answers(run):
    given = {"do": "messages", "person": "ann"}
    assert run([given, {**given, "first": 0}]) == [{"ok": True, "messages": []}, refused("bad_value")]


@shape.case("book")
def a_waiting_book_answers_its_number_only(run):
    assert run([ADD, BOOK, WAIT])[-1] == waits(1)


@shape.case("waiting")
def waiting_answers(run):
    assert run([WAITING, ADD, WAITING]) == [refused("unknown_room"), OK, {"ok": True, "waiting": []}]


@shape.case("cancel_waiting")
def cancel_waiting_answers(run):
    assert run([ADD, BOOK, WAIT, CANCEL_WAITING, CANCEL_WAITING])[-2:] == [OK, refused("unknown_waiting")]


@shape.case("block")
def block_answers(run):
    assert run([BLOCK, ADD, BLOCK]) == [refused("unknown_room"), OK, closed(1)]


@shape.case("unblock")
def unblock_answers(run):
    assert run([ADD, BLOCK, UNBLOCK, UNBLOCK])[2:] == [OK, refused("unknown_block")]


@shape.case("blocks")
def blocks_answers(run):
    assert run([BLOCKS, ADD, BLOCKS]) == [refused("unknown_room"), OK, {"ok": True, "blocks": []}]


unknown = statement("unknown_command", "A `do` that names no command is refused with `unknown_command`.")


@unknown.case()
def other_names_are_unknown(run):
    assert run([{"do": "fly"}, {"do": ""}, {"do": "Book"}]) == [refused("unknown_command")] * 3


order = standing(
    "error_order",
    "When several errors apply to one command, the answer is the one that comes first in this order: `unknown_command`, "
    "`bad_value`, `unknown_room`, `unknown_booking`, `unknown_series`, `unknown_waiting`, `unknown_block`, `exists`, `past`, `too_small`, `outside_hours`, `blocked`, `over_quota`, `taken`, `nothing_free`. Later requirements say where a new error stands.",
)


@order.case("book")
def book_names_the_first_error(run):
    bad_and_missing = {**BOOK, "room": "red", "end": 540}
    bad_and_taken = {**BOOK, "start": -1}
    answers = run([bad_and_missing, ADD, BOOK, bad_and_taken])
    assert [answers[0], answers[3]] == [refused("bad_value")] * 2


@order.case("book")
def too_small_comes_after_bad_value_and_unknown_room_and_before_taken(run):
    large = {**BOOK, "people": 9}
    answers = run([{**large, "room": "red"}, ADD, BOOK, large, {**large, "end": 540}])
    assert [answers[0], *answers[3:]] == [refused("unknown_room"), refused("too_small"), refused("bad_value")]


@order.case("book")
def outside_hours_comes_after_too_small_and_before_taken(run):
    early = {**BOOK, "start": 60, "end": 120}
    answers = run([ADD, early, HOURS, {**early, "people": 9}, early, {**early, "room": "red"}, {**early, "end": 60}])
    assert answers[3:] == [refused("too_small"), refused("outside_hours"), refused("unknown_room"), refused("bad_value")]


@order.case("move")
def move_names_the_first_error(run):
    small = {**ADD, "room": "red", "seats": 1}
    lost = {**MOVE, "booking": 9}
    taken = {**MOVE, "start": 700, "end": 800}
    given = [{**lost, "room": "green", "end": 600}, {**lost, "room": "green"}, {**lost, "room": "red", "start": 60, "end": 120},
             {**MOVE, "room": "red", "start": 60, "end": 120}, {**taken, "start": 60}, taken]
    answers = run([ADD, small, {**BOOK, "people": 2}, {**BOOK, "start": 700, "end": 800}, HOURS] + given)[5:]
    codes = ["bad_value", "unknown_room", "unknown_booking", "too_small", "outside_hours", "taken"]
    assert answers == [refused(c) for c in codes]


@order.case("book_series")
def book_series_names_the_first_error(run):
    large = {**SERIES, "people": 9}
    early = {**SERIES, "start": 60, "end": 120}
    given = [{**large, "room": "red", "times": 0}, {**large, "room": "red"}, large, {**early, "people": 9}, early, SERIES]
    answers = run([ADD, BOOK, HOURS, *given])[3:]
    codes = ["bad_value", "unknown_room", "too_small", "too_small", "outside_hours", "taken"]
    assert answers == [refused(c) for c in codes]


@order.case("book")
def over_quota_comes_after_outside_hours_and_before_taken(run):
    none = {**QUOTA, "minutes": 0}
    early = {**BOOK, "start": 60, "end": 120}
    answers = run([ADD, BOOK, HOURS, none, {**BOOK, "people": 9}, early, BOOK])
    assert answers[4:] == [refused("too_small"), refused("outside_hours"), refused("over_quota")]


@order.case("move")
def move_names_over_quota_before_taken(run):
    other = {**BOOK, "start": 600, "end": 660, "person": "bob"}
    given = [ADD, BOOK, other, HOURS, {**QUOTA, "minutes": 0}, {**MOVE, "start": 60, "end": 120}, MOVE]
    assert run(given)[5:] == [refused("outside_hours"), refused("over_quota")]


@order.case("book_series")
def book_series_names_over_quota_before_taken(run):
    early = {**SERIES, "start": 60, "end": 120}
    answers = run([ADD, BOOK, HOURS, {**QUOTA, "minutes": 0}, early, SERIES])
    assert answers[4:] == [refused("outside_hours"), refused("over_quota")]


@order.case("add_room")
def add_room_names_bad_value_before_exists(run):
    assert run([ADD, {**ADD, "seats": 0}])[1] == refused("bad_value")


@order.case("bookings")
def bookings_names_the_first_error(run):
    assert run([{**LIST, "first": 0}]) == [refused("bad_value")]


@order.case()
def unknown_command_comes_before_bad_value(run):
    assert run([{"do": "fly", "first": 0, "start": -1}]) == [refused("unknown_command")]


@order.case("set_gap")
def set_gap_names_bad_value_before_unknown_room(run):
    answers = run([{**GAP, "minutes": -1}, GAP])
    assert answers == [refused("bad_value"), refused("unknown_room")]


@order.case("free")
def free_names_bad_value_before_unknown_room(run):
    answers = run([{**FREE, "day": -1}, {**FREE, "first": 0}, FREE])
    assert answers == [refused("bad_value")] * 2 + [refused("unknown_room")]


@order.case("book")
def a_wrong_wait_is_bad_value_before_unknown_room(run):
    assert run([{**BOOK, "room": "red", "wait": 1}]) == [refused("bad_value")]


@order.case("waiting")
def waiting_names_bad_value_before_unknown_room(run):
    assert run([{**WAITING, "first": 0}, WAITING]) == [refused("bad_value"), refused("unknown_room")]


@order.case("block")
def block_names_bad_value_before_unknown_room(run):
    assert run([{**BLOCK, "end": 600}, BLOCK]) == [refused("bad_value"), refused("unknown_room")]


@order.case("blocks")
def blocks_names_bad_value_before_unknown_room(run):
    assert run([{**BLOCKS, "first": 0}, BLOCKS]) == [refused("bad_value"), refused("unknown_room")]


@order.case("book", "block")
def blocked_comes_after_outside_hours_and_before_over_quota_and_taken(run):
    night = {**BLOCK, "start": 0, "end": 1440}
    early = {**BOOK, "start": 60, "end": 120}
    given = [ADD, HOURS, night, {**BOOK, "people": 9}, early, {**QUOTA, "minutes": 0}, BOOK]
    assert run(given)[3:5] == [refused("too_small"), refused("outside_hours")]
    assert run(given)[-1] == refused("blocked")


@order.case("move", "block")
def move_names_blocked_before_over_quota(run):
    later = {**BLOCK, "start": 700}
    answers = run([ADD, BOOK, later, {**QUOTA, "minutes": 0}, {**MOVE, "start": 660, "end": 720}])
    assert answers[-1] == refused("blocked")


@order.case("book_series", "block")
def book_series_names_blocked_before_taken(run):
    both = {**BLOCK, "start": 570, "end": 580}
    answers = run([ADD, both, BOOK, SERIES])
    assert answers[2:] == [refused("blocked")] * 2


order.exempt_command("unblock", "its only error is unknown_block")
order.exempt_command("cancel_waiting", "its only error is unknown_waiting")
order.exempt_command("rooms", "its only error is bad_value")
order.exempt_command("cancel", "its only error is unknown_booking")
order.exempt_command("cancel_series", "its only error is unknown_series")
order.exempt_command("set_hours", "its only error is bad_value")
order.exempt_command("set_quota", "its only error is bad_value")
order.exempt_command("messages", "its only error is bad_value")
order.exempt_command("remove_room", "its only error is unknown_room")


@shape.case("remove_room")
def remove_room_answers(run):
    gone = {"do": "remove_room", "room": "blue"}
    assert run([gone, ADD, gone, gone]) == [refused("unknown_room"), OK, OK, refused("unknown_room")]


@shape.case("swap")
def swap_answers(run):
    later = {**BOOK, "start": 700, "end": 800}
    answers = run([ADD, BOOK, later, SWAP, {**SWAP, "second": 9}])
    assert answers[3:] == [{"ok": True, "minutes": 160}, refused("unknown_booking")]


@order.case("swap")
def swap_names_the_first_error_of_either_booking(run):
    small = {**ADD, "room": "red", "seats": 1}
    big = {**BOOK, "people": 2}
    night = {**BOOK, "room": "red", "start": 60, "end": 120}
    given = [{**SWAP, "first": 9, "second": 9}, {**SWAP, "second": 9}, SWAP,
             {**SWAP, "first": 2, "second": 1}]
    answers = run([ADD, small, big, night, HOURS, *given])[5:]
    codes = ["bad_value", "unknown_booking", "too_small", "too_small"]
    assert answers == [refused(c) for c in codes]


@order.case("swap")
def swap_names_over_quota_of_one_before_taken_of_the_other(run):
    given = [ADD, BOOK, {**BOOK, "start": 700, "end": 800, "person": "bob"}, {**BOOK, "start": 820, "end": 880},
             {**GAP, "minutes": 30}, {**QUOTA, "person": "bob", "minutes": 0}]
    answers = run(given + [SWAP, {**SWAP, "first": 2, "second": 1}])
    assert answers[-2:] == [refused("over_quota")] * 2


@shape.case("find")
def find_answers(run):
    assert run([FIND, ADD, FIND]) == [refused("nothing_free"), OK, found(0)]


@order.case("find")
def find_names_bad_value_before_nothing_free(run):
    answers = run([{**FIND, "day": -1}, {**FIND, "people": 0}, {**FIND, "minutes": 0}, FIND])
    assert answers == [refused("bad_value")] * 3 + [refused("nothing_free")]


@shape.case("join")
def join_answers(run):
    assert run([JOIN, ADD, RED, JOIN, JOIN])[::3] == [refused("unknown_room"), OK]
    assert run(JOINED + [JOIN])[2:] == [OK, refused("exists")]


@order.case("join")
def join_names_the_first_error(run):
    taken = {**JOIN, "room": "blue"}
    given = [{**taken, "parts": ["green"]}, {**taken, "parts": ["blue", "green"]}, taken]
    assert run([ADD, RED, *given])[2:] == [refused("bad_value"), refused("unknown_room"), refused("exists")]


@shape.case("now")
def now_answers(run):
    assert run([at(5), at(4)]) == [OK, refused("bad_value")]


@order.case("now")
def now_has_only_bad_value(run):
    assert run([at(5), {**at(4), "room": "none"}])[-1] == refused("bad_value")


@order.case("book", "join")
def past_comes_after_unknown_room_and_before_too_small(run):
    early = {**BOOK, "start": 60, "end": 120}
    large = {**early, "people": 9}
    given = [ADD, RED, JOIN, HOURS, {**QUOTA, "minutes": 0}, at(61), {**large, "room": "green"}, {**large, "end": 60}, large, early]
    assert run(given)[6:] == [refused("unknown_room"), refused("bad_value"), refused("past"), refused("past")]


@order.case("move", "swap", "block", "book_series")
def past_comes_before_the_other_rules_of_a_place(run):
    small = {**ADD, "room": "red", "seats": 1}
    big = {**BOOK, "start": 700, "end": 800, "people": 2}
    given = [ADD, small, BOOK, big, {**BOOK, "room": "red"}, at(550), {**MOVE, "room": "red", "start": 700, "end": 760},
             {**SWAP, "first": 2, "second": 3}, {**SERIES, "people": 9}, {**BLOCK, "start": 0}, {**BLOCK, "room": "green", "start": 0}]
    assert run(given)[6:] == [refused("past")] * 4 + [refused("unknown_room")]


order.exempt_command("set_confirm", "its only error is bad_value")


@shape.case("confirm")
def confirm_answers(run):
    assert run([ADD, BOOK, {"do": "confirm", "booking": 1}, {"do": "confirm", "booking": 2}])[2:] == [
        OK, refused("unknown_booking")]


@shape.case("set_confirm")
def set_confirm_answers(run):
    given = {"do": "set_confirm", "minutes": 1}
    assert run([given, {**given, "minutes": 0}]) == [{"ok": True, "before": None}, refused("bad_value")]


@order.case("confirm")
def confirm_names_unknown_booking_before_past(run):
    confirm = {"do": "confirm", "booking": 9}
    answers = run([ADD, BOOK, at(541), confirm, {**confirm, "booking": 1}])
    assert answers[3:] == [refused("unknown_booking"), refused("past")]


@shape.case("usage")
def usage_answers(run):
    assert run([USAGE, ADD, USAGE, {**USAGE, "week": -1}]) == [used(), OK, used(("blue", 0)), refused("bad_value")]


order.exempt_command("usage", "its only error is bad_value")


order.exempt_command("rename_person", "its only error is bad_value")


@shape.case("rename_person")
def rename_person_answers(run):
    given = {"do": "rename_person", "person": "ann", "name": "anna"}
    assert run([given, {"do": "rename_person", "person": "ann"}]) == [{"ok": True}, {"ok": False, "error": "bad_value"}]


@shape.case("plan")
def plan_answers(run):
    assert run([PLAN]) == [{"ok": True, "bookings": []}]


order.exempt_command("plan", "its only error is bad_value")
