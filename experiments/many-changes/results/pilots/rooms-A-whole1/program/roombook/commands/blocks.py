"""Commands that close rooms for some time."""
from roombook import values
from roombook.errors import refuse_if
from roombook.model import Block
from roombook.timeline import overlap


def block(state, command):
    start, end = values.span(command)
    room = state.room(command["room"])
    refuse_if(start < state.now, "past")
    number = next(state.block_numbers)
    state.blocks[number] = Block(number, room.name, start, end)
    state.cancel_bookings([
        b for b in state.bookings.values()
        if state.in_the_way(room.name, b.room)
        and overlap(start, end, b.start, b.end)
        and not state.has_started(b)
    ])
    return {"block": number}


def unblock(state, command):
    del state.blocks[state.block(command["block"]).number]
