"""Commands that only look at what there is."""

from booker import fields, rules
from booker.errors import Refused
from booker.times import day_of, week_of


def free(state, command):
    day = fields.day(state, command)
    room = state.room(command["room"]).name
    stretches = rules.free_stretches(state, room, day)
    return {"free": [{"start": start, "end": end} for start, end in stretches]}


def find(state, command):
    people = fields.whole(command["people"], 1)
    minutes = fields.whole(command["minutes"], 1)
    day = fields.day(state, command)
    options = [
        (start, rank, room.name)
        for rank, room in enumerate(state.sorted_rooms())
        if room.seats >= people
        for start, end in rules.free_stretches(state, room.name, day)
        if end - start >= minutes
    ]
    if not options:
        raise Refused("nothing_free")
    start, _, name = min(options)
    return {"room": name, "start": start}


def messages(state, command):
    person = command["person"]
    sent = [m for m in state.messages if m["person"] == person]
    shown = ("kind", "booking", "room", "start", "end")
    return {"messages": [{key: m[key] for key in shown} for m in sent]}


def usage(state, command):
    week = fields.week(state, command)
    booked = [b for b in state.bookings.values() if week_of(b.start) == week]
    listed = [
        {"room": room.name, "minutes": _minutes_in(state, room.name, booked)}
        for room in state.sorted_rooms()
    ]
    return {"rooms": listed}


def _minutes_in(state, name, bookings):
    """Minutes booked for the room itself or for a joined room it is part of."""
    return sum(
        b.minutes
        for b in bookings
        if b.room == name or name in state.rooms[b.room].parts
    )


def plan(state, command):
    day = fields.day(state, command)
    rank = {room.name: index for index, room in enumerate(state.sorted_rooms())}
    found = [b for b in state.bookings.values() if day_of(b.start) == day]
    found.sort(key=lambda b: (b.start, rank[b.room]))
    shown = ("room", "start", "end", "person", "people", "confirmed")
    listed = [
        {"booking": b.number, **{key: getattr(b, key) for key in shown}} for b in found
    ]
    return {"bookings": listed}


COMMANDS = {
    "free": (free, "free"),
    "find": (find, None),
    "messages": (messages, "messages"),
    "usage": (usage, "rooms"),
    "plan": (plan, "bookings"),
}
