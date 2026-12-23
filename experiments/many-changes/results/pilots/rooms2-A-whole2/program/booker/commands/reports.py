"""Answers that look across bookings: free times, finding, day plan, usage."""

from booker import fields, rules
from booker.commands.bookings import entry
from booker.errors import Refused
from booker.times import DAY, WEEK


def free(state, command):
    day = fields.day(command, state)
    room = state.room(command["room"]).name
    stretches = rules.free_stretches(state, room, day)
    return {"free": [{"start": start, "end": end} for start, end in stretches]}


def _earliest_start(state, room, day, minutes):
    stretches = rules.free_stretches(state, room, day)
    return next((start for start, end in stretches if end - start >= minutes), None)


def find(state, command):
    people = fields.whole(command["people"], least=1)
    minutes = fields.whole(command["minutes"], least=1)
    day = fields.day(command, state)
    options = [
        (start, room.name)
        for room in state.rooms_in_order()
        if room.seats >= people
        and (start := _earliest_start(state, room.name, day, minutes)) is not None
    ]
    if not options:
        raise Refused("nothing_free")
    # min keeps the first of equal starts, which follows the order of rooms.
    start, room = min(options, key=lambda option: option[0])
    return {"room": room, "start": start}


def plan(state, command):
    day = fields.day(command, state)
    place = {room.name: index for index, room in enumerate(state.rooms_in_order())}
    found = [b for b in state.bookings.values() if b.start // DAY == day]
    found.sort(key=lambda b: (b.start, place[b.room]))
    listed = [{**entry(b), "room": b.room, "confirmed": b.confirmed} for b in found]
    return {"bookings": listed}


def _used_minutes(state, room, week):
    """A booking counts for its own room and for the parts of that room."""
    return sum(
        booking.minutes
        for booking in state.bookings.values()
        if booking.start // WEEK == week
        and (room == booking.room or room in state.rooms[booking.room].parts)
    )


def usage(state, command):
    week = fields.week(command, state)
    listed = [
        {"room": room.name, "minutes": _used_minutes(state, room.name, week)}
        for room in state.rooms_in_order()
    ]
    return {"rooms": listed}
