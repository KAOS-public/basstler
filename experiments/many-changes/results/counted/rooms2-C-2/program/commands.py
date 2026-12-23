"""The commands. Each takes the store and the command and returns the fields of its answer."""

from dataclasses import replace

from checks import (Refused, bookings_left, check_block, check_booking, check_count, check_day_or_week, check_fits,
                    check_gap, check_hours, check_not_past,
                    check_optional_minutes, check_place, check_places, check_room, check_times, check_waiting,
                    earliest_start, free_stretches, is_whole_number, joined_parts, new_room_name, passes, refuse_if)
from store import DAY, WEEK, Booking, Room


def add_room(store, command):
    name = new_room_name(command["room"])
    check_count(command["seats"])
    refuse_if(name in store.rooms, "exists")
    store.rooms[name] = Room(command["seats"])
    return {}


def join(store, command):
    name = new_room_name(command["room"])
    parts = joined_parts(store, command["parts"])
    refuse_if(name in store.rooms, "exists")
    store.rooms[name] = Room(sum(store.rooms[part].seats for part in parts), parts=parts)
    return {}


def remove_room(store, command):
    check_room(store, command["room"])
    store.remove_room(command["room"])
    return {}


def place(store, *placed):
    """Keeps bookings at their new place and time. Every command that gives one ends with this."""
    store.change_bookings(placed=placed)
    return {"minutes": store.minutes_of_persons(placed)}


def asked_booking(store, command, number, start, end):
    """The booking the command asks for at this time, after the checks of the single fields."""
    room, people = command["room"], command.get("people", 1)
    check_times(start, end)
    check_count(people)
    check_room(store, room)
    return Booking(number, room, start, end, command["person"], people)


def new_booking(store, command, number, start, end):
    """The booking the command asks for at this time, after all rules; it is not yet kept."""
    booking = asked_booking(store, command, number, start, end)
    check_place(store, booking)
    return booking


def book(store, command):
    booking = asked_booking(store, command, store.last_booking + 1, command["start"], command["end"])
    try:
        check_place(store, booking)
    except Refused as refusal:
        if refusal.code != "taken" or command.get("wait") is not True:
            raise
        return {"waiting": store.add_waiting(booking)}
    return {"booking": booking.number, **place(store, booking)}


def series_bookings(store, command):
    """The bookings of a new series in the order of time, each checked given the ones before; none is kept."""
    start, end, every, times = command["start"], command["end"], command["every"], command["times"]
    check_count(every)
    check_count(times)
    check_times(start, end)  # before the later times are computed from these
    planned = []
    with store.tentative() as add:
        for index in range(times):
            later = index * every * DAY
            planned.append(new_booking(store, command, store.last_booking + 1 + index, start + later, end + later))
            add(planned[-1])
    return planned


def book_series(store, command):
    planned = series_bookings(store, command)
    series = len(store.series) + 1
    numbers = store.series[series] = [booking.number for booking in planned]
    return {"series": series, "bookings": numbers, **place(store, *planned)}


def move(store, command):
    number, room, start, end = command["booking"], command["room"], command["start"], command["end"]
    check_times(start, end)
    check_room(store, room)
    check_booking(store, number)
    check_not_past(store, store.bookings[number].start)
    booking = replace(store.bookings[number], room=room, start=start, end=end)
    check_place(store, booking)
    return place(store, booking)


def at_place_of(booking, other):
    """The booking in the room and at the time of the other one."""
    return replace(booking, room=other.room, start=other.start, end=other.end)


def swap(store, command):
    first, second = command["first"], command["second"]
    refuse_if(first == second, "bad_value")
    check_booking(store, first)
    check_booking(store, second)
    one, other = store.bookings[first], store.bookings[second]
    swapped = [at_place_of(one, other), at_place_of(other, one)]
    check_places(store, swapped)
    return place(store, *swapped)


def cancel(store, command):
    check_booking(store, command["booking"])
    check_not_past(store, store.bookings[command["booking"]].start)
    store.change_bookings(ended=[command["booking"]])
    return {}


def confirm(store, command):
    check_booking(store, command["booking"])
    booking = store.bookings[command["booking"]]
    check_not_past(store, booking.start)
    booking.confirmed = True
    return {}


def set_confirm(store, command):
    minutes = command["minutes"]
    check_optional_minutes(minutes, 1)
    before, store.confirm_within = store.confirm_within, minutes
    return {"before": before}


def cancel_series(store, command):
    left = bookings_left(store, command["series"])
    store.change_bookings(ended=left)
    return {"cancelled": len(left)}


def cancel_waiting(store, command):
    check_waiting(store, command["waiting"])
    del store.waiting[command["waiting"]]
    return {}


def block(store, command):
    room, start, end = command["room"], command["start"], command["end"]
    check_times(start, end)
    check_room(store, room)
    check_not_past(store, start)
    number = store.add_block(room, start, end)
    overlapped = (b for b in store.bookings_in_way(room) if b.is_closer_than(0, start, end))
    store.change_bookings(ended=[b.number for b in overlapped if not store.is_past(b.start)])
    return {"block": number}


def unblock(store, command):
    check_block(store, command["block"])
    del store.blocks[command["block"]]
    return {}


def now(store, command):
    time = command["time"]
    refuse_if(not is_whole_number(time, store.now), "bad_value")
    store.pass_time(time)
    return {}


def set_hours(store, command):
    opening, closing = command["open"], command["close"]
    check_hours(opening, closing)
    before, store.hours = store.hours, {"open": opening, "close": closing}
    return {"before": before}


def set_gap(store, command):
    name, minutes = command["room"], command["minutes"]
    check_gap(minutes)
    check_room(store, name)
    room = store.rooms[name]
    before, room.gap = room.gap, minutes
    return {"before": before}


def set_quota(store, command):
    person, minutes = command["person"], command["minutes"]
    check_optional_minutes(minutes, 0)
    before = store.quotas.get(person)
    store.quotas[person] = minutes
    return {"before": before}


def rename_person(store, command):
    store.rename_person(command["person"], command["name"])
    return {}


def listed(booking):
    """The fields that every list of bookings shows."""
    return {"booking": booking.number, "start": booking.start, "end": booking.end, "person": booking.person,
            "people": booking.people}


def bookings(store, command):
    check_room(store, command["room"])
    in_room = sorted(store.bookings_in(command["room"]), key=lambda b: b.start)
    return {"bookings": [listed(b) for b in in_room]}


def waiting(store, command):
    check_room(store, command["room"])
    highest_first = sorted(store.waiting_in(command["room"]), key=lambda w: w.number, reverse=True)
    return {"waiting": [{"waiting": w.number, "start": w.start, "end": w.end, "person": w.person,
                         "people": w.people} for w in highest_first]}


def blocks(store, command):
    check_room(store, command["room"])
    highest_first = sorted(store.blocks_in(command["room"]), key=lambda b: b.number, reverse=True)
    return {"blocks": [{"block": b.number, "start": b.start, "end": b.end} for b in highest_first]}


def asked_day(store, command):
    """The day the command names, or else the present one."""
    day = command.get("day", store.now // DAY)
    check_day_or_week(day)
    return day


def plan(store, command):
    day = asked_day(store, command)
    of_day = sorted((b for b in store.bookings.values() if b.start // DAY == day),
                    key=lambda b: (b.start, store.room_rank(b.room)))
    return {"bookings": [{**listed(b), "room": b.room, "confirmed": b.confirmed} for b in of_day]}


def asked_week(store, command):
    """The week the command names, or else the present one."""
    week = command.get("week", store.now // WEEK)
    check_day_or_week(week)
    return week


def free(store, command):
    room, day = command["room"], asked_day(store, command)
    check_room(store, room)
    return {"free": [{"start": start, "end": end} for start, end in free_stretches(store, room, day)]}


def find(store, command):
    people, minutes = command["people"], command["minutes"]
    check_count(people)
    check_count(minutes)
    day = asked_day(store, command)
    large_enough = [name for name in store.sorted_rooms(store.rooms) if passes(check_fits, store, name, people)]
    starts = [(name, earliest_start(store, name, day, minutes)) for name in large_enough]
    found = [(name, start) for name, start in starts if start is not None]
    refuse_if(not found, "nothing_free")
    room, start = min(found, key=lambda place: place[1])  # of equally early ones, the first in the order of rooms
    return {"room": room, "start": start}


def rooms(store, command):
    return {"rooms": [{"room": name, "seats": store.rooms[name].seats}
                      for name in store.sorted_rooms(store.rooms)]}


def usage(store, command):
    week = asked_week(store, command)
    return {"rooms": [{"room": name, "minutes": store.minutes_of_room(name, week)}
                      for name in store.sorted_rooms(store.rooms)]}


def messages(store, command):
    return {"messages": store.messages_of(command["person"])}


COMMANDS = {"add_room": add_room, "book": book, "move": move, "cancel": cancel, "bookings": bookings,
            "rooms": rooms, "set_hours": set_hours, "set_gap": set_gap, "free": free,
            "messages": messages, "book_series": book_series, "cancel_series": cancel_series,
            "set_quota": set_quota, "waiting": waiting, "cancel_waiting": cancel_waiting,
            "block": block, "unblock": unblock, "blocks": blocks, "remove_room": remove_room,
            "swap": swap, "find": find, "join": join, "now": now,
            "confirm": confirm, "set_confirm": set_confirm, "usage": usage,
            "rename_person": rename_person, "plan": plan}

# Commands that only read and answer with a list, each with the field of that list.
# A command named here accepts `first`.
LIST_FIELDS = {"bookings": "bookings", "rooms": "rooms", "free": "free", "messages": "messages",
               "waiting": "waiting", "blocks": "blocks", "usage": "rooms", "plan": "bookings"}


def first_of(command):
    """How many entries of its list the command asks for; None means all."""
    if "first" not in command:
        return None
    check_count(command["first"])
    return command["first"]


def book_waiting(store):
    """Tries every waiting request once, in the order of their numbers; those that pass all rules become bookings."""
    for number, asked in list(store.waiting.items()):
        booking = replace(asked, number=store.last_booking + 1)
        if passes(check_place, store, booking):
            del store.waiting[number]
            store.change_bookings(placed=[booking])


def run_command(store, name, command):
    if name not in LIST_FIELDS:
        return COMMANDS[name](store, command)
    first = first_of(command)
    fields = COMMANDS[name](store, command)
    fields[LIST_FIELDS[name]] = fields[LIST_FIELDS[name]][:first]
    return fields


def perform(store, command):
    name = command["do"]
    refuse_if(not isinstance(name, str) or name not in COMMANDS, "unknown_command")
    fields = run_command(store, name, command)
    book_waiting(store)  # after every accepted command; a refused one has raised before
    return fields


def answer(store, command):
    try:
        return {"ok": True, **perform(store, command)}
    except Refused as refusal:
        return {"ok": False, "error": refusal.code}
