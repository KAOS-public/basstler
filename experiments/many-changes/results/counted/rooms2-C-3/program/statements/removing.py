from kit import standing, statement
from shared import PLAN
from shared import JOIN, JOINED, RED

from shared import (ADD, BLOCK, BLOCKS, BOOK, CANCEL, CANCEL_SERIES, CANCEL_WAITING, FREE, GAP, LIST, MOVE, OK, ROOMS, SERIES,
                    UNBLOCK, WAIT, WAITING, booked, closed, refused, waits)

REMOVE = {"do": "remove_room", "room": "blue"}
EMPTY_LISTS = [{"ok": True, "bookings": []}, {"ok": True, "waiting": []}, {"ok": True, "blocks": []}]

removing = statement(
    "remove_room",
    "`remove_room` removes the room `room` (see `room_lookup`; a missing `room` is `unknown_room`). Its bookings are "
    "cancelled, each with its message (see `bookings_send_messages`; those that have started are removed without one, see "
    "`started_bookings_stay`), so `cancel` and `move` then know their numbers no "
    "more; its waiting requests end, without a message and without ever being booked; its blocks end. `rooms` lists it no "
    "more and commands that name it are `unknown_room`. Other rooms and what they hold stay, as do quotas, opening hours "
    "and messages sent before. The name can be used again for a new room. When the room is a part of joined rooms (see `join`), every one of them is removed with it, in the same way; their other parts stay. Removing a joined room itself leaves its parts.",
)


@removing.case()
def the_room_is_gone_and_other_rooms_stay(run):
    other = {**BOOK, "room": "red"}
    answers = run([ADD, RED, BOOK, other, REMOVE, ROOMS, LIST, BOOK, CANCEL, MOVE, {**LIST, "room": "red"}])
    assert answers[4:6] == [OK, {"ok": True, "rooms": [{"room": "red", "seats": 8}]}]
    assert answers[6:10] == [refused("unknown_room")] * 2 + [refused("unknown_booking"), refused("unknown_room")]
    assert [b["booking"] for b in answers[10]["bookings"]] == [2]


@removing.case()
def only_an_existing_room_is_removed(run):
    wrong = [{**REMOVE, "room": "Blue"}, {**REMOVE, "room": " blue "}, {"do": "remove_room"}]
    assert run([ADD, *wrong, REMOVE])[1:] == [refused("unknown_room")] * 3 + [OK]


@removing.case()
def requests_and_blocks_of_the_room_end(run):
    late = {**BLOCK, "start": 700, "end": 800}
    given = [ADD, BOOK, WAIT, late, REMOVE, CANCEL_WAITING, UNBLOCK]
    assert run(given)[4:] == [OK, refused("unknown_waiting"), refused("unknown_block")]


nothing_left = standing(
    "removed_rooms_leave_nothing",
    "Whatever a room holds or is set to, also what commands added later give it, ends when the room is removed (see "
    "`remove_room`). A room made later under the same name is in every way a new room: it has its own seats and nothing of "
    "the old one. Numbers (of bookings, series, waiting requests and blocks) that the old room used are not given again. "
    "In the program `remove_room` of the store drops all that belongs to the room.",
)


@nothing_left.case("add_room", "remove_room")
def a_new_room_has_its_own_seats_and_empty_lists(run):
    answers = run([ADD, BOOK, WAIT, BLOCK, REMOVE, {**ADD, "seats": 2}, ROOMS, LIST, WAITING, BLOCKS])
    assert answers[5:7] == [OK, {"ok": True, "rooms": [{"room": "blue", "seats": 2}]}]
    assert answers[7:] == EMPTY_LISTS


@nothing_left.case("book")
def bookings_and_requests_do_not_come_back(run):
    answers = run([ADD, BOOK, WAIT, REMOVE, ADD, LIST, WAITING, BOOK, WAIT])
    assert answers[5:7] == EMPTY_LISTS[:2]
    assert answers[7:] == [booked(2), waits(2)]


@nothing_left.case("block")
def blocks_do_not_come_back(run):
    answers = run([ADD, BLOCK, REMOVE, ADD, BLOCKS, {**BOOK, "start": 600, "end": 660}, BLOCK])
    assert answers[4:] == [EMPTY_LISTS[2], booked(1), closed(2)]


@nothing_left.case("set_gap", "free")
def the_gap_does_not_come_back(run):
    answers = run([ADD, GAP, REMOVE, ADD, BOOK, FREE, GAP])
    assert answers[5]["free"] == [{"start": 0, "end": 540}, {"start": 600, "end": 1440}]
    assert answers[6] == {"ok": True, "before": 0}


@nothing_left.case("book_series", "move")
def a_series_and_moved_bookings_go_with_their_room(run):
    there = {**MOVE, "booking": 4}
    answers = run([RED, ADD, SERIES, {**BOOK, "room": "red"}, there, REMOVE, ADD, LIST, CANCEL_SERIES, SERIES])
    assert answers[7:9] == [EMPTY_LISTS[0], refused("unknown_series")]
    assert answers[9]["series"] == 2 and answers[9]["bookings"] == [5, 6, 7]


for command in ("cancel", "cancel_series", "cancel_waiting", "unblock"):
    nothing_left.exempt_command(command, "it only ends things and gives a room nothing")
for command in ("set_hours", "set_quota"):
    nothing_left.exempt_command(command, "what it sets belongs to no room")
for command in ("bookings", "rooms", "messages", "waiting", "blocks"):
    nothing_left.exempt_command(command, "it only reads; messages are held by persons, not rooms")


@nothing_left.case("swap", "remove_room")
def a_swapped_booking_goes_with_its_new_room(run):
    other = {**BOOK, "room": "red", "start": 700, "end": 800}
    answers = run([ADD, RED, BOOK, other, {"do": "swap", "first": 1, "second": 2}, REMOVE, ADD, LIST, {**LIST, "room": "red"}])
    assert answers[7] == EMPTY_LISTS[0]
    assert [b["booking"] for b in answers[8]["bookings"]] == [1]
nothing_left.exempt_command("find", "it only reads and gives a room nothing")


@removing.case()
def removing_a_part_removes_every_joined_room_with_all_it_holds(run):
    green = {**ADD, "room": "green"}
    second = {**JOIN, "room": "wide", "parts": ["blue", "green"]}
    there = {**BOOK, "room": "hall"}
    wide = {**BOOK, "room": "wide", "start": 800, "end": 900}
    block = {**BLOCK, "room": "hall", "start": 1000, "end": 1100}
    messages = {"do": "messages", "person": "ann"}
    given = [*JOINED, green, second, there, wide, {**there, "wait": True}, block, REMOVE, ROOMS, messages,
             CANCEL_WAITING, UNBLOCK, {**CANCEL, "booking": 1}]
    answers = run(given)
    assert [r["room"] for r in answers[10]["rooms"]] == ["green", "red"]
    assert [(m["kind"], m["booking"], m["room"]) for m in answers[11]["messages"][-2:]] == [
        ("cancelled", 1, "hall"), ("cancelled", 2, "wide")]
    assert answers[12:] == [refused("unknown_waiting"), refused("unknown_block"), refused("unknown_booking")]


@nothing_left.case("join", "remove_room")
def a_joined_room_does_not_come_back(run):
    answers = run(JOINED + [{**BOOK, "room": "hall"}, REMOVE, ADD, {**LIST, "room": "hall"}, BOOK, JOIN, LIST])
    assert answers[6] == refused("unknown_room") and answers[7] == booked(2)
    assert answers[8] == OK
nothing_left.exempt_command("now", "the present time belongs to no room")


nothing_left.exempt_command("confirm", "what it gives a booking or sets ends with the booking or belongs to no room")
nothing_left.exempt_command("set_confirm", "what it gives a booking or sets ends with the booking or belongs to no room")


nothing_left.exempt_command("usage", "it only reads and gives a room nothing")


nothing_left.exempt_command("rename_person", "it removes no room and gives a room nothing to hold")


@nothing_left.case("plan", "remove_room")
def plan_lists_nothing_of_a_removed_room(run):
    answers = run([ADD, BOOK, {"do": "remove_room", "room": "blue"}, ADD, PLAN])
    assert answers[-1] == {"ok": True, "bookings": []}
