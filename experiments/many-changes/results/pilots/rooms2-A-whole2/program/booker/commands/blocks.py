"""Closing rooms for some time."""

from booker import changes, fields, rules
from booker.errors import require
from booker.model import Block


def _displaced(state, block):
    return [
        booking
        for booking in state.bookings.values()
        if state.in_the_way(block.room, booking.room)
        and rules.overlap(block, booking)
        and not state.has_started(booking)
    ]


def block(state, command):
    start, end = fields.time_range(command)
    room = state.room(command["room"]).name
    require(start >= state.now, "past")
    made = Block(state.next_block, room, start, end)
    state.blocks[made.number] = made
    state.next_block += 1
    changes.cancel(state, _displaced(state, made))
    return {"block": made.number}


def unblock(state, command):
    del state.blocks[state.block(command["block"]).number]
    return {}


def blocks(state, command):
    room = state.room(command["room"]).name
    listed = [
        {"block": b.number, "start": b.start, "end": b.end}
        for _, b in sorted(state.blocks.items(), reverse=True)
        if b.room == room
    ]
    return {"blocks": listed}
