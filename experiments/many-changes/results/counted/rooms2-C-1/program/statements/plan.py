from kit import statement

ROOMS = [{"do": "add_room", "room": name, "seats": seats} for name, seats in (("small", 2), ("b", 8), ("a", 8), ("big", 9))]
PLAN = {"do": "plan", "day": 0}


def book(start, end, room="a", person="ann", **more):
    return {"do": "book", "room": room, "start": start, "end": end, "person": person, **more}


def entry(number, room, start, end, person="ann", people=1, confirmed=False):
    return {"booking": number, "room": room, "start": start, "end": end, "person": person, "people": people,
            "confirmed": confirmed}


listing = statement("plan", (
    "`plan` with `day` (see `day_and_week`; left out, it is the present day) only reads and answers with `bookings`, the list "
    "of `{\"booking\", \"room\", \"start\", \"end\", \"person\", \"people\", \"confirmed\"}` of all bookings, in all rooms, of that "
    "day that are not cancelled, also those that have started or ended. The bookings of day d are those with `start` from "
    "d*1440 up to, not including, (d+1)*1440. `room` is the room the booking was made for: a booking of a joined room is "
    "listed once, under that room, and not under its parts. `confirmed` is `true` or `false`: whether the booking is "
    "confirmed (see `confirm` and `new_place_or_time_needs_confirming`). The list is sorted by `start`, lowest first, and "
    "bookings with the same `start` by their rooms in the order of lists of rooms (see `room_lists_by_seats`). Waiting "
    "requests and blocks are not listed. It names no room, so no room can be unknown to it."))


@listing.case()
def lists_all_rooms_by_start_and_then_in_the_order_of_rooms(run):
    got = run([*ROOMS, book(100, 110, "small"), book(100, 110, "b", "bo", people=8), book(200, 210, "big"), book(100, 110),
               book(50, 60, "small"), book(100, 110, "big"), PLAN])[-1]
    assert got == {"ok": True, "bookings": [
        entry(5, "small", 50, 60), entry(6, "big", 100, 110), entry(4, "a", 100, 110), entry(2, "b", 100, 110, "bo", 8),
        entry(1, "small", 100, 110), entry(3, "big", 200, 210)]}


@listing.case()
def lists_only_the_bookings_of_the_day(run):
    days = [{**PLAN, "day": day} for day in (0, 1, 2, 3)]
    got = run([*ROOMS, book(1430, 1440), book(1440, 1450), book(2879, 2880), book(2880, 2890), *days])[-4:]
    assert [[b["booking"] for b in a["bookings"]] for a in got] == [[1], [2, 3], [4], []]


@listing.case()
def leaves_out_cancelled_bookings_waiting_requests_and_blocks(run):
    block = {"do": "block", "room": "b", "start": 0, "end": 10}
    got = run([*ROOMS, book(0, 10), book(0, 10, wait=True), book(20, 30), block, {"do": "cancel", "booking": 2}, PLAN])[-1]
    assert got == {"ok": True, "bookings": [entry(1, "a", 0, 10)]}


@listing.case()
def says_which_bookings_are_confirmed(run):
    move = {"do": "move", "booking": 1, "room": "a", "start": 40, "end": 50}
    given = [*ROOMS, book(0, 10), book(20, 30), {"do": "confirm", "booking": 1}]
    first, _, second = run([*given, PLAN, move, PLAN])[-3:]
    assert [b["confirmed"] for b in first["bookings"]] == [True, False]
    assert [(b["booking"], b["confirmed"]) for b in second["bookings"]] == [(2, False), (1, False)]
