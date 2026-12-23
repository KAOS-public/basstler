"""Commands about rooms."""

from booker import changes, fields
from booker.errors import Refused
from booker.model import Room


def add_room(state, command):
    name = fields.new_room_name(command["room"])
    seats = fields.whole(command["seats"], 1)
    _add(state, Room(name, seats))
    return {}


def join(state, command):
    name = fields.new_room_name(command["room"])
    parts = _parts(state, command["parts"])
    seats = sum(state.room(part).seats for part in parts)
    _add(state, Room(name, seats, frozenset(parts)))
    return {}


def _parts(state, value):
    fields.require(isinstance(value, list))
    fields.require(all(isinstance(part, str) for part in value))
    parts = set(value)
    fields.require(len(parts) >= 2)
    fields.require(not any(p in state.rooms and state.rooms[p].parts for p in parts))
    return parts


def _add(state, room):
    if room.name in state.rooms:
        raise Refused("exists")
    state.rooms[room.name] = room


def remove_room(state, command):
    name = state.room(command["room"]).name
    gone = {name} | {r.name for r in state.rooms.values() if name in r.parts}
    bookings = [b for b in state.bookings.values() if b.room in gone]
    changes.end(state, bookings, silent_if_started=True)
    for table in (state.waiting, state.blocks):
        for number in [n for n, item in table.items() if item.room in gone]:
            del table[number]
    for room in gone:
        del state.rooms[room]
    return {}


def rooms(state, _command):
    listed = [{"room": r.name, "seats": r.seats} for r in state.sorted_rooms()]
    return {"rooms": listed}


COMMANDS = {
    "add_room": (add_room, None),
    "join": (join, None),
    "remove_room": (remove_room, None),
    "rooms": (rooms, "rooms"),
}
