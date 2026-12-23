"""Commands about blocking rooms."""

from booker import changes, fields, rules
from booker.model import Block, in_room, newest_first, numbered


def block(state, command):
    start, end = fields.interval(command)
    room = state.room(command["room"]).name
    rules.refuse_past(state, start)
    number = next(state.block_numbers)
    state.blocks[number] = Block(number, room, start, end)
    hit = [
        b
        for b in state.bookings.values()
        if state.in_the_way(room, b.room) and b.start < end and start < b.end
    ]
    changes.end(state, changes.not_started(state, hit))
    return {"block": number}


def unblock(state, command):
    ended = numbered(state.blocks, command["block"], "unknown_block")
    del state.blocks[ended.number]
    return {}


def blocks(state, command):
    room = state.room(command["room"]).name
    found = newest_first(in_room(state.blocks.values(), room))
    listed = [{"block": b.number, "start": b.start, "end": b.end} for b in found]
    return {"blocks": listed}


COMMANDS = {
    "block": (block, None),
    "unblock": (unblock, None),
    "blocks": (blocks, "blocks"),
}
